"""The typed request the intent model returns (Intent) and its parts; Python validates every field."""
from __future__ import annotations

from datetime import date, time
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, PrivateAttr, field_validator, model_validator

from app.core.codes import semester_code
from app.core.skills import bridge as skill_bridge


# Descriptive fields whose wrong value changes nothing the app does: an unknown value (the model wrote event_kind
# "personal") takes the default instead of failing the whole reply, which then fell to a dead fallback model and told
# the student the AI was down. Fields that decide the action (action, registration_operation, calendar_provider…)
# are not here and stay strict.
TOLERANT_FIELDS = frozenset({'event_kind', 'category', 'status', 'reminder_methods'})


class DefaultedModel(BaseModel):
    @model_validator(mode='before')
    @classmethod
    def restore_defaults(cls, value):
        if not isinstance(value, dict):
            return value
        value = dict(value)
        for name, field in cls.model_fields.items():
            if name in value and value[name] is None and not field.is_required():
                default = field.get_default(call_default_factory=True)
                if default is not None:
                    value[name] = default
            if name in TOLERANT_FIELDS and name in value and not field.is_required():
                allowed = _literal_values(field.annotation)
                if allowed and not _allowed(value[name], allowed):
                    value[name] = field.get_default(call_default_factory=True)
        return value


def _literal_values(annotation) -> set:
    """The values of a Literal annotation, or of a list[Literal[...]] item; empty for anything else."""
    from typing import get_args, get_origin
    if get_origin(annotation) is Literal:
        return set(get_args(annotation))
    if get_origin(annotation) is list and get_args(annotation) and get_origin(get_args(annotation)[0]) is Literal:
        return set(get_args(get_args(annotation)[0]))
    return set()


def _allowed(value, allowed: set) -> bool:
    if isinstance(value, list):
        return bool(value) and all(item in allowed for item in value)
    return value in allowed


class EventDraft(DefaultedModel):
    title: str | None = Field(default=None, max_length=200)
    day: date | None = None
    start: time | None = None
    end: time | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    room: str = Field(default="", max_length=200)
    reminder_minutes: int = Field(default=15, ge=0, le=1440)
    reminder_methods: list[Literal["popup", "email"]] = Field(default_factory=lambda: ["popup"], min_length=1, max_length=2)
    notes: str = Field(default="", max_length=2000)
    category: Literal["study", "work", "personal", "registration"] = "personal"
    status: Literal["tentative", "confirmed"] = "tentative"
    weekdays: list[int] = Field(default_factory=list, max_length=7, description="0=Monday, 6=Sunday; only when user explicitly requests weekly recurrence")
    repeat_until: date | None = None
    course_code: str | None = None
    class_code: str | None = None
    periods: str | None = Field(default=None, description="Exact block: 1-3, 4-6, 7-9 or 10-12")
    event_kind: Literal["appointment", "class", "extra_study", "deadline"] = "appointment"


class AcademicFact(BaseModel):
    code: str = Field(min_length=2, max_length=30)
    title: str | None = None
    credits: Decimal | None = Field(default=None, gt=0, le=60)
    prerequisites: list[str] | None = None
    prerequisite_groups: list[list[str]] | None = None
    equivalents: list[str] | None = None
    # HUST letter scale has 9 steps; "B+" must not fail validation or be rounded to "B".
    minimum_grade: Literal['A+', 'A', 'B+', 'B', 'C+', 'C', 'D+', 'D', 'F'] | None = None
    grade: Literal['A+', 'A', 'B+', 'B', 'C+', 'C', 'D+', 'D', 'F'] | None = None
    minimum_score: Decimal | None = Field(default=None, ge=0, le=10)
    score: Decimal | None = Field(default=None, ge=0, le=10)
    passed: bool | None = None

    @model_validator(mode='after')
    def consistent_academic_result(self):
        if self.prerequisites is not None and self.prerequisite_groups is not None:
            raise ValueError('Chỉ dùng một dạng điều kiện tiên quyết.')
        if self.prerequisite_groups is not None and any(not group for group in self.prerequisite_groups):
            raise ValueError('Mỗi nhóm điều kiện phải có ít nhất một mã.')
        if self.grade is not None and self.passed is not None and self.passed != (self.grade != 'F'):
            raise ValueError('Điểm và trạng thái đạt môn mâu thuẫn.')
        if self.minimum_grade is not None and self.minimum_score is not None:
            raise ValueError('Cần chọn một thang điểm tối thiểu để kiểm tra.')
        return self


