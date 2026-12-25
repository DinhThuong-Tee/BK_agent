"""The classes an agent outside the app sends, as saved events (services/personal_calendar/given_events.py): which days a
class meets, by the reader the calendar services use (schedule_times.occurrences)."""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.core.clock import LOCAL_TZ
from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.services.personal_calendar import given_events
from mcp_servers.services.personal_calendar.models import is_class_event
from mcp_servers.services.study_profile import schedule_times

CLASS = {"title": "Giải tích 1", "day": "2026-09-08", "start": "06:45", "end": "09:10"}  # Tuesday of week 2


def days(**changes) -> list[str]:
    event = given_events.events([{**CLASS, **changes}])[0]
    begin = datetime(2026, 9, 1, tzinfo=LOCAL_TZ)
    return [start.date().isoformat() for start, _ in schedule_times.occurrences(event, begin, begin + timedelta(days=400))]


def test_one_meeting_when_nothing_repeats() -> None:
    assert days() == ["2026-09-08"]
    assert is_class_event(given_events.events([CLASS])[0])


def test_the_weeks_of_the_timetable_and_the_holidays() -> None:
    found = days(weeks="2-9,11-18")
    assert found[0] == "2026-09-08" and found[-1] == "2026-12-29"
    assert "2026-11-03" not in found  # week 10, off the list
    assert "2026-11-24" not in found  # a public holiday of config/school_calendar.yaml
    assert len(found) == 15


def test_a_last_day_alone_or_with_the_weeks() -> None:
    assert days(weekly_until="2026-09-29") == ["2026-09-08", "2026-09-15", "2026-09-22", "2026-09-29"]
    assert days(weekly_until="2026-09-29", weeks="2,4-5") == ["2026-09-08", "2026-09-22", "2026-09-29"]
    assert days(weekly_until="2026-09-29", skip_days=["2026-09-15"]) == ["2026-09-08", "2026-09-22", "2026-09-29"]
    assert days(day="2030-03-05", weekly_until="2030-03-12") == []  # outside the window, and no plan for that year


def test_the_same_class_keeps_its_id_and_twins_do_not_share_one() -> None:
    first, again = given_events.events([CLASS])[0]["id"], given_events.events([{**CLASS, "room": "D9-105"}])[0]["id"]
    assert first == again
    twins = [event["id"] for event in given_events.events([CLASS, CLASS, {**CLASS, "day": "2026-09-10"}])]
    assert len(set(twins)) == 3 and twins[0] == first


@pytest.mark.parametrize("changes, words", [
    ({"title": "   "}, "title"), ({"day": "2026-02-30"}, "day"), ({"start": "09:10"}, "end phải sau start"),
    ({"weekly_until": "2026-09-01"}, "một năm"), ({"weekly_until": "2028-01-01"}, "một năm"),
    ({"weekly_until": "2026-13-01"}, "weekly_until"), ({"weeks": "9-2"}, "weeks"), ({"weeks": "0"}, "weeks"),
    ({"weeks": "2-60"}, "weekly_until"), ({"day": "2030-03-05", "weeks": "2-9"}, "weekly_until"),
    ({"day": "2026-12-15", "weeks": "2-9"}, "sau tuần cuối"), ({"skip_days": ["hôm qua"]}, "skip_days"),
])
def test_what_does_not_fit_names_the_item(changes, words) -> None:
    with pytest.raises(ToolError) as raised:
        given_events.events([CLASS, {**CLASS, **changes}])
    assert raised.value.code is ErrorCode.INVALID_INPUT
    assert raised.value.message.startswith("events[1]") and words in raised.value.message
