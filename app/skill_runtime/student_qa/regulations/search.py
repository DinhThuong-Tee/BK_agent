"""Regulation retrieval tool; LinearRAG and GraphRAG remain internal backends."""
from __future__ import annotations

import contextvars
import re
import threading
import time
import unicodedata
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace

from app.contracts.regulations import RegulationSearchInput, RegulationSearchResult
from app.skill_runtime.student_qa.regulations.graphrag_adapter import MicrosoftGraphRAGAdapter
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
from app.skill_runtime.student_qa.regulations.routing import QuestionRouter, RetrievalPlan
from app.schemas import GRAPH_LED_MODES, Citation, RetrievalMode, RetrievalStatus
from app.core import progress
from app.core.persona.personalization import search_profile
from app.core.pii import redact_user_text
from app.core.routing_text import fold, rule_text
from app.skill_runtime.student_qa.regulations.context_selection import RegulationSelection, select_regulation_passages
from app.skill_runtime.student_qa.regulations.source_anchor import locate
from app.skill_runtime.student_qa.regulations.source_labels import label
from app.skill_runtime.student_qa.school_updates.search import own_passages
from app.skill_runtime.student_qa.school_updates.store import USER_MARKER, USER_NAME


# Students do not know the corpus codes ("THAM_KHAO", note "S011", file names); the model is told
# what an archive note is in words it can repeat to them.
ARCHIVE_NAME = "Tài liệu tổng hợp tham khảo (chưa đối chiếu với văn bản gốc của Trường)"
_ARCHIVE_SCOPE = re.compile(r"Nguồn:\s*S\d{3};\s*THAM_KHAO\.?")
# Owner-approved outside references (news, official fanpages, government texts): files "kb_<topic>__tk-<slug>_NN.md",
# context line "Nguồn: tk-…; THAM_KHAO_NGOAI (<publisher>; truy cập <date>)." (scripts/corpus_builder_v4.py).
EXTERNAL_NAME = "Thông tin tham khảo ngoài website chính thức của Trường (chưa đối chiếu với văn bản của Trường)"
_EXTERNAL_SCOPE = re.compile(r"Nguồn:\s*tk-[a-z0-9-]+;\s*THAM_KHAO_NGOAI\s*\(([^)]*)\)\.?")


def readable(text: str) -> str:
    text = _EXTERNAL_SCOPE.sub(lambda m: f"Nguồn: {EXTERNAL_NAME}; nơi đăng: {m[1]}.", text)
    return _ARCHIVE_SCOPE.sub(f"Nguồn: {ARCHIVE_NAME}.", text)


GRAPH_HEADER = ("[Microsoft GraphRAG — bản tổng hợp tự động, chưa đối chiếu với văn bản gốc; chỉ dùng điều "
                "khớp với các đoạn có nguồn ở trên]")
_DATA_REFS = re.compile(r"\s*\[Data:[^\]]*\]")
# The plan of a local or global question whose GraphRAG query gave nothing: it is answered from the passages.
FALLBACK_REASON = "GraphRAG không trả lời được nên dùng các văn bản tìm được."
GLOBAL_WAIT = "Đang tổng hợp toàn bộ đồ thị tri thức (khoảng 1 phút)"


OFFICIAL_MINIMUM = 2     # official passages kept among the six given to the model
OFFICIAL_SCORE_SHARE = 0.6  # ...when their BM25 score is at least this share of the best hit
ARCHIVE_MARKER = "__thamkhao_"
EXTERNAL_MARKER = "__tk-"


def is_reference(source: str) -> bool:
    """Archive notes and outside references: both give way to official passages and are labelled unchecked."""
    return ARCHIVE_MARKER in source or EXTERNAL_MARKER in source


