"""Readable names for cited passages: the document title, decision number and official URL.

Indexed files are named "kb_<topic>__<source_id>_NN.md"; students should see "Quy chế đào tạo 2025
(QĐ 5445/QĐ-ĐHBK)" with a link to the page or PDF, not the file name. Archive notes
("kb_<topic>__thamkhao_NN.md") name their note id in the passage ("Nguồn: S014; THAM_KHAO").
Titles come from data/source_registry.json, written by scripts/rebuild_input.py.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.core.paths import CORPUS
from app.skill_runtime.student_qa.school_updates import store as own_documents

REGISTRY = CORPUS / "data" / "source_registry.json"
_FILE = re.compile(r"^kb_[^_].*?__(?P<sid>.+?)_\d{2,}\.md$")  # builder writes {n:02d}: 3 digits from 100
_ARCHIVE_NOTE = re.compile(r"Nguồn:\s*(S\d{3})\b")


@dataclass(frozen=True, slots=True)
class SourceLabel:
    source_id: str | None
    title: str
    url: str | None
    verified: bool


@lru_cache(maxsize=4)
def _registry(path: str, stamp: int) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _load(path: Path = REGISTRY) -> dict:
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return {}
    return _registry(str(path), stamp)


def label(source: str, text: str = "", registry_path: Path = REGISTRY) -> SourceLabel:
    match = _FILE.match(source)
    sid = match["sid"] if match else None
    if sid == "thamkhao":
        note = _ARCHIVE_NOTE.search(text)
        note_id = note[1] if note else None
        # Students do not know note ids (S011); the chat shows one "chưa đối chiếu văn bản gốc" line.
        return SourceLabel(note_id, "Tài liệu tổng hợp tham khảo", None, False)
    if sid and sid.startswith("u-"):  # a document the student added (school_updates/store.py)
        about = own_documents.meta(sid)
        return SourceLabel(sid, f"{about.get('title') or sid} (bạn tự thêm, chưa đối chiếu)", about.get("url"), False)
    entry = _load(registry_path).get(sid or "", {})
    metadata = entry.get("metadata") or {}
    title = " ".join(str(metadata.get("title") or "").split())
    if not title:
        return SourceLabel(sid, sid or source, metadata.get("source_url"), entry.get("verification") == "DA_DOI_CHIEU")
    decision = metadata.get("decision_number")
    if decision and decision.split("/")[0] not in title:
        title = f"{title} (QĐ {decision})"
    return SourceLabel(sid, title, metadata.get("source_url"), entry.get("verification") == "DA_DOI_CHIEU")
