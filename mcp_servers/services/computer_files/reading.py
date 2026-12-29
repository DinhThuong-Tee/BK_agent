"""Listing, searching and reading the files of the computer, each within a size, a count and a time.

Nothing here follows a link, enters a closed place or names a secret file (``inside``, ``places``, ``secrets_kept``). What a
file says is data of whoever wrote it: the agent loop passes every result through ``guardrails.untrusted`` before the model
reads it.

A search goes over the names first, everywhere, then into the files: documents before notes before code, the student's own
folders before the rest of the drives, the newest first. So when its time is up, what it did not open is the least likely.
"""
from __future__ import annotations

import codecs
import os
import re
import stat
import time
import unicodedata
from collections import deque
from datetime import datetime
from typing import Callable

from app.core.routing_text import fold
from mcp_servers.services.computer_files import inside, places, secrets_kept
from mcp_servers.services.computer_files.inside import Refused

LISTED = 200            # entries of one list_files
FOUND = 30              # files of one search_files
FOLDERS = 10            # folders of one search_files
MATCHES = 3             # lines shown of one file
SEARCHED = 4_000        # files one search opens
SEARCH_BYTES = 1_000_000     # a longer text file is not searched
DOCUMENT_BYTES = 20_000_000  # a longer Word, PDF, PowerPoint or Excel file is not read
NAMES_SECONDS = 9.0
SEARCH_SECONDS = 15.0   # names and contents together
SEEN = 300_000          # files one search looks at the name of
TEXT_BYTES = 5_000_000  # a longer text file is not read
PAGE_LINES = 300
PAGE_CHARS = 12_000
MATCH_CHARS = 200
SKIPPED = {"node_modules", ".venv", "venv", "__pycache__", "site-packages"}
DOCUMENTS = (".docx", ".doc", ".pdf", ".pptx", ".ppt", ".xlsx", ".xls")  # read by the app (agent/file_tools.py)
_NOTES = (".txt", ".md", ".csv", ".tex", ".rtf", ".html", ".htm")
_NOT_TEXT = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".ico", ".svg", ".mp3", ".mp4", ".wav", ".avi", ".mkv", ".mov", ".zip",
             ".rar", ".7z", ".gz", ".tar", ".iso", ".exe", ".dll", ".msi", ".pyc", ".class", ".jar", ".o", ".so", ".lib", ".pdb",
             ".sqlite", ".sqlite3", ".db", ".bin", ".dat", ".parquet", ".npy", ".pt", ".onnx", ".safetensors", ".map", ".lock")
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
            raise Refused(f"«{place.shown}» là thư mục, không phải tệp.")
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


def existing(path: str) -> inside.Place:
    place = inside.locate(path)
    if not place.exists:
        raise Refused(f"Không có «{place.shown}» trên máy. Dùng list_files hoặc search_files để tìm đúng tên.")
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
            info = entry.stat(follow_symlinks=False)  # on Windows from the listing itself: no file is opened
            if inside.links_elsewhere(info) or info.st_file_attributes & stat.FILE_ATTRIBUTE_SYSTEM:
                continue
            is_folder = entry.is_dir(follow_symlinks=False)
        except (OSError, AttributeError):
            continue
        if (secrets_kept.folder if is_folder else secrets_kept.file)(entry.name):
            kept += 1
        else:
            (folders if is_folder else files).append(entry)
    return folders, files, kept


def _walk(begin: list[str], deadline: float):
    """(entry, is it a folder, which of ``begin`` it is under) of everything under them, the upper folders first; a folder
    that is under two of them is looked at once."""
    rules, seen = places.Rules(), set()
    for number, start in enumerate(begin):
        waiting = deque([start])
        while waiting and time.monotonic() < deadline:
            here = waiting.popleft()
            key = os.path.normcase(places.plain(here)).rstrip("\\/")
            if key in seen or rules.refusal(here):
                continue
            seen.add(key)
            folders, files, _ = _entries(here)
            for entry in files:
                yield entry, False, number
            for entry in folders:
                if not rules.refusal(entry.path):
                    yield entry, True, number
                    if not entry.name.startswith(".") and entry.name.lower() not in SKIPPED:
                        waiting.append(entry.path)


def shown(path: str) -> str:
    return places.plain(path).replace("\\", "/")


def _changed(info: os.stat_result) -> str:
    return datetime.fromtimestamp(info.st_mtime).strftime("%Y-%m-%d %H:%M")


def _beginnings() -> list[str]:
    return [inside.long(path) for path in places.starts()]


def list_files(folder: str = "", deep: bool = False) -> dict:
    """The files and folders of ``folder``; ``deep``: of the folders in it too. Without one: the student's own folders and
    the drives, to go on from."""
    if not folder.strip():
        return {"folder": "", "entries": [{"path": shown(path).rstrip("/") + "/"} for path in dict.fromkeys(_beginnings())],
                "note": "Đây là các chỗ thường có tệp của sinh viên và các ổ đĩa; gọi lại với folder là một trong số đó."}
    place = existing(folder)
    if not os.path.isdir(place.path):
        raise Refused(f"«{place.shown}» là tệp, không phải thư mục; dùng read_file để đọc.")
    kept = 0
    if deep:
        found = ((entry, is_folder) for entry, is_folder, _ in _walk([place.path], time.monotonic() + NAMES_SECONDS))
    else:
        rules = places.Rules()
        folders, files, kept = _entries(place.path)
        folders = [entry for entry in folders if not rules.refusal(entry.path)]
        found = ((entry, at < len(folders)) for at, entry in enumerate([*folders, *files]))
    entries, more = [], False
    for entry, is_folder in found:
        if len(entries) == LISTED:
            more = True
            break
        info = entry.stat(follow_symlinks=False)
        entries.append({"path": shown(entry.path) + "/"} if is_folder else {
            "path": shown(entry.path), "size": size(info.st_size), "changed": _changed(info)})
    result = {"folder": place.shown, "entries": entries}
    if more:
        result["note"] = f"Chỉ hiện {LISTED} mục đầu; xem từng thư mục con hoặc dùng search_files."
    elif kept:
        result["note"] = f"{kept} mục có vẻ giữ khóa hoặc mật khẩu nên không hiện."
    return result


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", fold(unicodedata.normalize("NFC", text)))