def with_official_passages(selection: RegulationSelection, bm25, question: str, limit: int) -> RegulationSelection:
    """Keep the official text next to the archive notes that summarise it.

    Archive notes (THAM_KHAO) repeat a topic's words and fill all six slots: "Điều kiện bảo lưu là gì?"
    gave only note S011 although QĐ 5445 Điều 16 ranks third in BM25. Down-weighting notes everywhere
    cost 26 points of source hit on the labelled questions (their labels name the notes), so ranking
    stays as is; only the lowest-ranked notes give way to relevant official passages.
    """
    official = [item for item in selection.context if not is_reference(item.passage.source)]
    missing = OFFICIAL_MINIMUM - len(official)
    if missing <= 0:
        return selection
    hits = bm25.search(question, 30)
    if not hits:
        return selection
    floor = hits[0].score * OFFICIAL_SCORE_SHARE
    present = {item.passage.id for item in selection.context}
    extra = [hit for hit in hits if not is_reference(hit.passage.source) and hit.passage.id not in present
             and hit.score >= floor][:missing]
    if not extra:
        return selection

    def merge(items):
        kept = list(items)
        for new in extra:
            archive = [index for index, item in enumerate(kept) if is_reference(item.passage.source)]
            if len(kept) >= limit and archive:
                kept.pop(archive[-1])           # the lowest-ranked note gives way
            elif len(kept) >= limit:
                break
            kept.append(new)
        return kept

    return replace(selection, context=merge(selection.context), citations=merge(selection.citations))


FORM_SLOTS = 2
# "đơn" as a document; not "đơn vị" (unit), "đơn giản" (simple) or "đơn giá" (unit price). A question typed
# with diacritics is read on its own letters, so "dồn" (to pile up) is not "đơn" (review F011); one typed
# without them is read folded.
_FORM_PHRASE = re.compile(r"\b(?:mau don|bieu mau|mau giay|form)\b")
_NOT_FORM = r"(?! (?:{})\b)"
_DON_ACCENTED = re.compile(r"\bđơn\b" + _NOT_FORM.format("vị|giản|thuần|lẻ|giá"))
_DON_FOLDED = re.compile(r"\bdon\b" + _NOT_FORM.format("vi|gian|thuan|le|gia"))
_FORM_TEXT = re.compile(r"mẫu đơn|biểu mẫu|tải tại đây|xem tại đây|tại đây", re.I)
_LINK = re.compile(r"https?://")


def wants_form(question: str) -> bool:
    folded = rule_text(question)
    if _FORM_PHRASE.search(folded):
        return True
    lowered = " ".join(unicodedata.normalize("NFC", question.lower()).split())
    if fold(lowered) != lowered:  # typed with diacritics
        return bool(_DON_ACCENTED.search(lowered))
    return bool(_DON_FOLDED.search(folded))


def with_form_passages(selection: RegulationSelection, bm25, question: str, limit: int) -> RegulationSelection:
    """Put the best passages that name a form and carry its link first.

    "Bạn có đơn bảo lưu không" otherwise retrieves only the archive notes, which say "bảo lưu" often
    but give no form; the forms sit in the Ban Đào tạo table ("23. Xin nghỉ học dài hạn (bảo lưu)…
    Tải tại đây") and the CTT forms pages.
    """
    forms = []
    for hit in bm25.search(f"{question} mẫu đơn biểu mẫu", 300):
        if _FORM_TEXT.search(hit.passage.text) and _LINK.search(hit.passage.text):
            forms.append(hit)
            if len(forms) == FORM_SLOTS:
                break
    if not forms:
        return selection
    ids = {item.passage.id for item in forms}
    context = forms + [item for item in selection.context if item.passage.id not in ids][:max(0, limit - len(forms))]
    citations = forms + [item for item in selection.citations if item.passage.id not in ids][:max(0, limit - len(forms))]
    return replace(selection, context=context, citations=citations)


# A local or global question reads its own passages and up to this many more, found with the points of the GraphRAG
# summary: the summary names topics the question does not ("tổng quan" names none), the passages back them.
GRAPH_PASSAGES = 6
GRAPH_POINTS = 12          # of the summary, searched one by one
GRAPH_POINT_CHARS = (60, 600)  # a shorter point says too little to search with; a longer one is cut
_MARKDOWN = re.compile(r"[#*_`>|]+")


def graph_points(text: str) -> list[str]:
    """The points of a GraphRAG summary, each paragraph with the headings above it, without record ids or marks."""
    points, headings = [], []
    for block in re.split(r"\n\s*\n|\n(?=#)|(?<=\n)(?=#)", _DATA_REFS.sub("", text)):
        lines = [line for line in block.strip().splitlines() if line.strip()]
        while lines and lines[0].startswith("#"):
            level = len(lines[0]) - len(lines[0].lstrip("#"))
            headings = [item for item in headings if item[0] < level] + [(level, lines.pop(0))]
        body = " ".join(" ".join(lines).split())
        if len(body) >= GRAPH_POINT_CHARS[0]:
            title = headings[-1][1] if headings else ""
            points.append(" ".join(_MARKDOWN.sub(" ", f"{title} {body}").split())[:GRAPH_POINT_CHARS[1]])
    return points[:GRAPH_POINTS]


