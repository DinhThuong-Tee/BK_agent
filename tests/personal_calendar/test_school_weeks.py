"""Hướng 1: the timetable goes into the calendar in HUST school weeks (config/school_calendar.yaml, 2026-2027).

Week 1 starts 31/8/2026; a class taught "2-9,11-18" skips week 10 (the HK1 midterm week) and the public holidays of
the year's plan, on Telegram and on Google alike; any run of periods 1-14 has its CTT time."""
from datetime import date, datetime
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app import chat_store
from app.core import school_calendar
from app.core.tasks import intents as task_intents
from app.core.tasks import task_agent
from app.core.tasks.helpers import prepare_events
from app.core.tasks.intent_schema import Intent
from app.core.timeutil import PERIODS, period_span
from app.schemas import ChatRequest
from app.skill_runtime.academic_registration import task_registration
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.personal_calendar import calendar_preview, task_calendar
from app.skill_runtime.personal_calendar import telegram_calendar as tg
from mcp_servers.services.study_profile import schedule_times

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 10, 1, 9, 0, tzinfo=TZ)          # week 5 of 2026-2027
YEAR = school_calendar.year_of_term("20261")
TUESDAY_CLASS = {"class_code": "700001", "course_code": "IT1110", "kind": "LT+BT", "status": "registered",
                 "term": "20261",
                 "meetings": [{"weekday": "T3", "session": "S", "periods": [1, 3], "weeks": list(range(2, 10)) + list(range(11, 19))}]}
EVENING_CLASS = {"class_code": "700002", "course_code": "MI1114", "kind": "LT", "status": "registered", "term": "20261",
                 "meetings": [{"weekday": "T5", "session": "T", "periods": [1, 2], "weeks": list(range(2, 19))}]}


# The school year ----------------------------------------------------------------------------------------------------

def test_weeks_are_counted_from_the_monday_of_week_one():
    assert YEAR.name == "2026-2027" and YEAR.monday(1) == date(2026, 8, 31) and YEAR.monday(10) == date(2026, 11, 2)
    assert YEAR.week_of(date(2026, 11, 24)) == 13 and school_calendar.week_label(date(2027, 2, 1)) == "tuần 23"
    assert school_calendar.year_of_term("2026.2") is YEAR and school_calendar.year_of_term("20271") is None
    assert school_calendar.year_of(date(2027, 8, 23)) is None   # week 1 of 2027-2028: no plan yet
    assert school_calendar.parse_weeks("2-9,11-18") == list(range(2, 10)) + list(range(11, 19))


def test_a_series_leaves_out_the_weeks_off_and_the_holidays():
    series = school_calendar.class_series(YEAR, school_calendar.parse_weeks("2-9,11-18"), [1])
    assert (series.first, series.last, len(series.dates)) == (date(2026, 9, 8), date(2026, 12, 29), 15)
    assert series.skipped == (date(2026, 11, 3),)                              # week 10
    assert series.holidays == ((date(2026, 11, 24), "Ngày Văn hóa Việt Nam"),)
    spring = school_calendar.class_series(YEAR, school_calendar.parse_weeks("22,25-31,33-39"), [0])
    assert spring.skipped == (date(2027, 2, 1), date(2027, 2, 8), date(2027, 4, 5))   # Tết, midterm week
    assert spring.holidays == ((date(2027, 4, 26), "Giỗ tổ Hùng Vương"),)


# Periods ------------------------------------------------------------------------------------------------------------

def test_every_period_has_its_ctt_time():
    assert PERIODS == {"1-3": ("06:45", "09:10"), "4-6": ("09:20", "11:45"),
                       "7-9": ("12:30", "14:55"), "10-12": ("15:05", "17:30")}
    assert period_span("2-4") == ("07:30", "10:05") and period_span("13-14") == ("17:45", "19:15")
    assert period_span("14-15") is None and period_span("4-2") is None


def test_an_evening_class_gets_tiet_13_14():
    [event] = task_registration.registered_class_events([EVENING_CLASS])
    assert event.periods == "13-14"


# Registered classes into the calendar --------------------------------------------------------------------------------