def _name_says(name: str, wanted: list[str]) -> bool:
    """«Xác suất» is in ``XacSuat_ThongKe.pdf`` and in ``Đề thi xác suất.docx``: accents and separators do not count."""
    words = _words(name)
    return bool(wanted) and ("".join(wanted) in "".join(words) or set(wanted) <= set(words))


def _pattern(text: str) -> re.Pattern:
    """The text as written, in small or capital letters, also where a line of a PDF breaks in it."""
    return re.compile(r"\s+".join(map(re.escape, unicodedata.normalize("NFC", text).split())), re.IGNORECASE)


def _kind(name: str) -> int:
    lower = name.lower()
    return 0 if lower.endswith(DOCUMENTS) else 1 if lower.endswith(_NOTES) else 2


def _content(entry: os.DirEntry, document_text: Callable[[str, os.stat_result], str] | None) -> str:
    """The text of a file to search in, or '' when there is none."""
    info = entry.stat(follow_symlinks=False)
    if entry.name.lower().endswith(DOCUMENTS):
        return document_text(entry.path, info) if document_text and info.st_size <= DOCUMENT_BYTES else ""
    if info.st_size > SEARCH_BYTES or entry.name.lower().endswith(_NOT_TEXT):
        return ""
    try:
        with open(entry.path, "rb") as file:
            return decode(file.read(SEARCH_BYTES))[0]
    except (OSError, ValueError):
        return ""


def _lines(content: str, pattern: re.Pattern) -> list[dict]:
    content = unicodedata.normalize("NFC", content.replace("\r\n", "\n"))
    found: dict[int, dict] = {}
    for match in pattern.finditer(content):
        number = content.count("\n", 0, match.start()) + 1
        if number not in found:
            if len(found) == MATCHES:
                break
            start = content.rfind("\n", 0, match.start()) + 1
            end = content.find("\n", match.start())
            found[number] = {"line": number, "text": _around(content[start:end if end >= 0 else len(content)], match.start() - start)}
    return list(found.values())


def _around(line: str, at: int) -> str:
    start = max(0, at - MATCH_CHARS // 3) if len(line) > MATCH_CHARS else 0
    return (("…" if start else "") + line[start:start + MATCH_CHARS] + ("…" if start + MATCH_CHARS < len(line) else "")).strip()


def search_files(text: str, folder: str = "", document_text: Callable[[str, os.stat_result], str] | None = None) -> dict:
    """The files whose name or content has ``text``, on the whole computer or in ``folder``. ``document_text``: the text of a
    Word, PDF, PowerPoint or Excel file, '' when it has none (the app's; the MCP server searches those by name only)."""
    if not text.strip():
        raise Refused("Cần chữ để tìm.")
    wanted, pattern, began = _words(text), _pattern(text), time.monotonic()
    begin = [existing(folder).path] if folder.strip() else _beginnings()
    files: dict[str, dict] = {}
    folders, waiting, cloud, stopped = [], [], 0, False
    for entry, is_folder, number in _walk(begin, began + min(NAMES_SECONDS, SEARCH_SECONDS)):
        named = _name_says(entry.name, wanted)
        if is_folder:
            if named and len(folders) < FOLDERS:
                folders.append(shown(entry.path) + "/")
            continue
        info = entry.stat(follow_symlinks=False)
        waiting.append((not named, _kind(entry.name), number, -info.st_mtime, len(waiting), entry, named))
        if len(waiting) >= SEEN:
            stopped = True
            break
    stopped = stopped or time.monotonic() - began >= min(NAMES_SECONDS, SEARCH_SECONDS)
    opened = 0
    for *_, entry, named in sorted(waiting, key=lambda item: item[:5]):
        late = opened >= SEARCHED or time.monotonic() - began >= SEARCH_SECONDS
        if len(files) >= FOUND or late and not named:
            stopped = True
            break
        info = entry.stat(follow_symlinks=False)
        lines: list[dict] = []
        if info.st_file_attributes & _NOT_HERE:
            cloud += 1
        elif not late:
            opened += 1
            content = _content(entry, document_text)
            if content and not secrets_kept.text(content):
                lines = _lines(content, pattern)
        if named or lines:
            files[shown(entry.path)] = {"path": shown(entry.path), "size": size(info.st_size), "changed": _changed(info), "lines": lines}
    result = {"text": text, "files": list(files.values()), "folders": folders}
    notes = ["Chưa xem hết máy (đủ kết quả hoặc hết giờ tìm): tìm bằng chữ khác, hoặc chỉ một thư mục trong folder, để thấy thêm."] if stopped else []
    if cloud:
        notes.append(f"{cloud} tệp chỉ có trên OneDrive nên chưa tìm trong nội dung; read_file vẫn đọc được.")
    if notes:
        result["note"] = " ".join(notes)
    return result


def read_file(path: str, start_line: int = 1) -> dict:
    """A page of a text file. A Word, PDF, PowerPoint or Excel file is read by the app (``page`` of its text)."""
    place = existing(path)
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
