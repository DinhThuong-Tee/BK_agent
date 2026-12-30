"""GET /v1/sources/document: the document a cited passage belongs to, for the chat's source panel.

The chat's «Nguồn» list opens a panel that shows the whole document from the corpus (``input/kb_*.md``, copied word
for word from the school's original) and scrolls to the cited passage, highlighted. The passages are split exactly
as the search splits them (``LinearGraphRetriever._split_markdown``), so a citation's ``id`` names one of them.

Read-only and local (``require_loopback_origin``). ``source`` must be a corpus file name, never a path; a document is
every corpus file of the same ``source_id`` (one file for the archive notes, which share an id), in article order.
The text is returned as data: the client renders it with its own Markdown subset, never as HTML.
"""
from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.core.http_guard import require_loopback_origin
from app.core.settings import settings
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
from app.skill_runtime.student_qa.regulations.source_anchor import locate
from app.skill_runtime.student_qa.regulations.source_labels import label
from app.skill_runtime.student_qa.school_updates import store as own_documents

router = APIRouter(tags=["retrieval"])
MAX_PASSAGES = 120  # around the cited one: a programme bundle has hundreds
_FILE = re.compile(r"^kb_[A-Za-z0-9_.-]{1,200}\.md$")
_PART = re.compile(r"^kb_[^_].*?__(?P<sid>.+?)_\d{2,}\.md$")
_ARTICLE = re.compile(r"^Điều\s+(\d+)")
_HIDDEN = (">", "#")  # the passage's heading (shown as its title) and the corpus's own metadata lines
SHARED_IDS = {"thamkhao"}  # archive notes: one id for many unrelated notes


class SourcePassage(BaseModel):
    id: str
    section: str
    text: str


class SourceDocument(BaseModel):
    source_id: str | None
    title: str
    url: str | None = Field(None, description="Trang hoặc PDF gốc của Trường")
    verified: bool
    focus: str | None = Field(None, description="id của đoạn được dẫn; None khi kho đã đổi và không còn đoạn đó")
    anchor_url: str | None = Field(None, description="Link tới đúng đoạn trong bản gốc, nếu tìm được")
    page: int | None = Field(None, description="Trang PDF có đoạn được dẫn")
    before: int = Field(0, description="Số đoạn không gửi ở trước (tài liệu quá dài)")
    after: int = Field(0, description="Số đoạn không gửi ở sau")
    passages: list[SourcePassage]


def _corpus_file(name: str, input_dir: Path) -> Path:
    if not _FILE.match(name):
        raise HTTPException(404, "Không tìm thấy văn bản nguồn này.")
    own = own_documents.file_named(name)  # a document the student added, outside the regulations' folder
    if own:
        return own
    root = input_dir.resolve()
    path = (root / name).resolve()
    if path.parent != root or not path.is_file():
        raise HTTPException(404, "Không tìm thấy văn bản nguồn này.")
    return path


def _sid(name: str) -> str | None:
    match = _PART.match(name)
    return match["sid"] if match else None


def _first_article(passages: list) -> int:
    for passage in passages:
        match = _ARTICLE.match(passage.section)
        if match:
            return int(match[1])
    return 10**6


def document_passages(path: Path) -> list:
    """The passages of ``path``'s document: every corpus file of its source id, in article order (then file name)."""
    sid = _sid(path.name)
    parts = [path] if not sid or sid in SHARED_IDS else \
        [item for item in path.parent.glob(f"kb_*__{sid}_*.md") if _sid(item.name) == sid] or [path]
    split = sorted(((item.name, LinearGraphRetriever._split_markdown(item)) for item in parts),
                   key=lambda pair: (_first_article(pair[1]), pair[0]))
    return [passage for _, passages in split for passage in passages]


def _shown(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(_HIDDEN)).strip()


def source_document(source: str, passage: str | None = None, input_dir: Path | None = None) -> SourceDocument:
    path = _corpus_file(source, input_dir or settings.input_dir)
    passages = document_passages(path)
    cited = next((item for item in passages if item.id == passage), None)
    labelled = label(path.name, cited.text if cited else "")
    anchor = locate(labelled.source_id, labelled.url, cited.text) if cited and labelled.verified else None
    index = passages.index(cited) if cited else 0
    start = max(0, min(index - MAX_PASSAGES // 2, len(passages) - MAX_PASSAGES))
    window = passages[start:start + MAX_PASSAGES]
    return SourceDocument(
        source_id=labelled.source_id, title=labelled.title, url=labelled.url, verified=labelled.verified,
        focus=cited.id if cited else None, anchor_url=anchor.url if anchor else None,
        page=anchor.page if anchor else None, before=start, after=len(passages) - start - len(window),
        passages=[SourcePassage(id=item.id, section=item.section, text=_shown(item.text)) for item in window])


@router.get("/v1/sources/document", response_model=SourceDocument)
def get_source_document(request: Request, source: str = Query(max_length=220),
                        passage: str | None = Query(None, max_length=260)) -> SourceDocument:
    """Văn bản chứa một đoạn được dẫn nguồn, để khung «Nguồn» cuộn tới và tô sáng đoạn đó."""
    require_loopback_origin(request)
    return source_document(source, passage)
