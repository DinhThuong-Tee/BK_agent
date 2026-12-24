"""POST /retrieval: the passages of the regulations corpus that match a query, with their sources (SKILL.md).

The same search the chat's regulations answer uses (``StudentAdvisoryService.search``: linear, hybrid, local or global,
as the question router picks), without the answer model: whoever calls it (another agent, a script, curl) writes
its own answer from the passages and cites them. Read-only. Only this machine may call it, and no other website
(``require_loopback_origin``); a body sent without ``Content-Type: application/json`` (``curl -d``) is read as JSON
too, because a browser on another site cannot send it here without an Origin header, which is refused.
"""
from __future__ import annotations

import json
import re
import threading
import time
from collections import OrderedDict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.http_guard import require_loopback_origin
from app.core.persona.personalization import search_profile
from app.schemas import Citation, RetrievalMode

router = APIRouter(tags=["retrieval"])
PASSAGE_CHARS = 1_200  # of each passage handed to the agent loop's model
# The last searches by query, so the agent loop's answer step reuses the passages its search_regulations step found
# instead of searching again (GraphRAG adds about 20 s). Process memory only: never written to disk or the chat state.
# Keyed by the query and the turn's search profile (cohort, level steer the ranking), and kept RECENT_SECONDS only, so a
# search made before a profile change or from POST /retrieval (no profile) is not reused for a personal turn.
RECENT_SEARCHES = 16
RECENT_SECONDS = 300
_recent: OrderedDict = OrderedDict()
_recent_lock = threading.Lock()
_BLOCK = re.compile(r"(?m)^(?=\[Nguồn: )")
_HEADER = re.compile(r"^\[Nguồn: (?P<source>[^|\n]*?) \| (?P<section>[^\n]*?)(?: \| Trang: (?P<page>https?://[^\]\s]+))?\]$")


class RetrievalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=2_000, description="Câu hỏi hoặc từ khóa, ví dụ «đầu ra tiếng Anh»")


class Passage(BaseModel):
    source: str
    section: str
    page: str | None = None
    text: str


class RetrievalResponse(BaseModel):
    query: str
    found: bool = Field(description="Có ít nhất một đoạn có nguồn; False thì đừng trả lời như thể quy chế có nói")
    mode: str = Field(description="linear (BM25 + vector), hybrid (linear + GraphRAG local), local hoặc global "
                                  "(GraphRAG dẫn đường, thêm đoạn văn bản cho từng ý của nó)")
    graph: bool
    graph_message: str | None = None
    passages: list[Passage]
    graph_summary: str | None = Field(None, description="Bản tổng hợp của GraphRAG: chưa đối chiếu, không dùng làm nguồn")
    citations: list[Citation]
    seconds: float


def split_context(context: str) -> tuple[list[Passage], str | None]:
    """The search's context (search.py) as passages, and the GraphRAG summary after them."""
    from app.skill_runtime.student_qa.regulations.search import GRAPH_HEADER

    at = context.find(GRAPH_HEADER)
    evidence, graph = (context, None) if at < 0 else (context[:at], context[at + len(GRAPH_HEADER):].strip() or None)
    passages = []
    for block in _BLOCK.split(evidence):
        block = block.strip()
        if not block:
            continue
        header, _, body = block.partition("\n")
        match = _HEADER.match(header.strip())
        if match:
            passages.append(Passage(source=match["source"].strip(), section=match["section"].strip(),
                                    page=match["page"], text=body.strip()))
    return passages, graph


def _recent_key(query: str) -> tuple:
    return query.strip(), search_profile.get()


def retrieve(query: str) -> RetrievalResponse:
    from app.skill_runtime.student_qa.runtime_service import service

    started = time.monotonic()
    searched = service.search(query.strip(), RetrievalMode.AUTO)
    key = _recent_key(query)
    with _recent_lock:
        _recent[key] = (time.monotonic(), searched)
        _recent.move_to_end(key)
        while len(_recent) > RECENT_SEARCHES:
            _recent.popitem(last=False)
    passages, graph_summary = split_context(searched.context)
    retrieval = searched.retrieval
    return RetrievalResponse(
        query=query, found=bool(retrieval.linear and passages),
        mode=getattr(retrieval.selected_mode, "value", str(retrieval.selected_mode)),
        graph=retrieval.graph, graph_message=retrieval.graph_message, passages=passages,
        graph_summary=graph_summary, citations=searched.citations, seconds=round(time.monotonic() - started, 2))