def class_events(now=NOW):
    intent = Intent(action="calendar_add", events=task_registration.registered_class_events([TUESDAY_CLASS]))
    return prepare_events(intent, str(uuid4()), now, reject_past=True, require_repeat_until=True)


def test_a_registered_class_starts_at_its_next_meeting_and_ends_at_its_last():
    [event], missing = class_events()
    assert not missing, missing           # the end date is no longer asked: the timetable gives it
    assert event["day"] == "2026-10-06" and event["start"] == "06:45:00" and event["end"] == "09:10:00"
    assert event["recurrence"] == ["RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL=20261229T165959Z"]
    assert event["excluded_starts"] == ["2026-11-03T06:45:00+07:00", "2026-11-24T06:45:00+07:00"]
    assert event["school_year"] == "2026-2027"
    meetings = [start.date() for start, _ in schedule_times.occurrences(
        event, datetime(2026, 10, 1, tzinfo=TZ), datetime(2027, 1, 31, tzinfo=TZ))]
    assert len(meetings) == 11 and date(2026, 11, 3) not in meetings and date(2026, 11, 24) not in meetings


def test_the_draft_names_the_weeks_and_the_days_left_out():
    [event], _ = class_events()
    line = calendar_preview.series_counts([event])
    assert "11 buổi, tuần học 2–9, 11–18 (năm học 2026-2027)" in line
    assert "từ 06/10/2026 (tuần 6) đến 29/12/2026 (tuần 18)" in line
    assert "Không nhắc: 03/11 (tuần 10 không học); 24/11 (Ngày Văn hóa Việt Nam)." in line


def test_google_gets_the_days_left_out_as_exdates():
    [event], _ = class_events()
    body = google_calendar.event_body({**event, "reminder_methods": ["popup"]})
    assert body["recurrence"][1] == "EXDATE;TZID=Asia/Ho_Chi_Minh:20261103T064500,20261124T064500"


def test_a_class_whose_year_has_no_plan_still_asks_for_the_end_date():
    entry = {**TUESDAY_CLASS, "term": "20271"}
    intent = Intent(action="calendar_add", events=task_registration.registered_class_events([entry]))
    [event] = intent.events
    assert event.day is None
    _, missing = prepare_events(intent, str(uuid4()), datetime(2027, 9, 1, tzinfo=TZ), reject_past=True,
                                require_repeat_until=True)
    assert missing and "ngày dừng lặp" in missing[0]


def test_a_class_already_over_is_refused():
    _, missing = class_events(datetime(2027, 1, 5, tzinfo=TZ))
    assert missing and "đã qua hết" in missing[0]


@pytest.fixture
def chat():
    session = uuid4()
    agent = task_agent.TaskAgent()
    chat_store.put_state(str(session), {"last_registration": [TUESDAY_CLASS, {**EVENING_CLASS}]})

    def ask(intent, text):
        pending = chat_store.get_state(str(session)).get("pending")
        draft_id = pending["id"] if intent.get("action") in {"confirm", "cancel"} and pending else None
        with patch.object(task_intents, "extract", return_value=Intent.model_validate(intent)), \
                patch.object(task_calendar, "now_local", return_value=NOW), \
                patch.object(task_agent, "now_local", return_value=NOW):
            return agent.handle(ChatRequest(question=text, session_id=session, request_id=uuid4(), draft_id=draft_id))
    yield ask


def test_the_whole_timetable_is_one_draft_and_one_card(chat):
    draft = chat({"action": "calendar_add", "events": [{"title": "Đi học"}]}, "Đưa các lớp vừa đăng ký vào lịch")
    assert draft.task_status == "awaiting_confirmation", draft.answer
    assert [action["type"] for action in draft.actions].count("confirm_draft") == 1
    assert "Chuỗi “Học IT1110 LT+BT lớp 700001”: 11 buổi, tuần học 2–9, 11–18" in draft.answer
    assert "Chuỗi “Học MI1114 LT lớp 700002”" in draft.answer
    with patch.object(tg, "is_connected", return_value=True):
        saved = chat({"action": "confirm"}, "Chốt")
    assert saved.task_status == "done", saved.answer
    stored = {event["title"]: event for event in tg.all_events()}
    assert stored["Học IT1110 LT+BT lớp 700001"]["excluded_starts"] == ["2026-11-03T06:45:00+07:00",
                                                                     "2026-11-24T06:45:00+07:00"]
    assert stored["Học MI1114 LT lớp 700002"]["start"] == "17:45:00"


