"""The student's own documents next to the official regulations.

They are ranked apart, so adding documents changes nothing in the official ranking. At most LIMIT of them join a
search. A passage joins by either of two tests against the best official passage: its BM25 score (with the official
corpus's word statistics, one entity hop among the added documents) is close and it shares two words of substance with
the question, which make up most of the question's weight; or its local E5 similarity is about as high. No paid model, no GraphRAG.

The vectors are in ``<FOLDER>/vectors.npz``, encoded in a background thread: a passage without one yet is ranked by BM25.
"""
from __future__ import annotations

import logging
import math
from threading import Lock, Thread

from app.core.routing_text import fold
from app.skill_runtime.student_qa.regulations.embedding_index import (EmbeddingIndexError, build_index, passage_hash,
                                                                     read_index)
from app.skill_runtime.student_qa.regulations.retrieval import (QUESTION_WORDS, LinearGraphRetriever, RetrievedPassage,
                                                               _terms)
from app.skill_runtime.student_qa.school_updates import store

LIMIT = 2
# Of the best official passage. Measured 2026-12-30 with one long notice added: at 0.5 it joined 15 of the 82 questions of
# evals/regulations/real.jsonl, at 0.7 five, at 0.85 none, and 7 of 7 questions about the notice still found it.
SCORE_SHARE = 0.85
SHARED_WORDS = 2
# Of the question's words, weighed by how rare each is in the regulations: a passage sharing only the common ones of an
# unrelated question ("công thức nấu phở bò") stays out. Measured 2026-12-31 (122 added documents, BM25 alone): 16 of 20
# unrelated questions brought a passage without this test, 7 with it.
COVERAGE = 0.6
# The E5 test: at most this far below the best official similarity, and at least the floor. Measured 2026-12-31 with 122
# added documents: E5 similarities sit close together, and no margin alone separates an unrelated question.
VECTOR_MARGIN = 0.005
VECTOR_FLOOR = 0.87
RRF_K = 60
INDEX_NAME = "vectors.npz"
_cache: tuple[tuple, int, LinearGraphRetriever] | None = None
_known: tuple[object, dict] | None = None  # (index file, {passage hash: vector})
_source = None  # the official HybridRegulationRetriever: its model encodes these documents too
_builder: Thread | None = None
_lock = Lock()
logger = logging.getLogger(__name__)


class _Own(LinearGraphRetriever):
    def _load(self, input_dir):
        return [passage for path in store.files() for passage in self._split_markdown(path)]


def _stamp() -> tuple:
    found = []
    for path in store.files():
        try:
            found.append((path.name, path.stat().st_mtime_ns))
        except OSError:
            continue
    return tuple(found)


def _view(official: LinearGraphRetriever, stamp: tuple) -> LinearGraphRetriever:
    """The user's passages, weighed by the official corpus's statistics."""
    global _cache
    if _cache and _cache[0] == stamp and _cache[1] == id(official):
        return _cache[2]
    view = _Own(store.FOLDER)
    view.ensure_built()
    for name in ("document_frequency", "folded_frequency", "counted_passages", "average_length"):
        setattr(view, name, getattr(official, name))
    _cache = (stamp, id(official), view)
    return view


def _all_passages() -> list:
    return [passage for path in store.files() for passage in LinearGraphRetriever._split_markdown(path)]


def _vectors() -> dict:
    """{passage hash: vector} as far as they are encoded, read from the file once."""
    global _known
    path = store.FOLDER / INDEX_NAME
    if _known is None or _known[0] != path:
        try:
            index = read_index(path)
            found = dict(zip(index.hashes, index.vectors))
        except EmbeddingIndexError:
            found = {}
        _known = (path, found)
    return _known[1]


