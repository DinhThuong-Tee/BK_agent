from __future__ import annotations

from pydantic import Field

from app.contracts.base import ContractModel
from app.schemas import Citation, RetrievalMode, RetrievalStatus


class RegulationSearchInput(ContractModel):
    query: str = Field(min_length=1, max_length=30_000)
    mode: RetrievalMode = RetrievalMode.AUTO


class RegulationSearchResult(ContractModel):
    """Evidence contract for the sole globally exposed regulation-search tool."""

    query: str
    citations: list[Citation]
    context: str
    retrieval: RetrievalStatus
