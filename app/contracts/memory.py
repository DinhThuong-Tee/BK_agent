"""PLANNED, NOT USED: no runtime code builds or reads MemoryFact (only tests/structure/test_contracts.py).

Its fields are a draft and do not match the stored data; study facts live in skills/study_profile/scripts (AcademicFact in app/core/tasks/intents.py).
Do not take it as the schema of record (review F141).
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import Field, model_validator

from app.contracts.base import ContractModel


class MemoryFactSource(StrEnum):
    USER_CONFIRMED = "user-confirmed"
    PROVIDER_CONFIRMED = "provider-confirmed"
    DOCUMENT = "document"
    DERIVED = "derived"


class MemoryFact(ContractModel):
    """Consent-aware personal fact; this model does not itself persist data."""

    id: UUID
    namespace: str = Field(min_length=1, max_length=80)
    subject: str = Field(min_length=1, max_length=300)
    predicate: str = Field(min_length=1, max_length=120)
    value: Any
    source: MemoryFactSource
    evidence_ref: str | None = Field(default=None, max_length=500)
    confidence: float | None = Field(default=None, ge=0, le=1)
    confirmed: bool = False
    sensitive: bool = False
    consent_id: UUID | None = None
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def validate_consent_and_time(self):
        if self.sensitive and self.consent_id is None:
            raise ValueError("Dữ kiện nhạy cảm cần consent_id rõ ràng.")
        for value in (self.created_at, self.updated_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("Thời gian memory phải có timezone.")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at không thể trước created_at.")
        return self


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
