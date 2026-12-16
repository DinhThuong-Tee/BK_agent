"""Hai lớp liền nhau ở hai tòa xa nhau (việc 3 của thứ tự 1 → 2 → 3): đi bộ lâu hơn giờ nghỉ thì báo.

TC → D4 khoảng 825 m, 12 phút đi bộ; tiết 3 hết 09:10, tiết 4 bắt đầu 09:20 (nghỉ 10 phút). D9 → D3-5 khoảng
240 m, 4 phút: kịp."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.core.tasks import task_agent
from app.skill_runtime.academic_registration import task_registration
from mcp_servers.services.wayfinding import directions, next_class, transfers
from app.skill_runtime.wayfinding import task_transfers

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 10, 1, 9, 0, tzinfo=TZ)
UNTIL = ["RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL=20261027T165959Z"]   # 06/10 → 27/10: 4 Tuesdays


def lesson(id_, title, room, start, end, day="2026-10-06", recurrence=UNTIL, **extra):
    return {"id": id_, "title": title, "room": room, "day": day, "start": start, "end": end,
            "recurrence": recurrence, "event_kind": "class", **extra}


TC = lesson("a", "Học IT1110", "TC-208", "06:45:00", "09:10:00")
D4 = lesson("b", "Học MI1114", "D4-104", "09:20:00", "11:45:00")
D9 = lesson("c", "Học PH1110", "D9-105", "06:45:00", "09:10:00", day="2026-10-08",
            recurrence=["RRULE:FREQ=WEEKLY;BYDAY=TH;UNTIL=20261029T165959Z"])
D35 = lesson("d", "Học SSH1111", "D3-5-301", "09:20:00", "11:45:00", day="2026-10-08",
             recurrence=["RRULE:FREQ=WEEKLY;BYDAY=TH;UNTIL=20261029T165959Z"])


@pytest.fixture
def saved(monkeypatch):
    rows = []
    monkeypatch.setattr(next_class, "_events", lambda: list(rows))
    monkeypatch.setattr(transfers, "now_local", lambda: NOW)
    return rows


def test_two_classes_too_far_for_the_break_are_one_line_per_series():
    found, checked = transfers.find([TC, D4, D9, D35], NOW)
    assert checked == 2                                     # TC → D4 on Tuesdays, D9 → D3-5 on Thursdays
    [item] = found
    assert (item.before_room, item.after_room, item.gap, item.walk, item.count) == ("TC-208", "D4-104", 10, 12, 4)
    assert item.first.isoformat() == "2026-10-06"
    assert item.line() == ("• Thứ Ba, từ 06/10 (4 buổi): «Học IT1110» ở TC-208 hết 09:10, «Học MI1114» ở D4-104 bắt đầu "
                           f"09:20: nghỉ 10 phút, đi bộ khoảng {directions._metres(item.metres)} và 1 tầng cầu thang (khoảng 12 phút).")


def test_the_stairs_count_half_a_minute_a_floor():
    """D9 → TC khoảng 610 m, 9 phút: kịp 10 phút nghỉ từ phòng tầng trệt, không kịp khi lên tầng 5."""
    ground = lesson("k", "Học ET2000", "TC-101", "09:20:00", "11:45:00")
    fifth = {**ground, "id": "l", "room": "TC-501"}
    first = lesson("m", "Học ET1000", "D9-105", "06:45:00", "09:10:00")
    assert transfers.find([first, ground], NOW)[0] == []
    [item] = transfers.find([first, fifth], NOW)[0]
    assert (item.floors, item.walk) == (4, 11)
    assert "và 4 tầng cầu thang (khoảng 11 phút)" in item.line()


def test_same_building_overlap_long_break_and_non_class_are_left_out():
    same = lesson("e", "Học IT2000", "TC-301", "09:20:00", "11:45:00")
    late = lesson("f", "Học IT3000", "D4-104", "12:30:00", "14:55:00", day="2026-10-07",
                  recurrence=["RRULE:FREQ=WEEKLY;BYDAY=WE;UNTIL=20261028T165959Z"])
    morning = lesson("g", "Học IT3001", "TC-208", "09:20:00", "11:00:00", day="2026-10-07",
                     recurrence=["RRULE:FREQ=WEEKLY;BYDAY=WE;UNTIL=20261028T165959Z"])
    overlap = lesson("h", "Học IT4000", "D4-104", "08:00:00", "09:30:00")
    coffee = {**D4, "id": "i", "event_kind": None, "title": "Cà phê"}
    assert transfers.find([TC, same], NOW)[0] == []          # TC-208 → TC-301
    assert transfers.find([morning, late], NOW)[0] == []     # 90 phút nghỉ
    assert transfers.find([TC, overlap], NOW)[0] == []       # chồng giờ: việc của kiểm tra trùng lịch
    assert transfers.find([TC, coffee], NOW)[0] == []        # lịch cá nhân, không phải buổi học


def test_a_class_series_already_past_is_not_reported():
    assert transfers.find([TC, D4], datetime(2026, 11, 1, tzinfo=TZ)) == ([], 0)


def test_registered_classes_keep_their_room():
    entry = {"class_code": "700001", "course_code": "IT1110", "kind": "LT", "term": "20261",
             "meetings": [{"weekday": "T3", "session": "S", "periods": [1, 3], "weeks": [5, 6], "room": "TC-208"}]}
    [event] = task_registration.registered_class_events([entry])
    assert event.room == "TC-208"


def test_chiduong_giua_cac_lop_lists_the_tight_transfers(saved):
    saved += [TC, D4, D9, D35]
    text, status = directions.answer("giữa các lớp có kịp không")
    assert status == "done"
    assert text.startswith("⚠️ Hai lớp liền nhau có thể không kịp đi bộ trong giờ nghỉ:")
    assert "«Học IT1110» ở TC-208 hết 09:10" in text and "D9-105" not in text
    saved[:] = [D9, D35]
    text, _ = directions.answer("kịp giờ chuyển lớp không")
    assert text.startswith("Các buổi học liền nhau ở hai tòa khác nhau trong lịch đã lưu (1 cặp) đều đủ giờ nghỉ")
    saved[:] = []
    assert directions.answer("giữa các lớp")[1] == "needs_information"


def test_the_next_class_phrase_still_goes_to_the_next_class(saved, monkeypatch):
    monkeypatch.setattr(next_class, "now_local", lambda: NOW)
    saved += [TC, D4]
    text, status, *_ = directions.answer("lớp tiếp theo")
    assert text.startswith("Lớp tiếp theo: **Học IT1110**")


def test_the_warning_is_told_once_when_the_saved_timetable_changes(saved):
    mixin, state = task_transfers.TransferNoticesMixin(), {}
    saved += [TC]
    assert mixin.turn_notices(state) == []                   # first turn of the chat: only the mark
    assert mixin.turn_notices(state) == []                   # nothing changed
    saved.append(D4)                                         # the student saved a class right after it
    [note] = mixin.turn_notices(state)
    assert "«Học MI1114» ở D4-104 bắt đầu 09:20" in note
    saved.append(lesson("j", "Học IT9999", "C7-201", "13:00:00", "14:00:00"))
    assert mixin.turn_notices(state) == []                   # changed again, but the TC → D4 pair was told


def test_the_task_agent_carries_the_hook():
    assert task_transfers.TransferNoticesMixin in task_agent.TaskAgent.__mro__
