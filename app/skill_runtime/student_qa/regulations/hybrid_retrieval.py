"""Opt-in BM25/vector rank fusion with exact BM25 fallback."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from threading import Lock, Thread

from app.skill_runtime.student_qa.regulations.retrieval import (
    OUTSIDE_MARKER, POSTGRAD_SOURCE, POSTGRAD_WEIGHT, LinearGraphRetriever, RetrievedPassage,
    cohort_factor, misses_old_cohort, names_engineer, names_postgrad, own_cohort)


OUTSIDE_VECTOR_WEIGHT = 0.97
# After a failed load or rebuild (the ONNX model missing, a broken index), questions use BM25 for this long without
# reading the index again or starting another rebuild. The passages are built once per process, so the failure is
# about this same corpus until the app restarts.
REBUILD_COOLDOWN_SECONDS = 600
logger = logging.getLogger(__name__)


def _file_missing(error: BaseException | None) -> bool:
    while error is not None and not isinstance(error, FileNotFoundError):
        error = error.__cause__
    return error is not None


class HybridNotReady(RuntimeError):
    """The index/model is still loading or rebuilding in another thread; this question uses BM25."""


class HybridRegulationRetriever:
    """Load the optional index/model on first search, never during app startup."""

    def __init__(self, bm25: LinearGraphRetriever, index_path: Path, *, enabled: bool = False,
                 rrf_k: int = 60, model_dir: Path | None = None, embedder=None,
                 auto_build: bool = False) -> None:
        if rrf_k <= 0:
            raise ValueError("RRF k must be positive")
        self.bm25 = bm25
        self.index_path = Path(index_path)
        self.enabled = enabled
        self.rrf_k = rrf_k
        self.model_dir = model_dir
        self.auto_build = auto_build
        self._embedder = embedder
        self._index = None
        self._lock = Lock()
        self._rebuild_thread: Thread | None = None
        self._failed_at: float | None = None  # monotonic time of the last failed load or rebuild

    def _ready(self, wait: bool = True):
        """Return (index, embedder). With ``wait=False`` (a question being answered) it never waits for another
        thread's load, and a stale index is rebuilt in a background thread: meanwhile the question uses BM25
        (review F035; a rebuild after a publish took minutes and held every regulation question)."""
        if self._index is not None:
            return self._index, self._embedder
        if not wait and self._failed_at is not None and time.monotonic() - self._failed_at < REBUILD_COOLDOWN_SECONDS:
            raise HybridNotReady("embedding index failed recently")
        if not self._lock.acquire(blocking=wait):
            raise HybridNotReady("embedding index is loading")
        try:
            if self._index is None:
                from app.skill_runtime.student_qa.regulations.embedding_index import (
                    EmbeddingIndexError, build_index, load_index)
                from app.skill_runtime.student_qa.regulations.embedding_model import LocalE5Embedding

                def embedder_or_load():
                    if self._embedder is not None:
                        return self._embedder
                    if self.model_dir is not None:
                        return LocalE5Embedding(self.model_dir)
                    return LocalE5Embedding()

                try:
                    index = load_index(self.index_path, self.bm25.passages)
                    embedder = embedder_or_load()
                except EmbeddingIndexError:
                    if not self.auto_build:
                        raise
                    if not wait:
                        self._rebuild_in_background()
                        raise HybridNotReady("embedding index is being rebuilt")
                    embedder = embedder_or_load()
                    # input/ changed since the last build: encode only the new or edited passages
                    # with the local model (free), so hybrid never silently degrades to BM25.
                    result = build_index(self.index_path, self.bm25.passages, embedder)
                    logger.warning("embedding_index_rebuilt passages=%s encoded=%s",
                                   result.count, result.encoded)
                    index = load_index(self.index_path, self.bm25.passages)
                self._embedder = embedder
                self._index = index
                self._failed_at = None
        except HybridNotReady:
            raise
        except Exception:
            self._failed_at = time.monotonic()
            raise
        finally:
            self._lock.release()
        return self._index, self._embedder

    def ready_now(self):
        """(index, embedder) without waiting, or None: the student's own documents use the same model
        (school_updates/search.py)."""
        if not self.enabled:
            return None
        try:
            return self._ready(wait=False)
        except Exception:  # noqa: BLE001 - BM25 answers
            return None

    def _rebuild_in_background(self) -> None:
        """Start one rebuild thread (called with the lock held)."""
        if self._rebuild_thread is not None and self._rebuild_thread.is_alive():
            return

        def rebuild():
            try:
                self._ready(wait=True)
            except Exception as exc:
                logger.error("embedding_index_rebuild_failed reason=%s", type(exc).__name__)

        self._rebuild_thread = Thread(target=rebuild, name="embedding-index-rebuild", daemon=True)
        self._rebuild_thread.start()

    def warm(self) -> bool:
        """Load (and if needed rebuild) the index and the model itself ahead of the first question."""
        if not self.enabled:
            return False
        try:
            _, embedder = self._ready()
            # Opening the ONNX session is ~4 s; without this the first question paid it, and a missing or
            # broken model still reported a successful warm-up (review F034).
            load = getattr(embedder, "_load", None)
            if load is not None:
                load()
            return True
        except Exception as exc:
            # No model file: the student has not downloaded it (search_model.py), which is no fault. BM25 answers.
            level = logging.INFO if _file_missing(exc) else logging.ERROR
            logger.log(level, "embedding_hybrid_unavailable reason=%s detail=%s", type(exc).__name__, exc)
            return False

    def reload(self) -> bool:
        """The model has just been downloaded (search_model.py): load it now, not after the wait of an earlier failure."""
        self._failed_at = None
        if self._embedder is not None:
            self._embedder.retry_now()
        return self.warm()

    def search(self, question: str, limit: int) -> list[RetrievedPassage]:
        if not self.enabled or limit <= 0:
            return self.bm25.search(question, limit)
        bm25_results = self.bm25.search(question, max(24, limit))
        if not bm25_results:
            # Not one word of the question is in the regulations ("xyzzy qwerty"): the vectors would still
            # return their nearest passages, so the empty-retrieval answer (no paid model call) never ran
            # (review F009).
            return []
        try:
            import numpy as np

            index, embedder = self._ready(wait=False)
            query = np.asarray(embedder.encode_query(question), dtype=np.float32)
            if query.shape != (index.vectors.shape[1],) or not np.all(np.isfinite(query)):
                raise ValueError("Invalid query embedding")
            by_id = {item.id: item for item in self.bm25.passages}
            similarities = index.vectors @ query
            if not names_postgrad(question):
                # The BM25 rule for postgraduate-only chunks, on the vector side too (review F012): an
                # undergraduate question must not get the master's Điều 35 through the vectors.
                postgrad = np.fromiter((by_id[pid].source.startswith(POSTGRAD_SOURCE) for pid in index.ids),
                                       dtype=bool, count=len(index.ids))
                similarities = np.where(postgrad & (similarities > 0), similarities * POSTGRAD_WEIGHT, similarities)
            old_cohorts = getattr(self.bm25, "old_cohorts", {})
            if old_cohorts:
                # Past-cohort rules leave both lists when the question names none of their cohorts. Ranks are fused, so
                # a down-weighted K65 table still took a place and moved every passage after it (five questions of
                # evals/regulations/real.jsonl lost their answer when the K65 appendices were indexed, 2026-11-26).
                old = np.fromiter((misses_old_cohort(old_cohorts.get(pid), question) for pid in index.ids),
                                  dtype=bool, count=len(index.ids))
                similarities = np.where(old, -np.inf, similarities)
                bm25_results = [item for item in bm25_results
                                if not misses_old_cohort(old_cohorts.get(item.passage.id), question)] or bm25_results
            engineer_only = getattr(self.bm25, "engineer_only_ids", frozenset())
            if engineer_only and not names_engineer(question):
                engineer = np.fromiter((pid in engineer_only for pid in index.ids), dtype=bool, count=len(index.ids))
                similarities = np.where(engineer & (similarities > 0), similarities * POSTGRAD_WEIGHT, similarities)
            own = own_cohort(question)
            scope_cohorts = getattr(self.bm25, "scope_cohorts", {})
            if own is not None and scope_cohorts:
                # The student's own cohort («Cá nhân hóa», chat turns only), as on the BM25 side.
                factor = np.fromiter((cohort_factor(scope_cohorts.get(pid, ()), own, vector=True) for pid in index.ids),
                                     dtype=np.float32, count=len(index.ids))
                similarities = np.where(similarities > 0, similarities * factor, similarities)
            # Outside references (news, government texts) rank below the University's own text on the vector side too,
            # by a light factor: cosine similarities sit close together, and 0.8 (the BM25 factor) dropped them even
            # for "vay vốn tối đa bao nhiêu" that only they answer (2026-11-25: 0.97 kept 8/8 such questions, vague 55/69).
            outside = np.fromiter((OUTSIDE_MARKER in by_id[pid].source for pid in index.ids), dtype=bool, count=len(index.ids))
            similarities = np.where(outside & (similarities > 0), similarities * OUTSIDE_VECTOR_WEIGHT, similarities)
            vector_order = np.argsort(-similarities, kind="stable")[:max(24, limit)]
            bm25_ranks = {item.passage.id: rank for rank, item in enumerate(bm25_results, 1)}
            vector_ranks = {index.ids[int(position)]: rank for rank, position in
                            enumerate(vector_order, 1)}
            scores = {}
            for pid in bm25_ranks.keys() | vector_ranks.keys():
                scores[pid] = (1 / (self.rrf_k + bm25_ranks[pid]) if pid in bm25_ranks else 0)
                scores[pid] += (1 / (self.rrf_k + vector_ranks[pid]) if pid in vector_ranks else 0)
            chosen = sorted(scores, key=lambda pid: (-scores[pid], bm25_ranks.get(pid, 10**9), pid))[:limit]
            # BM25's first passage stays in: it is usually the article whose title the student's words or their
            # alias name, and a vector list that misses it pushed it out ("em có quyền gì": BM25 1st, fused 8th).
            # Kept first, as in the offline comparison (evals/regulations/vague*.jsonl, 2026-11-22).
            top = bm25_results[0].passage.id
            if top not in chosen:
                chosen = [top, *chosen[:limit - 1]]
            return [RetrievedPassage(by_id[pid], round(scores[pid], 8), "rrf") for pid in chosen]
        except Exception as exc:
            logger.warning("embedding_hybrid_fallback reason=%s", type(exc).__name__)
            return self.bm25.search(question, limit)
