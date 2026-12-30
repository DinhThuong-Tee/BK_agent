"""The student's own documents next to the official regulations.

They are ranked apart, with the word statistics of the official corpus: a passage's score is then comparable with an
official one, and adding documents changes nothing in the official ranking. At most LIMIT of them join a search, only
when they score close to the best official passage and share two words of substance with the question. BM25 only, no
model.
"""
from __future__ import annotations

from app.core.routing_text import fold
from app.skill_runtime.student_qa.regulations.retrieval import (QUESTION_WORDS, LinearGraphRetriever, RetrievedPassage,
                                                               _terms)
from app.skill_runtime.student_qa.school_updates import store

LIMIT = 2
# Of the best official passage. Measured 2026-12-30 with one long notice added: at 0.5 it joined 15 of the 82 questions of
# evals/regulations/real.jsonl, at 0.7 five, at 0.85 none, and 7 of 7 questions about the notice still found it.
SCORE_SHARE = 0.85
SHARED_WORDS = 2
_cache: tuple[tuple, int, LinearGraphRetriever] | None = None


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


def own_passages(official, query: str, limit: int = LIMIT) -> list[RetrievedPassage]:
    stamp = _stamp()
    if not stamp or not isinstance(official, LinearGraphRetriever):
        return []
    best = official.search(query, 1)
    floor = best[0].score * SCORE_SHARE if best else 0.0
    words = {fold(word) for word in _terms(query)} - {fold(word) for word in QUESTION_WORDS}
    needed = min(SHARED_WORDS, len(words))
    hits = [hit for hit in _view(official, stamp).search(query, limit * 3)
            if hit.score >= floor and len(words & {fold(word) for word in hit.passage.terms}) >= needed]
    return hits[:limit]
