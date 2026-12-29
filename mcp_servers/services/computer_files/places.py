"""Whether the agent may look at the files of this computer, and which places stay closed (docs/computer_files.md).

One switch, off until the student turns it on (owner, 2026-12-30; before that they chose one folder). It is kept in
``SETTING`` and read again at every call: this module runs in the app and in the MCP server, and what is turned off in one
must be closed at once in the other.

Closed whatever the switch says (``refusal``): Windows, the programs, every user's AppData and dot folders (``.ssh``,
``.claude``: programs keep their keys there), the app's own files, what Windows keeps at the top of a drive, and network
drives, whose other users could change what the agent reads.
"""
from __future__ import annotations

import ctypes
import json
import os
import string
import sys
import time
from pathlib import Path

from app.core.files import put_in_place
from app.core.paths import HOME, PROGRAM
from mcp_servers.core import owner_data
from mcp_servers.services.computer_files import secrets_kept

SETTING = HOME / "data" / "computer-files.json"
OLD_SETTING = HOME / "data" / "work-folder.json"  # the one folder chosen before 2026-12-30
OFF = "BK-Agent chưa được phép xem tệp trên máy này. Bạn bật ở Cài đặt → Tệp trên máy."
SYSTEM = "«{path}» là chỗ của Windows, của chương trình hoặc của chính BK-Agent, nên app không vào."
KEYS = "«{path}» là nơi chương trình giữ khóa và mật khẩu, nên app không vào."
NO_DRIVE = "Không thấy ổ «{drive}:» trên máy này, hoặc đó là ổ mạng; app chỉ xem tệp nằm trên máy."
_FIXED, _REMOVABLE = 3, 2  # GetDriveTypeW
_TOP_OF_DRIVE = {"system volume information", "recovery", "windows", "windows.old", "perflogs", "config.msi", "msocache", "boot"}
_KNOWN = {"Desktop": "Desktop", "Personal": "Documents", "{374DE290-123F-4565-9164-39C4925E467B}": "Downloads",
          "My Pictures": "Pictures", "My Music": "Music", "My Video": "Videos"}


class Unavailable(Exception):
    """The student has not allowed it; the message is for them."""


def allowed() -> bool:
    owner_data.check("files of the computer")
    try:
        found = json.loads(SETTING.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(found, dict) and found.get("on") is True


def check() -> None:
    if not allowed():
        raise Unavailable(OFF)


def switch(on: bool) -> None:
    SETTING.parent.mkdir(parents=True, exist_ok=True)
    temporary = SETTING.with_suffix(".tmp")
    temporary.write_text(json.dumps({"on": on, "at": time.time()}), encoding="utf-8")
    put_in_place(temporary, SETTING)
    OLD_SETTING.unlink(missing_ok=True)


def real(path: str | Path) -> str:
    """The path as Windows itself names it: links followed, short names (PROGRA~1) written out."""
    return plain(os.path.realpath(path))


def plain(path: str) -> str:
    return path[4:] if path.startswith("\\\\?\\") and not path.startswith("\\\\?\\UNC\\") else path


def _key(path: str | Path) -> str:
    return os.path.normcase(real(path)).rstrip("\\/")


def _holds(outer: str, inner: str) -> bool:
    return inner == outer or inner.startswith(outer + os.sep)


def drives() -> list[str]:
    """The letters of the drives in this computer or plugged into it; no network drive, no DVD, and no letter that only
    stands for a folder (``subst``): the folder is there under its own name."""
    if sys.platform != "win32":
        return []
    kernel, found = ctypes.windll.kernel32, []
    mask = kernel.GetLogicalDrives()
    for number, letter in enumerate(string.ascii_uppercase):
        root = f"{letter}:\\"
        if mask >> number & 1 and kernel.GetDriveTypeW(root) in (_FIXED, _REMOVABLE) and os.path.isdir(root) \
                and os.path.normcase(real(root)) == os.path.normcase(root):
            found.append(letter)
    return found


def closed() -> list[Path]:
    """Folders the agent never looks into, nor anything under them."""
    names = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData", "LOCALAPPDATA", "APPDATA")
    found = [Path(os.environ[name]) for name in names if os.environ.get(name)]
    return [*found, Path.home() / "AppData", HOME, PROGRAM]


def users() -> Path | None:
    """The folder with every user's profile. None: no profile has closed parts (the tests, whose files are in AppData)."""
    return Path.home().parent


class Rules:
    """The closed places, looked up once: a search asks about thousands of folders."""

    def __init__(self) -> None:
        self.closed = [_key(path) for path in closed()]
        self.users = _key(users()) if users() else None

    def refusal(self, path: str) -> str | None:
        """Why this place is closed, or None. ``path``: its true name (``real``), there or not."""
        path = plain(path)
        shown, key = path.replace("\\", "/"), os.path.normcase(path).rstrip("\\/")
        parts = [part for part in os.path.splitdrive(key)[1].split(os.sep) if part]
        if any(_holds(outer, key) for outer in self.closed):
            return SYSTEM.format(path=shown)
        if parts and (parts[0].startswith("$") or parts[0] in _TOP_OF_DRIVE):
            return SYSTEM.format(path=shown)
        if self.users and key.startswith(self.users + os.sep):
            below = key[len(self.users) + 1:].split(os.sep)
            if len(below) > 1 and below[1] == "appdata":
                return SYSTEM.format(path=shown)
            if len(below) > 1 and below[1].startswith("."):
                return KEYS.format(path=shown)
        if any(map(secrets_kept.folder, parts)):
            return KEYS.format(path=shown)
        return None


def refusal(path: str) -> str | None:
    return Rules().refusal(path)


def known() -> list[Path]:
    """The student's own folders as Windows has them now (Documents may be on another drive): Desktop, Documents,
    Downloads, then pictures, music and videos."""
    found = {name: Path.home() / name for name in _KNOWN.values()}
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                for value, name in _KNOWN.items():
                    try:
                        found[name] = Path(os.path.expandvars(winreg.QueryValueEx(key, value)[0]))
                    except OSError:
                        pass
        except OSError:
            pass
    return list(found.values())


def starts() -> list[Path]:
    """Where a search of the whole computer begins, the likeliest first: the student's own folders, their profile, then
    every drive. One may lie in another; a search looks at each folder once."""
    return [path for path in (*known(), Path.home(), *(Path(f"{letter}:\\") for letter in drives())) if path.is_dir()]


def too_much(path: str) -> bool:
    """A folder that may not be moved: one of the student's own folders of Windows, or one that holds one of those, a
    profile or a closed place."""
    key = _key(path)
    kept = [*map(_key, known()), _key(Path.home()), *map(_key, closed())]
    return any(_holds(key, inner) for inner in kept) or len(key) <= 2
