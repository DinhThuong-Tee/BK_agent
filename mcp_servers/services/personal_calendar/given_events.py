"""The classes an agent outside the app sends with its call (``events``), as the events the calendar services read: the
same code then answers for that agent's own user (owner, 2026-12-25; DECISIONS.md D32). Nothing is read or saved here.

One item is one class on one weekday, or one meeting (the schema ``events`` of the tools' ``outside`` blocks, the same in
all of them; mcp_servers/tests/test_outside.py pins that): ``title``, ``day`` (its first meeting), ``start``, ``end``; ``room``;
``weekly_until`` and/or ``weeks`` ("2-9,11-18", HUST school weeks) when it repeats on that weekday; ``skip_days``;
``class_code``. A repeating class leaves out the university's holidays of config/school_calendar.yaml, and the weeks off
``weeks``, as the app does for the student's own classes. What does not fit is INVALID_INPUT, naming the item.
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, time, timedelta

from app.core import school_calendar
from app.core.clock import LOCAL_TZ
from app.core.timeutil import weekly_rrule
from mcp_servers.core.errors import ErrorCode, ToolError

MAX_SPAN = timedelta(days=366)  # as models.Lesson: a repetition ends within a year


def events(items: list[dict]) -> list[dict]:
    """The saved-event shape of each item: ``id``, ``title``, ``day``, ``start``, ``end``, ``room``, ``recurrence``,
    ``excluded_starts``, ``notes``, ``class_code``, ``category`` "study"."""
    found, ids = [], {}
    for number, item in enumerate(items, 1):
        try:
            event = _event(item)
        except ValueError as failure:
            raise ToolError(ErrorCode.INVALID_INPUT, f"events[{number - 1}] «{item['title'][:60]}»: {failure}") from None
        same = ids[event["id"]] = ids.get(event["id"], 0) + 1
        found.append(event if same == 1 else {**event, "id": f"{event['id']}-{same}"})
    return found


def _event(item: dict) -> dict:
    title = item["title"].strip()
    if not title:
        raise ValueError("title không được để trống.")
    first = _day(item["day"], "day")
    if item["start"] >= item["end"]:
        raise ValueError("end phải sau start trong cùng ngày.")
    # The same class sent again has the same id, so its .ics entry replaces the earlier one in a calendar app.
    key = "|".join((title, item.get("class_code", ""), item["day"], item["start"]))
    event = {"id": "given-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:20], "title": title, "day": item["day"],
             "start": item["start"], "end": item["end"], "room": item.get("room", "").strip(), "category": "study"}
    if item.get("class_code"):
        event["class_code"] = item["class_code"]
    weeks = _weeks(item.get("weeks", ""))
    if weeks:
        event["notes"] = "Tuần học: " + item["weeks"].replace(" ", "")
    last = _last_day(item, first, weeks)
    if last is not None:
        event["recurrence"] = [weekly_rrule([first.weekday()], last)]
        meetings = [first + timedelta(weeks=n) for n in range((last - first).days // 7 + 1)]
        event["excluded_starts"] = [_start(day, item["start"]) for day in meetings if _off(day, weeks)]
        year = school_calendar.year_of(first)
        if year is not None:
            event["school_year"] = year.name
    skipped = {_day(text, "skip_days") for text in item.get("skip_days", [])}
    if skipped:
        event["excluded_starts"] = sorted({*event.get("excluded_starts", []), *(_start(day, item["start"]) for day in skipped)})
    return event


def _start(day: date, clock: str) -> str:
    """The start of the meeting on ``day``, as schedule_times.occurrences writes it."""
    return datetime.combine(day, time.fromisoformat(clock), LOCAL_TZ).isoformat()


def _day(text: str, name: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{name} phải là ngày YYYY-MM-DD có thật.") from None


def _weeks(text: str) -> list[int]:
    if not text:
        return []
    weeks = school_calendar.parse_weeks(text)
    if not weeks or weeks[0] < 1:
        raise ValueError("weeks phải có dạng \"2-9,11-18\".")
    return weeks


def _last_day(item: dict, first: date, weeks: list[int]) -> date | None:
    """The last day of the repetition: ``weekly_until``, or the class's weekday in its last week; None for one meeting."""
    if item.get("weekly_until"):
        last = _day(item["weekly_until"], "weekly_until")
        if not first <= last <= first + MAX_SPAN:
            raise ValueError("weekly_until phải trong vòng một năm từ day.")
        return last
    if not weeks:
        return None
    year = school_calendar.year_of(first)
    monday = year.monday(weeks[-1]) if year else None
    if monday is None:
        raise ValueError("chưa có kế hoạch năm học cho các tuần này; gửi thêm weekly_until.")
    last = monday + timedelta(days=first.weekday())
    if last < first:
        raise ValueError("day nằm sau tuần cuối của weeks.")
    return last


def _off(day: date, weeks: list[int]) -> bool:
    """A weekly class does not meet on this day: a holiday, or a week that is not one of its own."""
    year = school_calendar.year_of(day)
    return year is not None and (day in year.holidays or bool(weeks) and year.week_of(day) not in weeks)
