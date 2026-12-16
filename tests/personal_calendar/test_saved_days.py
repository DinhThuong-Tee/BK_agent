"""«hôm nay | mai | tuần này | tuần sau | tuần N | dd/mm»: lịch học đã lưu theo ngày và theo tuần năm học (lệnh /homnay
và /tkb đã bỏ ngày 2026-12-11; test gọi thẳng ``saved_days`` / ``lookup``).

Năm học 2026-2027: tuần 1 bắt đầu 31/8/2026, 24/11 là Ngày Văn hóa Việt Nam (config/school_calendar.yaml)."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.core.chat import commands
from mcp_servers.services.timetable_lookup import lookup, saved_days
from mcp_servers.services.wayfinding import next_class

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
TODAY = date(2026, 11, 17)            # Thứ Ba, tuần 12
TUESDAYS = ["RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL=20261229T165959Z"]


def lesson(id_, title, room, start, end, **extra):
    return {"id": id_, "title": title, "room": room, "day": "2026-09-08", "start": start, "end": end,
            "recurrence": TUESDAYS, "event_kind": "class",
            "excluded_starts": ["2026-11-03T" + start + "+07:00", "2026-11-24T" + start + "+07:00"], **extra}


TC = lesson("a", "Học IT1110 LT lớp 700001", "TC-208", "06:45:00", "09:10:00")
D4 = lesson("b", "Học MI1114 LT lớp 700002", "D4-104", "09:20:00", "11:45:00")
CLUB = {"id": "c", "title": "Họp CLB", "day": "2026-11-17", "start": "19:00:00", "end": "20:00:00", "room": "D9-105"}


@pytest.fixture
def saved(monkeypatch):
    rows = [TC, D4, CLUB]
    monkeypatch.setattr(next_class, "_events", lambda: list(rows))
    monkeypatch.setattr(saved_days, "now_local", lambda: datetime.combine(TODAY, datetime.min.time(), TZ))
    return rows


def test_the_words_give_a_day_or_a_week():
    assert saved_days.parse("hôm nay", TODAY) == ("Hôm nay", TODAY, 1)
    assert saved_days.parse("ngay mai", TODAY) == ("Ngày mai", date(2026, 11, 18), 1)
    assert saved_days.parse("tuần này", TODAY) == ("Tuần này", date(2026, 11, 16), 7)
    assert saved_days.parse("tuan toi", TODAY) == ("Tuần sau", date(2026, 11, 23), 7)
    assert saved_days.parse("tuần 10", TODAY) == ("Tuần 10", date(2026, 11, 2), 7)
    assert saved_days.parse("24/11", TODAY) == ("", date(2026, 11, 24), 1)
    assert saved_days.parse("tuần 60", TODAY) == "Năm học 2026-2027 chỉ có tuần 1 đến tuần 51."
    assert saved_days.parse("31/2", TODAY) == "Ngày «31/2» không hợp lệ."
    assert saved_days.parse("IT1110", TODAY) is None


def test_today_lists_the_classes_with_the_school_week_and_the_tight_walk(saved):
    text, status = saved_days.answer("hôm nay")
    assert status == "done"
    assert text.startswith("**Hôm nay, Thứ Ba 17/11/2026** (tuần 12 năm học 2026-2027)")
    assert "- 06:45–09:10 · Học IT1110 LT lớp 700001 · TC-208" in text
    assert "- 09:20–11:45 · Học MI1114 LT lớp 700002 · D4-104" in text
    assert "Họp CLB" not in text                                   # personal events are read with «lịch hôm nay»
    assert "- ⚠️ hết 09:10 ở TC-208, 09:20 vào D4-104: nghỉ 10 phút, đi bộ khoảng 12 phút." in text


def test_a_holiday_and_a_week_off_are_said(saved):
    text, _ = saved_days.answer("24/11")
    assert text.startswith("**Thứ Ba 24/11/2026** (tuần 13 năm học 2026-2027)")   # the date once (trial run)
    assert "Nghỉ lễ: Ngày Văn hóa Việt Nam." in text and "Không có buổi học nào" in text
    text, _ = saved_days.answer("tuần 10")
    assert text.startswith("**Tuần 10 (02/11–08/11/2026, tuần 10 năm học 2026-2027)**")
    assert "Không có buổi học nào trong lịch đã lưu" in text


def test_a_week_groups_the_classes_by_day(saved):
    text, _ = saved_days.answer("tuần 12")
    assert "**Thứ Ba 17/11**\n- 06:45–09:10 · Học IT1110" in text
    assert "- ⚠️ Thứ Ba 17/11: hết 09:10 ở TC-208, 09:20 vào D4-104" in text


def test_nothing_saved_says_how_to_save(saved):
    saved[:] = [CLUB]
    text, status = saved_days.answer("hôm nay")
    assert status == "needs_information" and "ghi nhận TKB" in text


def test_tkb_with_a_day_and_no_code_reads_the_saved_timetable(saved):
    text, status = lookup.answer("tuần này")
    assert status == "done" and "**Tuần này (16/11–22/11/2026" in text
    text, status = lookup.answer("")
    assert status == "needs_information" and saved_days.USAGE in text
    assert "/homnay" not in text and "/tkb" not in text, "no removed command in the hint"


def test_homnay_is_no_longer_a_command(saved):
    assert commands.parse("/homnay") is None and commands.parse("/tkb tuần này") is None
    text, status = saved_days.answer("hôm nay")
    assert text.startswith("**Hôm nay, Thứ Ba 17/11/2026**")


def test_a_plain_question_takes_the_keyword_route(saved):
    """«hôm nay học gì» reads the saved days and «xuất lịch học» offers the .ics, without the intent model."""
    from app.core.skills.api import Turn
    from app.skill_runtime.timetable_lookup import routing
    turn = Turn(question="hôm nay học gì")
    found = routing.match(turn)
    assert found is not None and found.label == "timetable"
    assert routing.respond(turn, found).answer.startswith("**Hôm nay, Thứ Ba 17/11/2026**")
    export = routing.match(Turn(question="xuất lịch học ra file ics"))
    assert export.data == {"export": True}
    assert routing.match(Turn(question="hôm nay học gì", has_attachment=True)) is None
