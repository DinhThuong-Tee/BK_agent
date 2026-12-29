"""The only way from a path the model wrote to a file on the disk (docs/computer_files.md «Đường dẫn»).

The path must be a whole one on a drive of this computer (``D:/Bài tập/bai1.md``) and plain: no ``..``, no share or device
name, no ``:`` after the drive's (another stream of a file), nothing Windows would read as another name (a trailing dot or
space). Then each part that is already there is looked at on the disk: a link (symbolic link, junction, mount point) is
never followed, and the name Windows gives the whole must still be on that drive and in no closed place
(``places.refusal``). That name, not the one the model wrote, is what the check for secret files reads, so ``ENV~1`` is
still ``.env``.

Paths handed out start with ``\\\\?\\``, so a path longer than 260 characters works too.
"""
from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from mcp_servers.services.computer_files import places, secrets_kept

MAX_PATH_CHARS = 1000
_WHOLE = re.compile(r"\s*([A-Za-z]):([\\/].*)?\Z", re.DOTALL)
_FORBIDDEN = re.compile(r'[<>:"|?*\x00-\x1f\x7f]')
_DEVICES = re.compile(r"(?:con|prn|aux|nul|conin\$|conout\$|clock\$|com[0-9¹²³]|lpt[0-9¹²³])(?:\s*\..*)?\s*", re.IGNORECASE)
_NAME_SURROGATE = 0x20000000  # the bit of a reparse tag that says "this is another place" (not a OneDrive file's tag)

WHOLE = "Cần đường dẫn đầy đủ của tệp trên máy, ví dụ D:/Bài tập/bai1.md, chép đúng như list_files hoặc search_files trả về."
LINK = "«{path}» là một liên kết tới chỗ khác nên không mở."
SECRET = "«{path}» có vẻ là tệp giữ khóa hoặc mật khẩu nên BK-Agent không đọc và không sửa."


class Refused(Exception):
    """The path may not be used; the message is for the model and the student."""


@dataclass(frozen=True)
class Place:
    """A place on the computer: ``path`` for opening it, ``shown`` as the student reads it ("D:/Bài tập/bai1.md")."""
    path: str
    shown: str
    exists: bool

    @property
    def name(self) -> str:
        return self.shown.rsplit("/", 1)[-1]


def long(path: str | Path) -> str:
    """The form of an absolute path that Windows takes at any length."""
    text = str(path)
    if os.name != "nt" or text.startswith("\\\\?\\"):
        return text
    return "\\\\?\\" + os.path.abspath(text)


def links_elsewhere(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_reparse_tag", 0) & _NAME_SURROGATE)


def is_link(path: str) -> bool:
    return links_elsewhere(os.lstat(path))


def split(path: str) -> tuple[str, list[str]]:
    """The drive's letter and the folder and file names of a path, as written; Refused when one of them may not be used."""
    whole = _WHOLE.match(path)
    if len(path) > MAX_PATH_CHARS or not whole:
        raise Refused(WHOLE)
    rest = (whole[2] or "").rstrip()
    if _FORBIDDEN.search(rest) or rest.startswith(("//", "\\\\")):
        raise Refused(WHOLE)
    parts = [part for part in re.split(r"[\\/]+", rest) if part not in ("", ".")]
    for part in parts:
        if part == ".." or part != part.rstrip(". "):
            raise Refused(WHOLE)
        if _DEVICES.fullmatch(part):
            raise Refused(f"Windows không cho đặt tên tệp hay thư mục là «{part}»; hãy dùng tên khác.")
    return whole[1].upper(), parts


def joined(drive: str, parts: list[str]) -> str:
    return f"{drive}:/" + "/".join(parts)


def _secret(parts: list[str], is_folder: bool) -> bool:
    return any(map(secrets_kept.folder, parts)) or bool(parts) and not is_folder and secrets_kept.file(parts[-1])


def locate(path: str, folder: bool = False) -> Place:
    """The place ``path`` names, there or not ("D:/" is the drive itself). Refused otherwise. ``folder``: what is not there
    yet will be a folder, so a name like "tokens" is no secret file's."""
    drive, parts = split(path)
    if drive not in places.drives():
        raise Refused(places.NO_DRIVE.format(drive=drive))
    shown = joined(drive, parts)
    base = f"\\\\?\\{drive}:\\"
    here, there, last = base, True, base  # last: the deepest part that is there
    for part in parts:
        here = os.path.join(here, part)
        if there:
            try:
                linked = is_link(here)
            except (FileNotFoundError, NotADirectoryError):
                there = False
                continue
            except (OSError, ValueError):
                raise Refused(f"Không mở được «{shown}».") from None
            if linked:
                raise Refused(LINK.format(path=shown))
            last = here
    if _secret(parts, os.path.isdir(here) if there else folder):
        raise Refused(SECRET.format(path=shown))
    try:
        true = os.path.realpath(last, strict=True)
    except OSError:
        raise Refused(f"Không mở được «{shown}».") from None
    if not os.path.normcase(true).startswith(os.path.normcase(base)):
        raise Refused(LINK.format(path=shown))
    true_parts = [part for part in true[len(base):].split(os.sep) if part]
    if _secret(true_parts, os.path.isdir(true)):
        raise Refused(SECRET.format(path=shown))
    if not there:  # a new file: under the true name of the folder it goes in
        true_parts += here[len(last):].strip(os.sep).split(os.sep)
        true = os.path.join(base, *true_parts)
    closed = places.refusal(true)
    if closed:
        raise Refused(closed)
    return Place(true, joined(drive, true_parts), there)