def with_graph_passages(selection: RegulationSelection, retriever, summary: str) -> RegulationSelection:
    """Add the passages that match the summary's points best: the first of every point, then the second."""
    found = [retriever.search(point, 2) for point in graph_points(summary)]
    known = {item.passage.id for item in selection.context}
    extra = []
    for rank in range(2):
        for hits in found:
            if len(hits) > rank and hits[rank].passage.id not in known and len(extra) < GRAPH_PASSAGES:
                known.add(hits[rank].passage.id)
                extra.append(hits[rank])
    return replace(selection, context=[*selection.context, *extra], citations=[*selection.citations, *extra])


# The passages of a question searched ahead (``prefetch``) wait this long for the search that asks for them; a few at
# most. They come from the corpus on this computer only (BM25 and the local E5 model), never from GraphRAG.
PREFETCH_SECONDS = 60
PREFETCH_KEPT = 4
_prefetcher = ThreadPoolExecutor(max_workers=1, thread_name_prefix="regulations-prefetch")


def context_header(source: str, section: str, text: str) -> str:
    """The "[Nguồn: …]" line the answer model sees above a passage; scripts/benchmark_answers.py shows its judge the same."""
    # "Trang:" is the page the passage comes from, so a form is answered with the page that
    # lists it (see app/skill_runtime/student_qa/links.py::page_links), not a bare file download.
    if ARCHIVE_MARKER in source:
        return f"[Nguồn: {ARCHIVE_NAME} | {section}]"
    page = label(source, text).url
    name = EXTERNAL_NAME if EXTERNAL_MARKER in source else USER_NAME if USER_MARKER in source else source
    return f"[Nguồn: {name} | {section}" + (f" | Trang: {page}]" if page else "]")


