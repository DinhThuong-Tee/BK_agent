"""Listing, searching and reading the work folder's files, each within a size, a count and a time.

Nothing here follows a link or names a secret file (``inside``, ``secrets_kept``). What a file says is data of whoever
wrote it: the agent loop passes every result through ``guardrails.untrusted`` before the model reads it.
"""
from __future__ import annotations

import codecs
import os
import stat
import time
import unicodedata
from datetime import datetime
from pathlib import Path

from mcp_servers.services.work_folder import inside, secrets_kept
from mcp_servers.services.work_folder.inside import Refused

LISTED = 200            # entries of one list_files
FOUND = 50              # matches of one search_files
SEARCHED = 2_000        # files one search opens
SEARCH_BYTES = 1_000_000  # a longer file is not searched
SEARCH_SECONDS = 10.0
TEXT_BYTES = 5_000_000  # a longer text file is not read
PAGE_LINES = 300
PAGE_CHARS = 12_000
MATCH_CHARS = 200
SKIPPED = {"node_modules", ".venv", "venv", "__pycache__", "$recycle.bin", "system volume information"}
DOCUMENTS = (".docx", ".doc", ".pdf", ".pptx", ".ppt", ".xlsx", ".xls")  # read by the app (agent/file_tools.py)
_NOT_HERE = 0x1000 | 0x400000  # OFFLINE, RECALL_ON_DATA_ACCESS: OneDrive has the content, opening it downloads it

BINARY = "«{path}» không phải tệp chữ nên không đọc được."
OLD_ENCODING = "Tệp không ghi bằng UTF-8 nên dấu tiếng Việt có thể sai; app đọc được nhưng không sửa tệp này."