@router.post("/retrieval", response_model=RetrievalResponse, openapi_extra={"requestBody": {
    "required": True, "content": {"application/json": {"schema": RetrievalRequest.model_json_schema()}}}})
async def retrieval(http_request: Request) -> RetrievalResponse:
    """Tra cứu quy chế, quy định, thủ tục của Trường: trả các đoạn văn bản khớp và nguồn của chúng (không gọi model trả lời)."""
    require_loopback_origin(http_request)
    raw = await http_request.body()
    try:
        payload = RetrievalRequest.model_validate(json.loads(raw.decode("utf-8") or "{}"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(422, 'Cần JSON dạng {"query": "đầu ra tiếng Anh"} (UTF-8).') from None
    except ValidationError as error:
        raise HTTPException(422, error.errors(include_url=False, include_context=False, include_input=False)) from None
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(retrieve, payload.query)


def recent_search(query: str):
    """The search ``retrieve`` made for this query, under the same search profile, in the last RECENT_SECONDS, or None."""
    key = _recent_key(query)
    with _recent_lock:
        kept = _recent.get(key)
        if kept is None:
            return None
        if time.monotonic() - kept[0] > RECENT_SECONDS:
            _recent.pop(key, None)
            return None
        return kept[1]


def merged_searches(searches: list):
    """Several searches as one, for a question of several parts: the first with a cited passage keeps its GraphRAG
    summary and status; the passages and citations the others add follow its own. Their summaries are left out
    (never a source)."""
    from app.skill_runtime.student_qa.regulations.search import GRAPH_HEADER

    base = next((searched for searched in searches if searched.retrieval.linear), searches[0])
    evidence, header, graph = base.context.partition(GRAPH_HEADER)
    blocks = [block.strip() for block in _BLOCK.split(evidence) if block.strip()]
    citations = list(base.citations)
    known = {citation.id for citation in citations}
    for searched in searches:
        if searched is base or not searched.retrieval.linear:
            continue
        for block in _BLOCK.split(searched.context.partition(GRAPH_HEADER)[0]):
            if block.strip() and block.strip() not in blocks:
                blocks.append(block.strip())
        for citation in searched.citations:
            if citation.id not in known:
                citations.append(citation)
                known.add(citation.id)
    context = '\n\n'.join([*blocks, *([header + graph] if header else [])])
    return base.model_copy(update={"context": context, "citations": citations})


# --- the agent loop's search_regulations tool (app/skill_runtime/student_qa/agent_tools.py) ---------------------------

def prefetch(query: str) -> None:
    """Start the passage search ``retrieve(query)`` will make (not GraphRAG), so it is ready when the agent loop's
    model asks for it (AgentTool.prefetch; regulations/search.py). Nothing is searched for an empty query."""
    from app.contracts.regulations import RegulationSearchInput
    from app.skill_runtime.student_qa.runtime_service import service

    if not query.strip():
        return
    request = RegulationSearchInput(query=query.strip()[:30_000], mode=RetrievalMode.AUTO)  # as retrieve() searches it
    service.regulations_tool.prefetch(request.query, request.mode)


def search_for_agent(query: str) -> dict:
    """What the agent loop's model sees: the passages, cut short, and a "found" line for its step."""
    found = retrieve(query)
    titles = list(dict.fromkeys(citation.title or citation.source for citation in found.citations))
    detail = (f"{len(found.passages)} đoạn từ {len(titles)} văn bản: " + "; ".join(titles[:2])
              + (f" và {len(titles) - 2} văn bản khác" if len(titles) > 2 else "")) if found.found else \
        "Không thấy đoạn nào khớp trong quy chế"
    return {
        "found": found.found,
        "passages": [{"source": passage.source, "section": passage.section, "page": passage.page,
                      "text": passage.text[:PASSAGE_CHARS]} for passage in found.passages],
        "sources": [{"title": citation.title or citation.source, "section": citation.section, "url": citation.url}
                    for citation in found.citations],
        "detail": detail,
    }
