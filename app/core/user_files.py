"""The student's files a skill's script may read, and the ones it wrote that may be saved (owner, 2026-12-28).

Two things are held here, in memory only (never a copy on disk) and for ``KEPT_SECONDS`` at most: the original bytes of a
file attached to the chat, until a script card asks for them, and what a script wrote, until «Lưu về máy». Restarting the
app or deleting the conversation forgets them. ``problem`` is the one rule for both ways and for the desktop window's Save
dialog (desktop/bridge.py): four types, ``MAX_FILE`` bytes, and the content must be what the name says."""
from __future__ import annotations

import io
import threading
import time
import zipfile
from pathlib import PurePosixPath

from app.core.skills.api import UserFile

TYPES = {".xlsx": "Excel", ".pdf": "PDF", ".csv": "CSV", ".txt": "văn bản"}
ALLOWED = "chỉ nhận tệp .xlsx, .pdf, .csv và .txt"
MAX_FILE = 8 * 1024 * 1024
KEPT_SECONDS = 3600  # as long as the attachment's text (chat_store.put_attachment)
MAX_KEPT = 64 * 1024 * 1024  # bytes of all kept files; the oldest go first

_kept: dict[tuple[str, str], tuple[float, UserFile]] = {}
_guard = threading.Lock()


def suffix(name: str) -> str:
    return PurePosixPath(name).suffix.lower()


def problem(name: str, data: bytes) -> str | None:
    """Why this file may not go into a script or be saved from one, or None."""
    kind = suffix(name)
    if kind not in TYPES:
        return ALLOWED
    if len(data) > MAX_FILE:
        return f"tệp quá {MAX_FILE // (1024 * 1024)} MB"
    if not data:
        return "tệp rỗng"
    wrong = f"nội dung không phải tệp {TYPES[kind]}"
    if kind == ".xlsx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as book:
                names = set(book.namelist())
        except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError):
            return wrong
        if any(name.lower().endswith("vbaproject.bin") for name in names):
            return "tệp Excel có macro"
        return None if {"[Content_Types].xml", "xl/workbook.xml"} <= names else wrong
    if kind == ".pdf":
        return None if b"%PDF-" in data[:1024] else wrong
    try:
        return wrong if "\x00" in data.decode("utf-8-sig") else None
    except UnicodeDecodeError:
        return "tệp chữ không ở mã UTF-8"


def checked(name: str, data: bytes) -> UserFile:
    """The file with its bytes, or without them and with the reason."""
    why = problem(name, data)
    return UserFile(name, len(data), b"" if why else data, why)


def _drop_old(now: float) -> None:
    for key in [key for key, (expires, _) in _kept.items() if expires <= now]:
        del _kept[key]


def keep(session: str, key: str, file: UserFile) -> None:
    with _guard:
        now = time.monotonic()
        _drop_old(now)
        _kept[session, key] = (now + KEPT_SECONDS, file)
        while sum(len(item.data) for _, item in _kept.values()) > MAX_KEPT:
            del _kept[next(iter(_kept))]


def get(session: str, key: str) -> UserFile | None:
    with _guard:
        expires, file = _kept.get((session, key), (0.0, None))
        return file if expires > time.monotonic() else None


def forget(session: str) -> None:
    """The conversation was deleted: its files go too."""
    with _guard:
        for key in [key for key in _kept if key[0] == session]:
            del _kept[key]


def purge() -> None:
    """The hourly cleanup (app/core/retention.py)."""
    with _guard:
        _drop_old(time.monotonic())
