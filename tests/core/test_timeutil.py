"""app.core.timeutil replaces four copies of the weekly RRULE code (Phase 3 of docs/lich_su/improvement_plan.md)."""
from datetime import date, datetime, timezone

import pytest

from app.core.timeutil import DAY_INDEX, RRULE_DAYS, rrule_parts, rrule_until, rrule_weekdays, weekly_rrule


def test_weekly_rule_keeps_the_stored_format():
    # Same string the calendar has always stored: sorted unique days, UNTIL = 23:59:59 local in UTC.
    assert weekly_rrule([2, 0, 0]) == "RRULE:FREQ=WEEKLY;BYDAY=MO,WE"
    assert weekly_rrule([0, 2], date(2026, 12, 31)) == "RRULE:FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20261231T165959Z"


def test_rule_reads_back():
    rule = weekly_rrule([6, 4], date(2027, 1, 15))
    assert rrule_parts(rule)["FREQ"] == "WEEKLY"
    assert rrule_weekdays(rule) == [4, 6]
    assert rrule_until(rule) == datetime(2027, 1, 15, 16, 59, 59, tzinfo=timezone.utc)


@pytest.mark.parametrize("rule", ["", "RRULE:FREQ=WEEKLY", "RRULE:FREQ=WEEKLY;BYDAY=XX,MO"])
def test_missing_parts(rule):
    assert rrule_until(rule) is None
    assert rrule_weekdays(rule) == ([0] if "MO" in rule else [])


def test_bad_until_raises_value_error():
    with pytest.raises(ValueError):
        rrule_until("RRULE:FREQ=WEEKLY;BYDAY=MO;UNTIL=2026-12-31")


def test_day_codes_follow_python_weekday():
    assert [DAY_INDEX[code] for code in RRULE_DAYS] == list(range(7))
    assert date(2026, 11, 16).weekday() == DAY_INDEX["MO"]
