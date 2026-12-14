from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import Field, model_validator

from app.contracts.base import ContractModel


class PendingActionStatus(StrEnum):
    DRAFTED = "drafted"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTING = "executing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNKNOWN = "unknown"
    EXPIRED = "expired"


class PendingAction(ContractModel):
    id: UUID
    conversation_id: UUID
    request_id: UUID
    skill_id: str = Field(min_length=3, max_length=80)
    action_type: str = Field(min_length=1, max_length=100)
    status: PendingActionStatus = PendingActionStatus.DRAFTED
    payload: dict[str, Any]
    preview: str = Field(min_length=1, max_length=30_000)
    payload_hash: str = Field(min_length=32, max_length=128)
    idempotency_key: str = Field(min_length=1, max_length=200)
    created_at: datetime
    expires_at: datetime
    approved_at: datetime | None = None
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def validate_timestamps(self):
        timestamps = [self.created_at, self.expires_at, self.approved_at, self.completed_at]
        if any(value is not None and (value.tzinfo is None or value.utcoffset() is None) for value in timestamps):
            raise ValueError("Thời gian của tác vụ phải có timezone.")
        if self.expires_at <= self.created_at:
            raise ValueError("Tác vụ phải hết hạn sau thời điểm tạo.")
        if self.approved_at and self.approved_at < self.created_at:
            raise ValueError("Thời điểm duyệt không thể trước thời điểm tạo.")
        if self.completed_at and self.completed_at < self.created_at:
            raise ValueError("Thời điểm hoàn tất không thể trước thời điểm tạo.")
        return self


def utc_now() -> datetime:
    """Convenience for adapters; no clock is captured in a model default."""
    return datetime.now(timezone.utc)
