"""PLANNED, NOT USED: no runtime code builds or reads ScheduleEvent (only tests/structure/test_contracts.py).

Its fields are a draft and do not match the stored data; the calendar keeps its own rows (app/skill_runtime/personal_calendar, EventDraft in app/core/tasks/intents.py).
Do not take it as the schema of record (review F141).
"""
from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import Field, model_validator

from app.contracts.base import ContractModel


class ScheduleEventStatus(StrEnum):
    TENTATIVE = "tentative"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class ScheduleSource(StrEnum):
    MANUAL = "manual"
    GOOGLE = "google"
    PORTAL = "portal"


class ScheduleEvent(ContractModel):
    """Normalized event boundary; providers convert their local schema into it."""

    id: UUID | None = None
    title: str = Field(min_length=1, max_length=200)
    start_at: datetime
    end_at: datetime
    timezone: str = "Asia/Ho_Chi_Minh"
    recurrence_rule: str | None = Field(default=None, max_length=500)
    reminder_minutes: int = Field(default=15, ge=0, le=1440)
    category: str = Field(default="personal", max_length=40)
    status: ScheduleEventStatus = ScheduleEventStatus.TENTATIVE
    source: ScheduleSource = ScheduleSource.MANUAL
    external_id: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def validate_interval(self):
        for value in (self.start_at, self.end_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("Ngày/giờ lịch phải có timezone rõ ràng.")
        if self.end_at <= self.start_at:
            raise ValueError("Thời điểm kết thúc phải sau thời điểm bắt đầu.")
        if not self.title.strip():
            raise ValueError("Tên sự kiện không được để trống.")
        return self