def _build(embedder) -> None:
    """Encode what has no vector yet; again while documents were added meanwhile."""
    global _known
    try:
        while True:
            stamp, path = _stamp(), store.FOLDER / INDEX_NAME
            if not stamp:
                return
            passages = _all_passages()
            build_index(path, passages, embedder)
            index = read_index(path)
            _known = (path, dict(zip(index.hashes, index.vectors)))
            if _stamp() == stamp:
                return
    except Exception as exc:  # noqa: BLE001 - BM25 answers; the next search tries again
        logger.warning("own_documents_vectors_failed reason=%s", type(exc).__name__)


def _start_build(embedder) -> None:
    global _builder
    with _lock:
        if _builder is None or not _builder.is_alive():
            _builder = Thread(target=_build, args=(embedder,), name="own-documents-vectors", daemon=True)
            _builder.start()


def refresh() -> None:
    """Documents were added (or the app has just started): encode them before the next question."""
    ready = _source.ready_now() if _source is not None else None
    if ready and any(passage_hash(passage) not in _vectors() for passage in _all_passages()):
        _start_build(ready[1])


def prepare(source) -> None:
    global _source
    _source = source
    refresh()


def _similar(source, query: str, passages: list) -> list:
    """The added passages E5 finds as close to the question as the regulations, the closest first."""
    ready_now = getattr(source, "ready_now", None)
    ready = ready_now() if ready_now else None
    if not ready:
        return []
    index, embedder = ready
    known = _vectors()
    having = [(passage, known.get(passage_hash(passage))) for passage in passages]
    if any(vector is None for _, vector in having):
        _start_build(embedder)
    having = [(passage, vector) for passage, vector in having if vector is not None]
    if not having:
        return []
    try:
        asked = embedder.encode_query(query)
        floor = max(VECTOR_FLOOR, float((index.vectors @ asked).max()) - VECTOR_MARGIN)
        scored = [(float(vector @ asked), passage) for passage, vector in having]
    except Exception as exc:  # noqa: BLE001 - BM25 alone, as on the official side
        logger.warning("own_documents_vectors_failed reason=%s", type(exc).__name__)
        return []
    return [passage for score, passage in sorted(scored, key=lambda item: -item[0]) if score >= floor]


def _covered(official, words: set, passage) -> float:
    total = official.counted_passages
    weight = {word: math.log(1 + (total - official.folded_frequency[word] + 0.5) / (official.folded_frequency[word] + 0.5))
              for word in words}
    shared = words & {fold(word) for word in passage.terms}
    return sum(weight[word] for word in shared) / (sum(weight.values()) or 1)


def own_passages(official, query: str, limit: int = LIMIT, *, vectors=None) -> list[RetrievedPassage]:
    """``vectors`` is the official hybrid retriever; without it (or without its model) BM25 alone decides."""
    stamp = _stamp()
    if not stamp or not isinstance(official, LinearGraphRetriever):
        return []
    best = official.search(query, 1)
    if not best:
        return []  # not one word of the question is in the regulations: no vector search either, as there
    floor = best[0].score * SCORE_SHARE
    words = {fold(word) for word in _terms(query)} - {fold(word) for word in QUESTION_WORDS}
    needed = min(SHARED_WORDS, len(words))
    view = _view(official, stamp)
    hits = [hit for hit in view.search(query, limit * 3)
            if hit.score >= floor and len(words & {fold(word) for word in hit.passage.terms}) >= needed
            and _covered(official, words, hit.passage) >= COVERAGE]
    similar = _similar(vectors, query, view.passages)[:limit * 3]
    if not similar:
        return hits[:limit]
    scores: dict[str, float] = {}
    by_id = {passage.id: passage for passage in similar} | {hit.passage.id: hit.passage for hit in hits}
    for ranked in ([passage.id for passage in similar], [hit.passage.id for hit in hits]):
        for rank, pid in enumerate(ranked, 1):
            scores[pid] = scores.get(pid, 0) + 1 / (RRF_K + rank)
    chosen = sorted(scores, key=lambda pid: -scores[pid])[:limit]  # a tie keeps the vector order
    return [RetrievedPassage(by_id[pid], round(scores[pid], 8), "rrf") for pid in chosen]