def decode(data: bytes) -> tuple[str, str]:
    """(text, encoding) of a text file. ``encoding`` is '' when it is neither UTF-8 nor marked UTF-16: the text is then
    a guess (Windows-1258) and must never be written back. ValueError when it is no text."""
    for mark, name in ((codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be")):
        if data.startswith(mark):
            return data[len(mark):].decode(name.removesuffix("-sig")), name
    if b"\x00" in data:
        raise ValueError("binary")
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return unicodedata.normalize("NFC", data.decode("cp1258", errors="replace")), ""


def read_bytes(place: inside.Place, limit: int) -> bytes:
    """The whole file; Refused for a folder, a device, a longer file or one another program holds."""
    try:
        info = os.stat(place.path)
        if not stat.S_ISREG(info.st_mode):
            raise Refused(f"«{place.shown or '.'}» là thư mục, không phải tệp.")
        if info.st_size > limit:
            raise Refused(f"«{place.shown}» quá lớn ({size(info.st_size)}; tối đa {size(limit)}).")
        with open(place.path, "rb") as file:
            data = file.read(limit + 1)
    except OSError:
        raise Refused(f"Không mở được «{place.shown}»: tệp đang bị chương trình khác giữ hoặc không có quyền đọc.") from None
    if len(data) > limit:
        raise Refused(f"«{place.shown}» quá lớn (tối đa {size(limit)}).")
    return data


def size(count: int) -> str:
    if count < 1024:
        return f"{count} byte"
    value, unit = (count / 1024, "KB") if count < 1024 * 1024 else (count / 1024 / 1024, "MB")
    return f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " " + unit


def existing(root: Path, relative: str) -> inside.Place:
    place = inside.locate(root, relative)
    if not place.exists:
        raise Refused(f"Không có «{place.shown}» trong thư mục làm việc. Dùng list_files hoặc search_files để tìm đúng tên.")
    return place


def _entries(folder: str) -> tuple[list[os.DirEntry], list[os.DirEntry], int]:
    """(folders, files, how many secret ones) of a folder, by name; links are left out, and so are system files."""
    folders, files, kept = [], [], 0
    try:
        with os.scandir(folder) as found:
            entries = sorted(found, key=lambda entry: entry.name.casefold())
    except OSError:
        return [], [], 0
    for entry in entries:
        try:
            if inside.is_link(entry.path) or entry.stat(follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_SYSTEM:
                continue
            is_folder = entry.is_dir(follow_symlinks=False)
        except (OSError, AttributeError):
            continue
        if (secrets_kept.folder if is_folder else secrets_kept.file)(entry.name):
            kept += 1
        else:
            (folders if is_folder else files).append(entry)
    return folders, files, kept


def _open_folder(name: str) -> bool:
    return not name.startswith(".") and name.lower() not in SKIPPED


def _walk(base: str, root: str, deadline: float):
    """(entry, its path in the work folder, is it a folder) of everything under ``base``, a folder's files first."""
    waiting = [base]
    while waiting and time.monotonic() < deadline:
        folders, files, _ = _entries(waiting.pop())
        for entry in files:
            yield entry, shown(entry.path, root), False
        for entry in folders:
            yield entry, shown(entry.path, root), True
        waiting += [entry.path for entry in reversed(folders) if _open_folder(entry.name)]


def shown(path: str, root: str) -> str:
    return path[len(root):].strip("\\/").replace("\\", "/")


def list_files(root: Path, folder: str = "", deep: bool = False) -> dict:
    """The files and folders of ``folder``; ``deep``: of the folders in it too."""
    place = existing(root, folder)
    if not os.path.isdir(place.path):
        raise Refused(f"«{place.shown}» là tệp, không phải thư mục; dùng read_file để đọc.")
    base = os.path.realpath(inside.long(root))
    kept = 0
    if deep:
        found = _walk(place.path, base, time.monotonic() + SEARCH_SECONDS)
    else:
        folders, files, kept = _entries(place.path)
        found = ((entry, shown(entry.path, base), at < len(folders)) for at, entry in enumerate([*folders, *files]))
    entries, more = [], False
    for entry, path, is_folder in found:
        if len(entries) == LISTED:
            more = True
            break
        info = entry.stat(follow_symlinks=False)
        entries.append({"path": path + "/"} if is_folder else {
            "path": path, "size": size(info.st_size),
            "changed": datetime.fromtimestamp(info.st_mtime).strftime("%Y-%m-%d %H:%M")})
    result = {"work_folder": Path(root).name, "folder": place.shown, "entries": entries}
    if more:
        result["note"] = f"Chỉ hiện {LISTED} mục đầu; xem từng thư mục con hoặc dùng search_files."
    elif kept:
        result["note"] = f"{kept} mục có vẻ giữ khóa hoặc mật khẩu nên không hiện."
    return result


def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def search_files(root: Path, text: str, folder: str = "") -> dict:
    """The files whose name has ``text``, and the lines that have it; plain text, upper or lower case."""
    place = existing(root, folder)
    wanted = _plain(text.strip())
    if not wanted:
        raise Refused("Cần chữ để tìm.")
    base = os.path.realpath(inside.long(root))
    names, lines, opened, cloud, stopped = [], [], 0, 0, False
    deadline = time.monotonic() + SEARCH_SECONDS
    for entry, path, is_folder in _walk(place.path, base, deadline):
        if len(names) + len(lines) >= FOUND or opened >= SEARCHED:
            stopped = True
            break
        if wanted in _plain(entry.name):
            names.append(path + "/" if is_folder else path)
        if is_folder:
            continue
        info = entry.stat(follow_symlinks=False)
        if info.st_file_attributes & _NOT_HERE:
            cloud += 1
            continue
        if info.st_size > SEARCH_BYTES or path.lower().endswith(DOCUMENTS):
            continue
        opened += 1
        try:
            with open(entry.path, "rb") as file:
                content, _ = decode(file.read(SEARCH_BYTES))
        except (OSError, ValueError):
            continue
        if wanted not in _plain(content) or secrets_kept.text(content):
            continue
        for number, line in enumerate(content.splitlines(), start=1):
            if wanted in _plain(line):
                lines.append({"path": path, "line": number, "text": _around(line, wanted)})
                if len(names) + len(lines) >= FOUND:
                    break
    stopped = stopped or time.monotonic() >= deadline
    result = {"text": text, "names": names, "lines": lines}
    notes = ([f"Đã dừng ở {FOUND} kết quả, {SEARCHED} tệp hoặc {SEARCH_SECONDS:g} giây; tìm hẹp hơn để thấy đủ."] if stopped else [])
    if cloud:
        notes.append(f"{cloud} tệp chỉ có trên OneDrive nên chưa tìm trong nội dung; read_file vẫn đọc được.")
    if notes:
        result["note"] = " ".join(notes)
    return result


def _around(line: str, wanted: str) -> str:
    line = line.strip()
    at = max(0, _plain(line).find(wanted) - MATCH_CHARS // 3) if len(line) > MATCH_CHARS else 0
    return ("…" if at else "") + line[at:at + MATCH_CHARS] + ("…" if at + MATCH_CHARS < len(line) else "")


def read_file(root: Path, path: str, start_line: int = 1) -> dict:
    """A page of a text file. A Word, PDF, PowerPoint or Excel file is read by the app (``page`` of its text)."""
    place = existing(root, path)
    if place.path.lower().endswith(DOCUMENTS):
        raise Refused(f"«{place.shown}» là tệp Word, PDF, PowerPoint hoặc Excel: chỉ app BK-Agent đọc được chữ trong đó.")
    try:
        text, encoding = decode(read_bytes(place, TEXT_BYTES))
    except (ValueError, UnicodeDecodeError):
        raise Refused(BINARY.format(path=place.shown)) from None
    return page(place.shown, text, start_line, "" if encoding else OLD_ENCODING)


def page(path: str, text: str, start_line: int = 1, note: str = "") -> dict:
    """PAGE_LINES lines of ``text`` from ``start_line``, fewer when they are long; line ends as "\\n"."""
    if secrets_kept.text(text):
        raise Refused(inside.SECRET.format(path=path))
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if start_line > len(lines):
        raise Refused(f"«{path}» chỉ có {len(lines)} dòng.")
    kept, used = [], 0
    for line in lines[start_line - 1:start_line - 1 + PAGE_LINES]:
        if kept and used + len(line) > PAGE_CHARS:
            break
        kept.append(line[:PAGE_CHARS])
        used += len(line) + 1
    last = start_line + len(kept) - 1
    notes = [note] if note else []
    if len(kept[0]) < len(lines[start_line - 1]):
        notes.append(f"Dòng {start_line} dài {len(lines[start_line - 1])} ký tự, chỉ hiện {PAGE_CHARS} ký tự đầu.")
    if last < len(lines):
        notes.append(f"Còn nữa: gọi lại với start_line={last + 1}.")
    result = {"path": path, "lines": f"{start_line}-{last}/{len(lines)}", "text": "\n".join(kept)}
    return {**result, "note": " ".join(notes)} if notes else result
