"""Weekly recurrence rules (RFC 5545 RRULE subset) shared by the calendar, the intent model and the study profile.

Only what the app writes is understood: ``RRULE:FREQ=WEEKLY;BYDAY=MO,WE[;UNTIL=YYYYMMDDTHHMMSSZ]``. UNTIL is the
last moment of the local end day (23:59:59, UTC+7) written in UTC.
"""
from __future__ import annotations

from datetime import date, datetime, time, timezone

from app.core.clock import LOCAL_TZ

# HUST class periods (tiết) of the whole day: CTT notice «khung giờ lên lớp» (bài viết 33321, QĐ 80/QĐ-ĐHBK-ĐT, from
# HK2 2018-2019; corpus source tb-khung-gio-len-lop-bv33321-2026). The owner chose this table for every period
# (2026-12-08); it replaced the block table of docs/chat_agent.md (1-3 = 06:45–09:20 …).
PERIOD_TIMES = {1: ("06:45", "07:30"), 2: ("07:30", "08:15"), 3: ("08:25", "09:10"), 4: ("09:20", "10:05"),
                5: ("10:15", "11:00"), 6: ("11:00", "11:45"), 7: ("12:30", "13:15"), 8: ("13:15", "14:00"),
                9: ("14:10", "14:55"), 10: ("15:05", "15:50"), 11: ("16:00", "16:45"), 12: ("16:45", "17:30"),
                13: ("17:45", "18:30"), 14: ("18:30", "19:15")}


def period_span(periods: str | None) -> tuple[str, str] | None:
    """Clock times of a run of periods "1-3", "13-14" or "5": start of the first, end of the last; None otherwise."""
    bounds = [int(value) for value in (periods or "").split("-") if value.strip().isdigit()]
    if len(bounds) == 1:
        bounds *= 2
    if len(bounds) != 2 or not (bounds[0] in PERIOD_TIMES and bounds[1] in PERIOD_TIMES and bounds[0] <= bounds[1]):
        return None
    return PERIOD_TIMES[bounds[0]][0], PERIOD_TIMES[bounds[1]][1]


# The standard blocks of three periods. Shared by the calendar draft and the study profile.
PERIODS = {block: period_span(block) for block in ("1-3", "4-6", "7-9", "10-12")}

RRULE_DAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")  # index = date.weekday()
DAY_INDEX = {code: index for index, code in enumerate(RRULE_DAYS)}
UNTIL_FORMAT = "%Y%m%dT%H%M%SZ"


def weekly_rrule(weekdays, repeat_until: date | None = None) -> str:
    """``RRULE:FREQ=WEEKLY;BYDAY=…`` for weekday numbers (0 = Monday), ending after ``repeat_until`` if given."""
    rule = "RRULE:FREQ=WEEKLY;BYDAY=" + ",".join(RRULE_DAYS[day] for day in sorted(set(weekdays)))
    if repeat_until:
        last = datetime.combine(repeat_until, time(23, 59, 59), LOCAL_TZ)
        rule += ";UNTIL=" + last.astimezone(timezone.utc).strftime(UNTIL_FORMAT)
    return rule


def rrule_parts(rule: str) -> dict[str, str]:
    """``{"FREQ": "WEEKLY", "BYDAY": "MO,WE", …}``; an empty rule gives ``{}``."""
    return dict(chunk.split("=", 1) for chunk in (rule or "").removeprefix("RRULE:").split(";") if "=" in chunk)


def rrule_weekdays(rule: str) -> list[int]:
    """Weekday numbers (0 = Monday) in BYDAY, sorted; unknown codes are ignored."""
    return sorted({DAY_INDEX[day] for day in rrule_parts(rule).get("BYDAY", "").split(",") if day in DAY_INDEX})


def rrule_until(rule: str) -> datetime | None:
    """UNTIL as an aware UTC datetime, or None. A malformed UNTIL raises ValueError."""
    until = rrule_parts(rule).get("UNTIL")
    return datetime.strptime(until, UNTIL_FORMAT).replace(tzinfo=timezone.utc) if until else None
