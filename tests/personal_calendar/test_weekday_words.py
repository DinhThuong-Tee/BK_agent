"""Weekly events follow the weekdays the student wrote, not the intent model's count.

Trying the app, "Thứ 3 hằng tuần 7h tối họp nhóm" became a Wednesday series: the model returned weekdays=[2]
where Tuesday is 1 (0 = Monday). The local parser only ran for messages it recognised as calendar commands.
"""
from datetime import date, datetime, time
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.core.tasks import intents as task_intents
from app.core.routing_text import fold
from app.core.tasks.intent_schema import EventDraft, Intent
from app.core.tasks.calendar_rules import explicit_weekdays, fix_weekdays

NOW = datetime.fromisoformat("2026-11-26T10:00:00+07:00")  # a Thursday


@pytest.mark.parametrize("text, days", [
    ("Thứ 3 hằng tuần 7h tối họp nhóm", [1]),
    ("thứ Tư hàng tuần đi bơi", [2]),
    ("Chủ nhật hằng tuần dọn phòng", [6]),
    ("T3, T5 hàng tuần học nhóm", [1, 3]),
    ("mỗi thứ 2 và thứ 6 chạy bộ", [0, 4]),
    ("thu 7 hang tuan da bong", [5]),
])
def test_weekday_words(text, days):
    assert explicit_weekdays(fold(text)) == days


@pytest.mark.parametrize("text", ["thứ 3 tuần sau họp nhóm", "xếp theo thứ tự hằng tuần", "đến hết 31/12"])
def test_no_weekly_weekdays(text):
    assert explicit_weekdays(fold(text)) is None


def weekly(days, day=None, continuation=None):
    return Intent(action="calendar_add", continuation=continuation,
                  events=[EventDraft(title="Họp nhóm", start=time(19), weekdays=days, day=day)])


def test_the_model_count_is_corrected_and_a_wrong_first_day_dropped():
    intent = fix_weekdays(weekly([2], day=date(2026, 12, 2)), fold("Thứ 3 hằng tuần 7h tối họp nhóm"), {})
    assert intent.events[0].weekdays == [1] and intent.events[0].day is None


def test_a_follow_up_without_weekdays_keeps_the_draft_weekdays():
    state = {"pending": {"intent": {"action": "calendar_add", "events": [{"title": "Họp nhóm", "weekdays": [1]}]}}}
    intent = fix_weekdays(weekly([2], continuation=True), fold("đến hết 31/12"), state)
    assert intent.events[0].weekdays == [1]


def test_a_follow_up_that_names_a_new_weekday_is_left_to_the_model():
    state = {"pending": {"intent": {"action": "calendar_add", "events": [{"title": "Họp nhóm", "weekdays": [1]}]}}}
    intent = fix_weekdays(weekly([1, 3], continuation=True), fold("thêm thứ 5 nữa"), state)
    assert intent.events[0].weekdays == [1, 3]


def test_extract_applies_the_correction_to_the_model_result(monkeypatch):
    monkeypatch.setattr(task_intents, "settings", SimpleNamespace(intent_api_key="test-key", intent_local_fast_path=False))
    with patch.object(task_intents, "semantic_extract", return_value=weekly([2])):
        intent = task_intents.extract("Thứ 3 hằng tuần 7h tối họp nhóm", {}, NOW)
    assert intent.events[0].weekdays == [1]
