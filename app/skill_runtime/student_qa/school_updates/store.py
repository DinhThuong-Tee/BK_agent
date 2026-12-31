"""``HOME/data/user_corpus``: the documents the student added, one folder each, under ``data/`` so that the copies and the
export of the page «Ứng dụng» hold them (app/core/backup.py).

A folder ``u-<id>`` holds ``meta.json`` and ``kb_user__u-<id>_01.md``, named like a file of the regulations so that the
search and the source panel read it the same way. A passage's marker in its file name is USER_MARKER.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

from app.core import paths
from app.core.files import put_in_place

FOLDER = paths.HOME / "data" / "user_corpus"
USER_MARKER = "__u-"
USER_NAME = "Văn bản bạn tự thêm (chưa đối chiếu)"
READER = 2  # of what is read with a page: 1 (or none) had no Word, Excel or PowerPoint file, before that no file at all
_ID = re.compile(r"^u-[0-9a-f]{16}$")
_FILE = re.compile(r"^kb_user__(u-[0-9a-f]{16})_01\.md$")


def doc_id(url: str) -> str:
    return "u-" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def passage_file(found_id: str) -> Path:
    return FOLDER / found_id / f"kb_user__{found_id}_01.md"


def file_named(name: str) -> Path | None:
    """The passage file of this name, for the source panel; None for any other name."""
    match = _FILE.match(name)
    path = passage_file(match[1]) if match else None
    return path if path and path.is_file() else None


def meta(found_id: str) -> dict:
    if not _ID.match(found_id):
        return {}
    try:
        found = json.loads((FOLDER / found_id / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def is_old(about: dict) -> bool:
    """Added before the app read every attached file: read again, it may hold more. A file added by itself has none."""
    return about.get("reader") != READER and not str(about.get("url") or "").lower().endswith(".pdf")


def ids() -> list[str]:
    if not FOLDER.is_dir():
        return []
    return sorted(folder.name for folder in FOLDER.iterdir()
                  if _ID.match(folder.name) and (folder / "meta.json").is_file() and passage_file(folder.name).is_file())


def files() -> list[Path]:
    return [passage_file(found_id) for found_id in ids()]


def add(url: str, text: str, about: dict) -> str:
    """Write one document (again: replaces it). ``text`` is the Markdown of its passages."""
    found_id = doc_id(url)
    folder = FOLDER / found_id
    folder.mkdir(parents=True, exist_ok=True)
    for path, content in ((passage_file(found_id), text),
                          (folder / "meta.json", json.dumps({**about, "url": url}, ensure_ascii=False, indent=2))):
        partial = path.with_suffix(".tmp")
        partial.write_text(content, encoding="utf-8", newline="\n")
        put_in_place(partial, path)
    return found_id


def remove(found_id: str) -> bool:
    if not _ID.match(found_id) or not (FOLDER / found_id).is_dir():
        return False
    shutil.rmtree(FOLDER / found_id, ignore_errors=True)
    if not ids():
        (FOLDER / "vectors.npz").unlink(missing_ok=True)  # school_updates/search.py
    return True