class RegistrationItem(BaseModel):
    course_code: str | None = Field(default=None, max_length=30, coerce_numbers_to_str=True)
    class_code: str | None = Field(default=None, max_length=30, coerce_numbers_to_str=True)
    title: str | None = Field(default=None, max_length=200)


class Intent(DefaultedModel):
    _ambiguous_time: tuple[int, ...] | None = PrivateAttr(default=None)
    # "Nhắc tôi 2h …": a time with no day means its next occurrence (other drafts still ask for the day).
    _next_occurrence: bool = PrivateAttr(default=False)

    @model_validator(mode='before')
    @classmethod
    def local_defaults(cls, value):
        if isinstance(value, dict) and value.get('calendar_provider') == 'telegram':
            value = {**value, 'calendar_provider': 'local'}  # the local calendar's name in drafts saved before 2026-12-19
        if isinstance(value, dict) and value.get('calendar_provider') != 'google' and isinstance(value.get('events'), list):
            events = []
            for event in value['events']:
                if isinstance(event, dict) and event.get('reminder_methods') == []:
                    event = {key: item for key, item in event.items() if key != 'reminder_methods'}
                events.append(event)
            return {**value, 'events': events}
        return value

    @model_validator(mode='before')
    @classmethod
    def normalize_single_action(cls, value):
        if not isinstance(value, dict):
            return value
        action = value.get('action')
        allowed = set(skill_bridge.intent_actions())
        if isinstance(action, list) and len(action) == 1:
            action = action[0]
        elif isinstance(action, list) and len(action) > 1 and all(isinstance(item, str) and item in allowed for item in action):
            return {**value, 'action': 'clarify', 'clarification': value.get('clarification') or 'Bạn muốn mình thực hiện việc nào trước trong các yêu cầu vừa nêu?'}
        if isinstance(action, dict):
            candidates = {item for key, item in action.items() if key in {'type', 'name', 'value', 'action'} and isinstance(item, str) and item in allowed}
            if len(candidates) == 1:
                # {"action": {"type": "calendar_delete", "target_index": 2}}: the fields the model nested in the
                # action are kept; a top-level field that is set still wins.
                nested = {key: item for key, item in action.items()
                          if key not in {'type', 'name', 'value', 'action'} and key in cls.model_fields and value.get(key) is None}
                value = {**value, **nested}
                action = candidates.pop()
            elif len(candidates) > 1:
                return {**value, 'action': 'clarify', 'clarification': value.get('clarification') or 'Bạn muốn thêm lịch hay xóa lịch? Mình cần làm rõ trước khi thay đổi.'}
        if isinstance(action, str):
            return {**value, 'action': action}
        return value

    @field_validator('action')
    @classmethod
    def known_action(cls, value):
        if value not in skill_bridge.intent_actions():
            raise ValueError(f'unknown action {value!r}')
        return value
    continuation: bool | None = None
    calendar_provider: Literal['local', 'google'] | None = None
    action: str  # one of the actions the skills declare (skill_bridge.intent_actions()), checked below
    target_task_id: UUID | None = None
    target_event_id: UUID | None = None
    events: list[EventDraft] = Field(default_factory=list, max_length=100)
    registrations: list[RegistrationItem] = Field(default_factory=list, max_length=100)
    semester: str | None = Field(default=None, max_length=40, coerce_numbers_to_str=True)

    @field_validator('semester')
    @classmethod
    def _semester_code(cls, value):
        # "kỳ 1 năm 2026" → "20261"; text that names no year stays as written so the skill can ask (review #14).
        return (semester_code(value) or value) if value else value
    from_day: date | None = None
    to_day: date | None = None
    # The standalone question for advisory (a long regulations question is rewritten at its full length; at 200
    # characters the whole reply failed) or the event name a calendar read/delete filters on.
    query: str = Field(default="", max_length=4000)
    target_index: int | None = Field(default=None, ge=1, le=2000)
    all_matches: bool = False
    delete_series: bool = False
    clarification: str | None = Field(default=None, max_length=1000)
    facts: list[AcademicFact] = Field(default_factory=list, max_length=200)
    credit_limit: Decimal | None = Field(default=None, ge=0, le=200)
    used_credits: Decimal | None = Field(default=None, ge=0, le=200)
    registration_operation: Literal["register", "cancel"] = "register"
