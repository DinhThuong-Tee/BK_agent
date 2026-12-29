"""Edited copies of the student's files (docs/computer_files.md «Bản sửa»; owner, 2026-12-30: never in the file itself).

The agent reads a file of the computer and makes an edited copy of it, or a new file, in ``KEPT/<id>/`` of the app's own
data. The student looks at it in the app, page by page, beside the old one and with every changed line (``info``, ``view``,
``page``), and then saves it where they want or drops it. Nothing in this module writes outside ``KEPT`` except ``save``,
to the place the student picked in Windows' Save dialog, and that refuses the file the copy was made from.

A copy is edited further under its own path, ``ban-sua/<id>/<name>``: that makes another copy, still compared with the
file of the computer it began with."""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

from app.core import changed_lines, masked_names
from app.core import files as disk
from app.core.documents import formats, office, pdf
from app.core.documents.ooxml import Unreadable
from app.core.paths import HOME
from mcp_servers.services.computer_files import inside, places, reading

logger = logging.getLogger(__name__)
KEPT = HOME / "data" / "file-copies"
KEEP_DAYS = 30
KEEP = 50
PREFIX = "ban-sua"
MAX_BYTES = 20_000_000
NEW_CHARS = 12_000     # new text of one copy
SHOWN_LINES = 3_000    # changed lines kept for the page
_ID = re.compile(r"[a-z]{12}\Z")
_LETTERS = "bcdfghjkmnpqrstvwxz"  # no digits, which would be masked as a student's number, and no words
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_lock = threading.Lock()
_showing = threading.Lock()
GONE = "App không còn giữ bản sửa này (bạn đã bỏ, hoặc đã quá 30 ngày)."


class CopyError(Exception):
    """The copy cannot be made, shown or saved; the message says why."""


def is_copy(path: str) -> bool:
    return path.strip().replace("\\", "/").startswith(PREFIX + "/")


def _id_of(path: str) -> str:
    return path.strip().replace("\\", "/").split("/")[1]


