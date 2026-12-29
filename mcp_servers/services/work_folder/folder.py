"""Which folder the agent may work in (docs/work_folder.md; docs/packaging_plan.md, bước 8g).

The student picks it in Windows' own folder dialog (app/core/folder_picker.py); no path typed in the chat or written by
the model is ever taken. It is kept in ``SETTING`` and read and checked again at every call: this module runs in the app
and in the MCP server, and a folder given up in one must be closed at once in the other.

Never a folder that holds more than the student's own work (``refusal``): a drive's root, a user's profile, Windows,
Program Files, AppData, the app's own files, nor any folder above one of them; nor a network share, whose other users
could change what the agent reads.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from app.core.files import put_in_place
from app.core.paths import HOME, PROGRAM
from mcp_servers.core import owner_data
from mcp_servers.services.work_folder import secrets_kept

SETTING = HOME / "data" / "work-folder.json"
NOT_CHOSEN = "Chưa có thư mục làm việc. Bạn chọn thư mục ở Cài đặt → Thư mục."
GONE = "Không thấy thư mục làm việc «{name}» nữa (đã xóa, đổi tên hoặc ổ đĩa chưa cắm). Bạn chọn lại ở Cài đặt → Thư mục."
MOVED = "Thư mục làm việc «{name}» giờ trỏ sang chỗ khác. Bạn chọn lại ở Cài đặt → Thư mục."


class Unavailable(Exception):
    """There is no folder to work in; the message is for the student."""


def closed() -> list[Path]:
    """Folders the agent never works in, nor in anything under them."""
    names = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData", "LOCALAPPDATA", "APPDATA")
    found = [Path(os.environ[name]) for name in names if os.environ.get(name)]
    return [*found, Path.home() / "AppData", HOME, PROGRAM]


def profiles() -> list[Path]:
    """Folders too wide by themselves, although a folder in them may be chosen (Documents, Desktop)."""
    return [Path.home(), Path.home().parent, *([Path(os.environ["PUBLIC"])] if os.environ.get("PUBLIC") else [])]


def real(path: str | Path) -> str:
    """The path as Windows itself names it: links followed, short names (PROGRA~1) written out."""
    found = os.path.realpath(path)
    return found[4:] if found.startswith("\\\\?\\") and not found.startswith("\\\\?\\UNC\\") else found


def _key(path: str | Path) -> str:
    return os.path.normcase(real(path)).rstrip("\\/")


def _holds(outer: str, inner: str) -> bool:
    return inner == outer or inner.startswith(outer + os.sep)


def refusal(path: str | Path) -> str | None:
    """Why this folder may not be the work folder, or None."""
    text = str(path)
    if not os.path.isabs(text):
        return "Cần chọn thư mục bằng hộp thoại của Windows."
    if not os.path.isdir(text):
        return "Không thấy thư mục này."
    text = real(text)
    if text.startswith("\\\\"):
        return "Chưa dùng được thư mục trên mạng; hãy chọn một thư mục trên máy này."
    key = _key(text)
    if key == os.path.normcase(os.path.splitdrive(text)[0]).rstrip("\\/"):
        return "Không chọn cả ổ đĩa được. Hãy chọn một thư mục trong ổ đó."
    for outer in map(_key, closed()):
        if _holds(outer, key):
            return "Đây là thư mục của Windows, của chương trình hoặc của chính BK-Agent, nên không chọn được."
        if _holds(key, outer):
            return "Thư mục này rộng quá: bên trong có cả tệp hệ thống hoặc dữ liệu của chương trình. Hãy chọn một thư mục con."
    if any(_holds(key, wide) for wide in map(_key, profiles())):
        return "Thư mục này chứa mọi thứ của tài khoản Windows. Hãy chọn một thư mục con, ví dụ một môn học trong Documents."
    if any(secrets_kept.folder(part) for part in Path(text).parts[1:]):
        return "Thư mục này là nơi chương trình giữ khóa và mật khẩu, nên không chọn được."
    return None


def _kept() -> str | None:
    try:
        found = json.loads(SETTING.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    path = found.get("folder") if isinstance(found, dict) else None
    return path if isinstance(path, str) and path else None


def chosen() -> str | None:
    """The kept folder as text, for the page and for whether the agent gets the file tools; not checked."""
    owner_data.check("work folder")
    return _kept()


def current() -> Path:
    """The work folder, checked now. Unavailable when there is none, or it can no longer be used."""
    path = chosen()
    if path is None:
        raise Unavailable(NOT_CHOSEN)
    name = Path(path).name
    if not os.path.isdir(path):
        raise Unavailable(GONE.format(name=name))
    if _key(path) != os.path.normcase(path).rstrip("\\/"):  # it was real when kept: a link took its place since
        raise Unavailable(MOVED.format(name=name))
    refused = refusal(path)
    if refused:
        raise Unavailable(refused)
    return Path(path)


def choose(path: str | Path) -> str:
    """Keep the folder the student picked; returns it as kept. ValueError with the reason when it is refused."""
    refused = refusal(path)
    if refused:
        raise ValueError(refused)
    found = real(path)
    SETTING.parent.mkdir(parents=True, exist_ok=True)
    temporary = SETTING.with_suffix(".tmp")
    temporary.write_text(json.dumps({"folder": found, "chosen_at": time.time()}, ensure_ascii=False), encoding="utf-8")
    put_in_place(temporary, SETTING)
    return found


def clear() -> None:
    """Give the folder up: nothing in it is touched."""
    SETTING.unlink(missing_ok=True)
