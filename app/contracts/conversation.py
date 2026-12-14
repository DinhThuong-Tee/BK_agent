"""PLANNED, NOT USED: no runtime code builds or reads ConversationEnvelope/SkillInvocation (only tests/structure/test_contracts.py).

Its fields are a draft and do not match the stored data; chat requests are app/schemas.py ChatRequest and app/core/skills/api.py Turn.
Do not take it as the schema of record (review F141).
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import Field

from app.contracts.base import ContractModel


class ConversationEnvelope(ContractModel):
    """Stable identifiers and user input used at the orchestrator boundary."""

    conversation_id: UUID
    request_id: UUID
    user_input: str = Field(min_length=1, max_length=30_000)
    project_id: UUID | None = None
    attachment_ids: list[UUID] = Field(default_factory=list, max_length=20)
    state_version: int = Field(default=1, ge=1)


class SkillInvocation(ContractModel):
    skill_id: str = Field(min_length=3, max_length=80, pattern=r"^[a-z][a-z0-9-]*$")
    conversation_id: UUID
    request_id: UUID
    user_input: str = Field(min_length=1, max_length=30_000)
    context: dict[str, Any] = Field(default_factory=dict)
    requested_capabilities: list[str] = Field(default_factory=list, max_length=20)
