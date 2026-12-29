"""The only way from a path the model wrote to a file on the disk (docs/work_folder.md «Giữ trong thư mục»).

The path must be relative to the work folder and plain: no ``..``, no drive, share or device name, no ``:`` (another
stream of a file), nothing Windows would read as another name (a trailing dot or space). Then each part that is already
there is looked at on the disk: a link (symbolic link, junction, mount point) is never followed, not even one that stays
inside, and the name Windows gives the whole must still be under the folder. That name, not the one the model wrote, is
what the check for secret files reads, so ``ENV~1`` is still ``.env``.

Paths handed out start with ``\\\\?\\``, so a path longer than 260 characters works too.
"""
from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from mcp_servers.services.work_folder import secrets_kept

MAX_PATH_CHARS = 1000
_FORBIDDEN = re.compile(r'[<>:"|?*\x00-\x1f\x7f]')
_DEVICES = re.compile(r"(?:con|prn|aux|nul|conin\$|conout\$|clock\$|com[0-9¹²³]|lpt[0-9¹²³])(?:\s*\..*)?\s*", re.IGNORECASE)
_NAME_SURROGATE = 0x20000000  # the bit of a reparse tag that says "this is another place" (not a OneDrive file's tag)

OUTSIDE = "Chỉ dùng được đường dẫn tương đối nằm trong thư mục làm việc, ví dụ bai-tap/bai1.md."
LINK = "«{path}» là một liên kết tới chỗ khác nên không mở."
SECRET = "«{path}» có vẻ là tệp giữ khóa hoặc mật khẩu nên BK-Agent không đọc và không sửa."


class Refused(Exception):
    """The path may not be used; the message is for the model and the student."""


@dataclass(frozen=True)
class Place:
    """A place in the work folder: ``path`` for opening it, ``shown`` as the student reads it ("bai-tap/bai1.md")."""
    path: str
    shown: str
    exists: bool


def long(path: str | Path) -> str:
    """The form of an absolute path that Windows takes at any length."""
    text = str(path)
    if os.name != "nt" or text.startswith("\\\\?\\"):
        return text
    return "\\\\?\\" + os.path.abspath(text)


def is_link(path: str) -> bool:
    info = os.lstat(path)
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_reparse_tag", 0) & _NAME_SURROGATE)


def names(relative: str) -> list[str]:
    """The folder and file names of a relative path, as written; Refused when one of them may not be used."""
    text = relative.strip()
    if len(text) > MAX_PATH_CHARS or text.startswith(("/", "\\")) or _FORBIDDEN.search(text):
        raise Refused(OUTSIDE)
    parts = [part for part in re.split(r"[\\/]+", text) if part not in ("", ".")]
    for part in parts:
        if part == ".." or part != part.rstrip(". "):
            raise Refused(OUTSIDE)
        if _DEVICES.fullmatch(part):
            raise Refused(f"Windows không cho đặt tên tệp hay thư mục là «{part}»; hãy dùng tên khác.")
    return parts


def _secret(parts: list[str], is_folder: bool) -> bool:
    return any(map(secrets_kept.folder, parts)) or bool(parts) and not is_folder and secrets_kept.file(parts[-1])


def locate(root: Path, relative: str, folder: bool = False) -> Place:
    """The place ``relative`` names in ``root``, there or not ('' is the folder itself). Refused otherwise. ``folder``: what
    is not there yet will be a folder, so a name like "tokens" is no secret file's."""
    parts = names(relative)
    shown = "/".join(parts)
    base = long(root)
    path, there, last = base, True, base  # last: the deepest part that is there
    for part in parts:
        path = os.path.join(path, part)
        if there:
            try:
                linked = is_link(path)
            except FileNotFoundError:
                there = False
                continue
            except (OSError, ValueError):
                raise Refused(f"Không mở được «{shown}».") from None
            if linked:
                raise Refused(LINK.format(path=shown))
            last = path
    if _secret(parts, os.path.isdir(path) if there else folder):
        raise Refused(SECRET.format(path=shown))
    try:
        true, true_base = os.path.realpath(last, strict=True), os.path.realpath(base, strict=True)
    except OSError:
        raise Refused(f"Không mở được «{shown}».") from None
    if os.path.normcase(true) != os.path.normcase(true_base) and not os.path.normcase(true).startswith(
            os.path.normcase(true_base).rstrip("\\/") + os.sep):
        raise Refused(OUTSIDE)
    true_parts = [part for part in true[len(true_base):].split(os.sep) if part]
    if _secret(true_parts, os.path.isdir(true)):
        raise Refused(SECRET.format(path=shown))
    if not there:  # a new file: under the true name of the folder it goes in
        new = path[len(last):].strip(os.sep).split(os.sep)
        return Place(os.path.join(true, *new), "/".join([*true_parts, *new]), False)
    return Place(true, "/".join(true_parts), True)
