"""A new weekly reminder asks until when instead of repeating forever (skill_specs CAL-03).

"Thứ 3 hằng tuần 7h họp nhóm" used to become ``RRULE:FREQ=WEEKLY;BYDAY=TU`` without ``UNTIL``: a reminder
that never stops. The personal calendar now asks for the end date when it creates a series; the study profile,
which only records a timetable, and an update of an existing series keep the old behaviour.
"""
from datetime import datetime
from uuid import uuid4

from app.core.tasks.helpers import prepare_events
from app.core.tasks.intent_schema import Intent

NOW = datetime.fromisoformat("2026-11-26T10:00:00+07:00")


def weekly(**extra):
    return Intent.model_validate({"action": "calendar_add", "events": [
        {"title": "Họp nhóm", "weekdays": [1], "start": "07:00", **extra}]})


def test_a_new_weekly_reminder_without_an_end_asks_until_when():
    events, missing = prepare_events(weekly(), str(uuid4()), NOW, reject_past=True, require_repeat_until=True)
    assert events == []
    assert len(missing) == 1 and "đến ngày nào" in missing[0]


def test_a_weekly_reminder_with_an_end_gets_until_in_its_rule():
    events, missing = prepare_events(weekly(repeat_until="2026-12-31"), str(uuid4()), NOW, reject_past=True,
                                     require_repeat_until=True)
    assert missing == []
    assert ";UNTIL=" in events[0]["recurrence"][0]


def test_a_one_off_reminder_needs_no_end_date():
    intent = Intent.model_validate({"action": "calendar_add", "events": [
        {"title": "Nộp bài", "day": "2026-11-27", "start": "09:00"}]})
    events, missing = prepare_events(intent, str(uuid4()), NOW, reject_past=True, require_repeat_until=True)
    assert missing == [] and "recurrence" not in events[0]


def test_without_the_flag_a_timetable_series_is_kept_as_before():
    events, missing = prepare_events(weekly(), str(uuid4()), NOW)
    assert missing == [] and "UNTIL" not in events[0]["recurrence"][0]