def _record(copy_id: str) -> dict:
    if not _ID.match(copy_id):
        raise KeyError(copy_id)
    try:
        found = json.loads((KEPT / copy_id / "record.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise KeyError(copy_id) from None
    return found


def data(copy_id: str, side: str = "new") -> bytes:
    """The bytes of the copy, or of the file as it was (``old``; b"" for a new file). KeyError when it is gone."""
    found = _record(copy_id)
    if side == "old" and not found["source"]:
        return b""
    try:
        return (KEPT / copy_id / ("new.bin" if side == "new" else "old.bin")).read_bytes()
    except OSError:
        raise KeyError(copy_id) from None


def read(path: str) -> tuple[str, bytes]:
    """(name, bytes) of an edited copy by its path."""
    try:
        copy_id = _id_of(path)
        return _record(copy_id)["name"], data(copy_id)
    except (KeyError, IndexError):
        raise CopyError(GONE) from None


# --- Making -----------------------------------------------------------------------------------------------------------

def make(summary: str, path: str, edits: list[dict] | None = None, cells: list[dict] | None = None, content: str | None = None) -> dict:
    """A copy of ``path`` with the edits, or with ``content`` a new file named ``path``; its record. CopyError: none is made."""
    try:
        places.check()
        _check_new_text(edits, cells, content)
        if content is not None:
            if edits or cells:
                raise CopyError("Tạo tệp mới chỉ dùng content; sửa tệp có sẵn thì dùng edits hoặc cells.")
            name = _file_name(path)
            return _keep(summary, name, "", b"", formats.made(name, content))
        if is_copy(path):
            found = _record(_id_of(path))
            name, source, before, old = found["name"], found["source"], data(found["id"]), data(found["id"], "old")
        else:
            place = reading.existing(masked_names.real_path(path))
            before = old = reading.read_bytes(place, MAX_BYTES)
            name, source = place.name, place.shown
            if formats.suffix(name) in formats.OLD:
                ending = formats.suffix(name)
                before = old = office.modern(before, ending)
                name = name[:-len(ending)] + office.MODERN[ending]
            name = _copy_name(name)
        after = formats.edited(name, before, edits, cells)
        if formats.kind(name, before) == formats.TEXT and after == before or after != before and formats.text(name, after) == formats.text(name, before):
            raise CopyError("Đề xuất không đổi chữ nào trong tệp.")
        return _keep(summary, name, source, old, after)
    except KeyError:
        raise CopyError(GONE) from None
    except (Unreadable, places.Unavailable, inside.Refused) as failure:
        raise CopyError(str(failure)) from None


def _check_new_text(edits, cells, content) -> None:
    new = [content or "", *(edit["new"] for edit in edits or ()), *(cell["value"] for cell in cells or ())]
    if sum(map(len, new)) > NEW_CHARS:
        raise CopyError(f"Mỗi lần chỉ viết tối đa {NEW_CHARS} ký tự mới; chia thành nhiều lần, lần sau sửa tiếp trên bản sửa.")
    refused = masked_names.refusal("\n".join([*new, *(edit["old"] for edit in edits or ())]))
    if refused:
        raise CopyError(refused)


def _file_name(path: str) -> str:
    name = _UNSAFE.sub("_", path.replace("\\", "/").rsplit("/", 1)[-1]).strip(" .")
    if not name or masked_names.MASKED.search(path):
        raise CopyError("Cần tên cho tệp mới, ví dụ Tóm tắt.docx, không có phần đã che.")
    return name[-120:]


def _copy_name(name: str) -> str:
    stem, ending = os.path.splitext(name)
    return f"{stem} (bản sửa){ending}"


def _keep(summary: str, name: str, source: str, old: bytes, new: bytes) -> dict:
    lines = changed_lines.between(formats.text(name, old) if source else "", formats.text(name, new))
    counts = {kind: sum(line["kind"] == kind for line in lines) for kind in ("add", "del")}
    copy_id = "".join(secrets.choice(_LETTERS) for _ in range(12))
    found = {"id": copy_id, "at": time.time(), "name": name, "source": source, "summary": " ".join(summary.split()), "kind": formats.kind(name, new),
             "added": counts["add"], "removed": counts["del"], "size": len(new), "cut": len(lines) > SHOWN_LINES, "lines": lines[:SHOWN_LINES]}
    place = KEPT / copy_id
    with _lock:
        try:
            place.mkdir(parents=True)
            if source:
                (place / "old.bin").write_bytes(old)
            (place / "new.bin").write_bytes(new)
            (place / "record.json").write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")  # last: without it there is no copy
        except OSError:
            shutil.rmtree(place, ignore_errors=True)
            raise CopyError("Chưa làm được bản sửa: ổ đĩa đầy hoặc không ghi được vào dữ liệu của app.") from None
    return found


def path_of(found: dict) -> str:
    return f"{PREFIX}/{found['id']}/{found['name']}"


# --- Showing ----------------------------------------------------------------------------------------------------------

def brief(found: dict) -> dict:
    return {key: found[key] for key in ("id", "at", "name", "source", "summary", "kind", "added", "removed", "size")}


def info(copy_id: str) -> dict:
    """What the page shows of a copy, with its changed lines."""
    found = _record(copy_id)
    return {**brief(found), "cut": found["cut"], "lines": found["lines"]}


def recent(limit: int = KEEP) -> list[dict]:
    """The copies kept, newest first."""
    if not KEPT.is_dir():
        return []
    found = []
    for place in KEPT.iterdir():
        try:
            found.append(brief(_record(place.name)))
        except KeyError:
            continue
    return sorted(found, key=lambda item: -item["at"])[:limit]


def _as_pdf(copy_id: str, side: str) -> bytes | None:
    """The file as a PDF to show its pages: itself, or made by Office once and kept; None for a text file."""
    found = _record(copy_id)
    if found["kind"] == formats.PDF:
        return data(copy_id, side)
    if found["kind"] == formats.TEXT:
        return None
    kept = KEPT / copy_id / f"{side}.pdf"
    with _showing:  # the page may ask twice while Office is at work
        try:
            return kept.read_bytes()
        except OSError:
            pass
        made = office.as_pdf(data(copy_id, side), formats.suffix(found["name"]))
        temporary = kept.with_suffix(".tmp")
        try:
            temporary.write_bytes(made)
            disk.put_in_place(temporary, kept)
        except OSError:
            logger.warning("the pages of a copy were not kept", exc_info=True)
        return made


def view(copy_id: str, side: str) -> dict:
    """How one side is shown: {pages, text, note}: pages as pictures, or its text when it has none."""
    found = _record(copy_id)
    if side == "old" and not found["source"]:
        raise KeyError(copy_id)
    note = ""
    try:
        as_pdf = _as_pdf(copy_id, side)
        if as_pdf is not None:
            return {"pages": pdf.pages(as_pdf), "text": "", "note": ""}
    except Unreadable as failure:
        note = f"{failure} Dưới đây là phần chữ của tệp; tải về vẫn đủ định dạng."
    return {"pages": 0, "text": formats.text(found["name"], data(copy_id, side)), "note": note}


def page(copy_id: str, side: str, number: int, width: int) -> bytes:
    """One page as a PNG. KeyError, IndexError when there is none."""
    try:
        as_pdf = _as_pdf(copy_id, side)
    except Unreadable:
        as_pdf = None
    if as_pdf is None:
        raise IndexError(number)
    return pdf.picture(as_pdf, number, width)


# --- The student's choice ---------------------------------------------------------------------------------------------

def save(copy_id: str, target: str | Path) -> None:
    """Write the copy where the student chose. CopyError for the file it was made from, or another kind of file."""
    try:
        found, content = _record(copy_id), data(copy_id)
    except KeyError:
        raise CopyError(GONE) from None
    ending = formats.suffix(found["name"])
    if formats.suffix(str(target)) != ending:
        raise CopyError(f"Chưa lưu: tên tệp phải có đuôi {ending}.")
    if found["source"] and _same(found["source"], target):
        raise CopyError("Chưa lưu: đó là tệp gốc, app không ghi đè lên nó. Hãy chọn tên hoặc chỗ khác.")
    try:
        Path(target).write_bytes(content)
    except OSError:
        raise CopyError("Chưa lưu được: tệp đang mở trong chương trình khác hoặc thư mục không cho ghi.") from None


def _same(source: str, target: str | Path) -> bool:
    try:
        if os.path.samefile(inside.long(source), inside.long(target)):  # a hard link too
            return True
    except OSError:
        pass
    return os.path.normcase(places.real(source)) == os.path.normcase(places.real(target))


def discard(copy_id: str) -> None:
    _record(copy_id)
    with _lock:
        shutil.rmtree(KEPT / copy_id, ignore_errors=True)


def cleanup(now: float | None = None) -> int:
    """Drop the copies older than KEEP_DAYS and those past KEEP; returns how many went."""
    now, gone = time.time() if now is None else now, 0
    if not KEPT.is_dir():
        return 0
    with _lock:
        kept = sorted((place for place in KEPT.iterdir() if place.is_dir()), key=lambda place: -place.stat().st_mtime)
        for number, place in enumerate(kept):
            if number >= KEEP or now - place.stat().st_mtime > KEEP_DAYS * 86400:
                shutil.rmtree(place, ignore_errors=True)
                gone += 1
    return gone
