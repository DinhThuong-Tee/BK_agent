"""Validated calendar event shape and the offline pipe-separated event grammar.

Pure contracts: no storage, no network. Chat events (`core.task_helpers.ChatLesson`)
extend `Lesson`; `core.task_intents.fallback` uses `parse_text` when the intent model
is unavailable.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from typing import Any, Literal, Mapping

from pydantic import BaseModel, Field, model_validator


def is_class_event(event: Mapping[str, Any]) -> bool:
    """A saved event that is a class (timetable recorded in the study profile, a registered class put in the calendar),
    not a personal event that happens to name a place: ``event_kind`` "class", ``category`` "study" or a class code.

    The one test of «lớp tiếp theo», /homnay, the walk between two classes, the .ics export and the school week in a
    Telegram reminder."""
    return event.get("event_kind") == "class" or event.get("category") == "study" or bool(event.get("class_code"))


class Lesson(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    day: date
    start: time
    end: time
    room: str = Field(default="", max_length=200)
    reminder_minutes: int = Field(default=15, ge=0, le=1440)
    weekly_until: date | None = None
    category: Literal["study", "work", "personal", "registration"] = "study"
    status: Literal["tentative", "confirmed"] = "confirmed"

    @model_validator(mode="after")
    def validate_times(self):
        if not self.title.strip():
            raise ValueError("Tên sự kiện không được để trống.")
        self.title = self.title.strip()
        if self.start.tzinfo or self.end.tzinfo or self.start.second or self.end.second or self.start.microsecond or self.end.microsecond:
            raise ValueError("Giờ phải có dạng HH:MM, theo giờ Việt Nam.")
        if self.end <= self.start:
            raise ValueError("Giờ kết thúc phải sau giờ bắt đầu trong cùng ngày.")
        if self.weekly_until and not self.day <= self.weekly_until <= self.day + timedelta(days=366):
            raise ValueError("Ngày kết thúc lặp phải trong vòng một năm từ buổi đầu.")
        return self


def parse_text(text: str) -> dict:
    """Parse `ngày | bắt đầu | kết thúc | nội dung [| phòng]` lines; explicit dates only."""
    events, errors = [], []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        parts = [part.strip() for part in line.split("|")]
        try:
            if len(parts) not in (4, 5):
                raise ValueError("Cần 4 hoặc 5 cột ngăn bằng dấu |.")
            raw_day, start, end, title = parts[:4]
            if re.fullmatch(r"\d{2}/\d{2}/\d{4}", raw_day):
                raw_day = datetime.strptime(raw_day, "%d/%m/%Y").date().isoformat()
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_day):
                raise ValueError("Ngày cần dạng YYYY-MM-DD hoặc DD/MM/YYYY.")
            if not all(re.fullmatch(r"\d{2}:\d{2}", value) for value in (start, end)):
                raise ValueError("Giờ cần dạng HH:MM.")
            lesson = Lesson(title=title, day=raw_day, start=start, end=end, room=parts[4] if len(parts) == 5 else "")
            events.append(lesson.model_dump(mode="json"))
        except ValueError as exc:
            errors.append({"line": number, "text": line, "error": str(exc)})
    return {"events": events, "errors": errors}