# The timetable saved to the study profile, and /tkb -------------------------------------------------------------------

PASTED = ("1\t162559\tKSCS - Cơ điện tử-C\tEE6868 - Động cơ điện và điều khiển\tLT+BT (Offline)\t\t3\tT5 (C)\tTiết 4-6"
          "\t2-9,11-19\tD4-104\tĐK điều chỉnh\tChưa chọn\t0/80")


def test_a_pasted_timetable_for_the_profile_is_read_in_school_weeks():
    intent = Intent(action="index_document", semester="20261",
                    events=[{"title": "EE6868", "event_kind": "class", "weekdays": [3]},
                            {"title": "Họp CLB", "weekdays": [4], "start": "19:00"}])
    task_agent.TaskAgent()._run_hooks("before_intent", intent, {}, "Ghi nhận TKB này:\n" + PASTED, "")
    assert [(event.title, event.periods) for event in intent.events] == [
        ("Học EE6868 LT+BT lớp 162559", "10-12"), ("Họp CLB", None)]     # the model's class row is replaced
    events, missing = prepare_events(Intent(action="index_document", events=intent.events[:1]), str(uuid4()), NOW)
    assert not missing, missing
    [event] = events
    assert (event["day"], event["start"], event["end"]) == ("2026-09-10", "15:05:00", "17:30:00")
    assert event["recurrence"] == ["RRULE:FREQ=WEEKLY;BYDAY=TH;UNTIL=20270107T165959Z"]
    assert event["excluded_starts"] == ["2026-11-05T15:05:00+07:00"]


def test_a_message_without_a_class_table_keeps_the_model_events():
    intent = Intent(action="index_document", events=[{"title": "Toán", "weekdays": [0], "periods": "1-3"}])
    task_agent.TaskAgent()._run_hooks("before_intent", intent, {}, "Ghi nhận: thứ 2 tiết 1-3 học Toán", "")
    assert [event.title for event in intent.events] == ["Toán"]


def test_tkb_gives_the_dates_of_the_weeks_and_the_period_times(tmp_path, monkeypatch):
    import csv
    from mcp_servers.services.academic_registration import timetable
    from mcp_servers.services.timetable_lookup import lookup
    monkeypatch.setattr(timetable, "FOLDER", tmp_path)
    header = ["Kỳ", "Mã_lớp", "Mã_lớp_kèm", "Mã_HP", "Tên_HP", "Ghi_chú", "Thứ", "Thời_gian", "BĐ", "KT", "Kíp", "Tuần",
              "Phòng", "Cần_TN", "SLĐK", "SL_Max", "Trạng_thái", "Loại_lớp"]
    row = ["20261", "742001", "742001", "IT1110", "Tin học đại cương", "", "3", "", "4", "6", "Chiều", "2-9,11-18",
           "D9-101", "NULL", "10", "50", "Điều chỉnh ĐK", "LT+BT"]
    with (tmp_path / "TKB_20261.csv").open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows([header, row])
    timetable._cache.clear()
    with patch.object(lookup, "now_local", return_value=datetime(2026, 11, 24, 9, 0, tzinfo=TZ)):
        text, status = lookup.answer("742001")
    assert status == "done", text
    assert "Hôm nay 24/11/2026 là tuần 13 của năm học 2026-2027" in text
    assert "2-9,11-18 (08/09–29/12)" in text
    assert "tiết 4–6 (15:05–17:30)" in text


def test_one_test_says_what_a_class_is():
    from mcp_servers.services.personal_calendar.models import is_class_event
    assert is_class_event({"event_kind": "class"}) and is_class_event({"category": "study"})
    assert is_class_event({"class_code": "742001"})
    assert not is_class_event({"event_kind": "appointment", "category": "personal", "room": "D9-105"})
