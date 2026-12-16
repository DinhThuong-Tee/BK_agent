"""Choose regulation context and citations without mixing BM25 and RRF scores."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever, RetrievedPassage


ContextVariant = Literal["off", "a", "a2", "a3"]


@dataclass(frozen=True, slots=True)
class RegulationSelection:
    context: list[RetrievedPassage]
    citations: list[RetrievedPassage]
    variant: ContextVariant
    fallback_reason: str | None = None
    bm25_overlap: int | None = None
    bm25_candidates: int | None = None


def select_regulation_passages(
    question: str,
    retriever,
    bm25: LinearGraphRetriever,
    limit: int,
    *,
    variant: ContextVariant = "off",
    hybrid_enabled: bool = False,
    bm25_citation_limit: int = 3,
) -> RegulationSelection:
    """Use the old path verbatim unless both opt-in switches are enabled.

    A's optional six-citation limit is for offline comparison only; production
    uses three. A2 cites its first three context passages; A3 cites all six.
    """
    if variant not in ("off", "a", "a2", "a3"):
        raise ValueError(f"Unknown regulation context variant: {variant}")
    if variant == "off" or not hybrid_enabled:
        results = retriever.search(question, limit)
        return RegulationSelection(results, results, "off")

    context = retriever.search(question, 6)
    lexical = bm25.search(question, 6)

    def bm25_fallback(reason: str, overlap: int | None = None,
                      candidates: int | None = None) -> RegulationSelection:
        # A3 (production) cites every passage the model reads, also while the vectors load or rebuild: before,
        # the fallback showed six passages to the model and cited three (skills review #6).
        cited = lexical if variant == "a3" else lexical[:3]
        return RegulationSelection(lexical, cited, variant, reason,
                                   overlap, candidates)

    # HybridRegulationRetriever already falls back on load/embedding errors.
    if not context or any(item.score_kind != "rrf" for item in context):
        return bm25_fallback("hybrid_unavailable")

    if variant == "a2":
        return RegulationSelection(context, context[:3], variant)
    if variant == "a3":
        return RegulationSelection(context, context, variant)

    context_ids = {item.passage.id for item in context}
    candidates = lexical[:bm25_citation_limit]
    citations = [item for item in candidates if item.passage.id in context_ids]
    if not citations:
        return bm25_fallback("empty_intersection", 0, len(candidates))
    return RegulationSelection(context, citations, variant, None,
                               len(citations), len(candidates))
