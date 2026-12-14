"""'Nhắc/báo tôi <giờ> <việc>' read by the local parser, which runs when the intent model is off or failing."""
from datetime import date, datetime, time

import pytest

from app.core.tasks import intents as task_intents
from app.core.tasks import calendar_rules
from app.core.tasks import intent_schema
from app.core.clock import LOCAL_TZ

NOW = datetime(2026, 11, 20, 1, 30, tzinfo=LOCAL_TZ)
QUIET = {"pending": None, "history": [], "listed": []}


@pytest.mark.parametrize("text, title, day, start, minutes", [
    ("nhắc tôi 14h30 ngày mai nộp bài", "nộp bài", date(2026, 11, 21), time(14, 30), 0),
    ("nhắc mình 11h tối nay đi ngủ", "đi ngủ", date(2026, 11, 20), time(23, 0), 0),
    ("hãy nhắc tôi 7h sáng mai dậy học", "dậy học", date(2026, 11, 21), time(7, 0), 0),
    ("nhac toi 14h ngay mai hop nhom", "hop nhom", date(2026, 11, 21), time(14, 0), 0),
    ("nhắc tôi 9h sáng mai họp, nhắc trước 10 phút", "họp", date(2026, 11, 21), time(9, 0), 10),
    # A clear time with no day: its next occurrence (01:30 now, so 14h is today).
    ("báo tôi 14h gọi điện cho mẹ", "gọi điện cho mẹ", date(2026, 11, 20), time(14, 0), 0),
])
def test_a_reminder_becomes_an_event_at_that_time(text, title, day, start, minutes):
    intent = task_intents.local_extract(text, QUIET, NOW)
    assert intent.action == "calendar_add"
    event = intent.events[0]
    assert (event.title, event.day, event.start, event.reminder_minutes) == (title, day, start, minutes)


def test_an_hour_without_a_part_of_day_is_asked_then_takes_its_next_occurrence():
    asked = task_intents.local_extract("báo tôi 2h đi ngủ", QUIET, NOW)
    assert asked.action == "clarify" and "sáng" in asked.clarification
    assert asked._next_occurrence
    draft = intent_schema.Intent(action="calendar_add", calendar_provider=asked.calendar_provider, events=asked.events)
    pending = {"intent": draft.model_dump(mode="json"), "ambiguous_time": list(asked._ambiguous_time),
               "next_occurrence": True}  # what the TaskAgent stores for a reminder
    answered = calendar_rules.calendar_followup("sáng", {"pending": pending}, NOW)
    assert (answered.events[0].day, answered.events[0].start) == (date(2026, 11, 20), time(2, 0))


@pytest.mark.parametrize("text", ["nhắc tôi quy chế học phí là gì", "báo tôi lịch thi", "Nhắc lại điều kiện tốt nghiệp"])
def test_no_clock_time_is_not_a_reminder(text):
    assert calendar_rules.reminder_as_command(text) is None


def test_a_wrong_descriptive_value_takes_the_default_but_deciding_fields_stay_strict():
    # The model wrote event_kind "personal": before, the whole reply failed and the turn said the AI was down.
    reply = ('{"action":"calendar_add","events":[{"title":"Đi ngủ","start":"02:00","event_kind":"personal",'
             '"status":"maybe","category":"x","reminder_methods":["sms"]}]}')
    event = intent_schema.Intent.model_validate_json(reply).events[0]
    assert (event.event_kind, event.status, event.category, event.reminder_methods) == \
        ("appointment", "tentative", "personal", ["popup"])
    with pytest.raises(ValueError):  # register vs cancel is never guessed
        intent_schema.Intent.model_validate_json('{"action":"class_register","registration_operation":"huy"}')


def test_a_long_rewritten_question_is_accepted():
    question = "Sinh viên năm 2 bị cảnh báo học tập mức 1 " + "có được đăng ký 24 tín chỉ không và xử lý thế nào " * 6
    assert len(question) > 200
    intent = intent_schema.Intent.model_validate_json('{"action":"advisory","query":"' + question + '"}')
    assert intent.query == question
