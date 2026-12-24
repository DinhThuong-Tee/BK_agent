"""Đối chiếu lịch học: các lớp đã lưu so với file TKB của kỳ (data/tkb); chỉ đọc, báo lớp nào lệch."""
import csv
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from mcp_servers.services.academic_registration import timetable
from mcp_servers.services.timetable_lookup import compare, lookup
from mcp_servers.services.wayfinding import next_class

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
HEADER = ["Kỳ", "Mã_lớp", "Mã_lớp_kèm", "Mã_HP", "Tên_HP", "Ghi_chú", "Thứ", "Thời_gian", "BĐ", "KT", "Kíp", "Tuần",
          "Phòng", "Cần_TN", "SLĐK", "SL_Max", "Trạng_thái", "Loại_lớp"]
TUESDAYS = ["RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL=20261229T165959Z"]


def row(code, course, day="3", clock="0645-0910", room="TC-208", weeks="2-9,11-18", status="Điều chỉnh ĐK"):
    return ["20261", code, code, course, "Học phần", "", day, clock, "1", "3", "Sáng", weeks, room, "NULL", "10", "50",
            status, "LT"]


def saved(code, room="TC-208", start="06:45:00", end="09:10:00", notes="Tuần học: 2-9,11-18"):
    return {"id": code, "title": f"Học IT1110 LT lớp {code}", "room": room, "day": "2026-09-08", "start": start,
            "end": end, "recurrence": TUESDAYS, "event_kind": "class", "category": "study", "class_code": code,
            "notes": notes}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    folder = tmp_path / "tkb"
    folder.mkdir()
    monkeypatch.setattr(timetable, "FOLDER", folder)
    monkeypatch.setattr(compare, "now_local", lambda: datetime(2026, 11, 17, 8, 0, tzinfo=TZ))
    events = []
    monkeypatch.setattr(next_class, "_events", lambda: list(events))

    def write(*rows):
        with (folder / "TKB_20261.csv").open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle).writerows([HEADER, *rows])
        timetable._cache.clear()
    return write, events


def test_a_saved_timetable_that_matches_the_file_says_so(setup):
    write, events = setup
    write(row("700001", "IT1110"))
    events.append(saved("700001"))
    text, status = lookup.answer("đối chiếu")
    assert status == "done" and "**Đối chiếu 1 lớp đã lưu với file TKB kỳ 20261** (file TKB_20261.csv)" in text
    assert "Lịch đã lưu khớp với file" in text


def test_room_time_weeks_cancelled_and_missing_classes_are_told(setup):
    write, events = setup
    write(row("700001", "IT1110", room="D9-105"), row("700002", "IT1110", clock="0920-1145"),
          row("700003", "IT1110", weeks="2-9"), row("700004", "IT1110", status="Hủy lớp"))
    events += [saved("700001"), saved("700002"), saved("700003"), saved("700004"), saved("700009"),
               {**saved("600001"), "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL=20260101T165959Z"]},  # past term
               {"id": "x", "title": "Họp CLB", "day": "2026-11-17", "start": "19:00:00", "end": "20:00:00"}]
    text, _ = compare.answer("đối chiếu", None)
    assert "5 lớp lệch với file:" in text and "Đối chiếu 5 lớp" in text
    assert "lớp 700001**: Thứ Ba đổi phòng TC-208 → D9-105." in text
    assert "lớp 700002**: Thứ Ba đổi giờ 06:45–09:10 → 09:20–11:45." in text
    assert "lớp 700003**: Thứ Ba đổi tuần học 2-9,11-18 → 2-9." in text
    assert "lớp 700004**: file ghi trạng thái «Hủy lớp»." in text
    assert "lớp 700009**: không còn trong file" in text
    assert "600001" not in text and "Họp CLB" not in text
    assert "Cho phép một lần" in text


def test_no_file_or_nothing_saved_asks_for_it(setup):
    write, events = setup
    text, status = compare.answer("đối chiếu", None)
    assert status == "needs_information" and "gửi vào khung chat" in text and "data/tkb" not in text
    write(row("700001", "IT1110"))
    text, status = compare.answer("đối chiếu", None)
    assert status == "needs_information" and "chưa thấy lớp nào đã lưu" in text


def test_only_the_compare_words_ask_for_it():
    assert compare.asks("đối chiếu") and compare.asks("so sánh với file mới") and compare.asks("cập nhật")
    assert not compare.asks("tuần 12") and not compare.asks("IT1110")


def test_a_new_file_is_compared_once_at_the_next_turn(setup):
    from app.skill_runtime.timetable_lookup import task_compare
    write, events = setup
    events.append(saved("700001"))
    hook = task_compare.TimetableChangeNoticesMixin()
    assert hook.turn_notices({}) == []                       # no file yet
    write(row("700001", "IT1110", room="D9-105"))
    told = hook.turn_notices({})
    assert len(told) == 1 and told[0].startswith("📅 File TKB TKB_20261.csv vừa đổi: 1 lớp đã lưu lệch với file.")
    assert "đổi phòng TC-208 → D9-105" in told[0] and "nhắn «đối chiếu lịch học»" in told[0]
    assert "/tkb" not in told[0], "no removed command in the notice"
    assert hook.turn_notices({}) == []                       # the same file, another chat: told once
    write(row("700001", "IT1110"))                            # the school fixed it: the file matches, nothing to say
    assert hook.turn_notices({}) == []


def test_a_plain_question_runs_the_comparison(setup):
    from app.core.skills.api import Turn
    from app.skill_runtime.timetable_lookup import routing
    write, events = setup
    write(row("700001", "IT1110", room="D9-105"))
    events.append(saved("700001"))
    turn = Turn(question="lịch học của mình có bị đổi phòng không")
    found = routing.match(turn)
    assert found.label == "timetable" and found.data == {"compare": True}
    assert "đổi phòng TC-208 → D9-105" in routing.respond(turn, found).answer
    assert routing.match(Turn(question="đổi phòng lịch học IT1110 thành D9-105")) is None