class RegulationsSearchTool:
    """Return retrieved evidence with provenance; answer generation stays outside the tool.

    ``prefetch`` starts the passage search (not GraphRAG, which calls a paid model) of a question in the background;
    ``search`` with the same query, mode and search profile within ``PREFETCH_SECONDS`` takes those passages instead
    of searching again (waiting for them when the search is still running). The agent loop asks for it with the
    student's words while its model decides (goal 3b of docs/optimization_goals.md): a regulations question is
    searched with those words, so the search is done when the decision arrives. The passages are the same either way.
    """

    def __init__(self, linear: LinearGraphRetriever, graph: MicrosoftGraphRAGAdapter,
                 router: QuestionRouter | None = None, top_k: int = 6, *,
                 bm25: LinearGraphRetriever | None = None,
                 context_variant: str = "off", hybrid_enabled: bool = False) -> None:
        self.linear = linear
        self.graph = graph
        self.router = router or QuestionRouter()
        self.top_k = top_k
        self.bm25 = bm25 or linear
        self.context_variant = context_variant
        self.hybrid_enabled = hybrid_enabled
        self._prefetched: dict[tuple, tuple[float, Future]] = {}
        self._prefetch_lock = threading.Lock()

    def _passages(self, raw_query: str, mode: RetrievalMode):
        """The query as searched, the plan and the passages selected: everything of a search before GraphRAG."""
        # A question typed without diacritics gets them back first, so BM25, the vectors and
        # GraphRAG all see the words the regulations use.
        restore = getattr(self.bm25, "restore_diacritics", None)
        query = restore(raw_query) if restore else raw_query
        plan = self.router.plan(query, mode)
        if (mode is RetrievalMode.AUTO and plan.mode is RetrievalMode.GLOBAL
                and not getattr(self.graph, "global_enabled", True)):
            plan = RetrievalPlan(RetrievalMode.HYBRID, "GraphRAG global đang tắt nên dùng hybrid.")
        selection = select_regulation_passages(
            query, self.linear, self.bm25, self.top_k,
            variant=self.context_variant, hybrid_enabled=self.hybrid_enabled,
        )
        selection = with_official_passages(selection, self.bm25, query, self.top_k)
        if wants_form(query):
            selection = with_form_passages(selection, self.bm25, query, self.top_k)
        # The documents the student added themselves: after the official passages, at most two.
        own = own_passages(self.bm25, query, vectors=self.linear)
        if own:
            selection = replace(selection, context=[*selection.context, *own], citations=[*selection.citations, *own])
        return query, plan, selection

    @staticmethod
    def _prefetch_key(query: str, mode: RetrievalMode) -> tuple:
        return query, mode, search_profile.get()  # the profile steers the ranking (retrieval.py)

    def prefetch(self, query: str, mode: RetrievalMode = RetrievalMode.AUTO) -> None:
        """Search the passages of ``query`` in the background, with this turn's search profile."""
        key = self._prefetch_key(query, mode)
        with self._prefetch_lock:
            if key in self._prefetched:
                return
            context = contextvars.copy_context()
            future = _prefetcher.submit(context.run, self._passages, query, mode)
            self._prefetched[key] = (time.monotonic(), future)
            while len(self._prefetched) > PREFETCH_KEPT:
                self._prefetched.pop(next(iter(self._prefetched)))

    def _take_prefetched(self, query: str, mode: RetrievalMode):
        with self._prefetch_lock:
            kept = self._prefetched.pop(self._prefetch_key(query, mode), None)
        if kept is None or time.monotonic() - kept[0] > PREFETCH_SECONDS:
            return None
        try:
            return kept[1].result()
        except Exception:  # noqa: BLE001 - the search below runs it again and reports its own error
            return None

    def search(self, request: RegulationSearchInput) -> RegulationSearchResult:
        query, plan, selection = (self._take_prefetched(request.query, request.mode)
                                  or self._passages(request.query, request.mode))
        use_graph = plan.mode is not RetrievalMode.LINEAR
        if not selection.context:
            # GraphRAG only adds to cited passages: without one, its unchecked summary would be the whole answer
            # (a greeting or emoji matched no word and was answered from it with no citation, skills review #1).
            use_graph = False
            graph_context, graph_status = None, "Không gọi GraphRAG vì không có đoạn văn bản nào khớp câu hỏi."
        else:
            names = getattr(self.bm25, "public_names", lambda text: [])(query)  # "Trần Đại Nghĩa" is a scholarship (#7)
            method = "global" if plan.mode is RetrievalMode.GLOBAL else "local"
            if use_graph and method == "global":
                progress.detail(GLOBAL_WAIT)
            graph_context, graph_status = None, "GraphRAG không được dùng cho câu hỏi này."
            if use_graph:
                asked = redact_user_text(query, keep=names)
                graph_context, graph_status = (self.graph.query(asked, "global") if method == "global"
                                               else self.graph.query(asked))
        if plan.mode in GRAPH_LED_MODES and not graph_context:
            if use_graph:
                plan = RetrievalPlan(RetrievalMode.LINEAR, FALLBACK_REASON)
        elif plan.mode in GRAPH_LED_MODES:
            selection = with_graph_passages(selection, self.linear, graph_context)
        if graph_context:
            # The CLI returns free text without a verifiable source passage.
            graph_status = "GraphRAG chưa có nguồn kiểm chứng cho phần nội dung tổng hợp."
        evidence = "\n\n".join(f"{context_header(item.passage.source, item.passage.section, item.passage.text)}\n"
                               f"{readable(item.passage.text)}" for item in selection.context)
        if graph_context:
            # Labelled as unchecked and without its "[Data: …]" record ids, so the answer model does not treat it
            # as a source of the regulations or copy the ids (review F128).
            evidence = f"{evidence}\n\n{GRAPH_HEADER}\n{_DATA_REFS.sub('', graph_context).strip()}".strip()
        citations = []
        for item in selection.citations:
            source = label(item.passage.source, item.passage.text)
            anchor = locate(source.source_id, source.url, item.passage.text) if source.verified else None
            citations.append(Citation(
                id=item.passage.id, source=item.passage.source, section=item.passage.section,
                excerpt=item.passage.text[:280].replace("\n", " "), score=item.score,
                retriever="hybrid" if item.score_kind == "rrf" else "linear",
                source_id=source.source_id, title=source.title, url=source.url, verified=source.verified,
                anchor_url=anchor.url if anchor else None, page=anchor.page if anchor else None,
            ))
        return RegulationSearchResult(
            query=request.query,
            citations=citations,
            context=evidence,
            retrieval=RetrievalStatus(
                linear=bool(selection.context), graph=bool(graph_context), graph_message=graph_status,
                selected_mode=plan.mode, selection_reason=plan.reason,
            ),
        )
