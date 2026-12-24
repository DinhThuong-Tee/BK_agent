"""The weekly-grid card of the class options (timetable_card.py): the lecture a BT goes with is on it, and the answer
that carries it writes no table (owner, 2026-12-24). No browser, no model: rows are given by hand."""
from app.core.agent import answer as agent_answer
from app.core.agent import read_cache
from app.schemas import TimetableOptionsAction
from mcp_servers.services.academic_registration import timetable_card


def meeting(day, start, end, session="S", weeks=(25, 26, 27, 30), **extra):
    return {"weekday": day, "clock": [start, end], "session": session, "weeks": list(weeks), "room": "D9-101", **extra}


LECTURE = {"class_code": "178872", "course_code": "MI2020", "kind": "LT", "companion": "NULL",
           "meetings": [meeting("T3", "08:25", "10:05", periods=[3, 4])]}
EXERCISE = {"class_code": "178873", "course_code": "MI2020", "kind": "BT", "companion": "178872", "title": "Xác suất thống kê",
            "registered": 7, "capacity": 75, "meetings": [meeting("T3", "10:15", "11:45", periods=[5, 6])]}
MAIN = {"class_code": "178828", "course_code": "IT3040", "kind": "LT+BT", "companion": "178828",
        "meetings": [meeting("T2", "12:30", "14:00", "C", periods=[1, 2])]}
LAB = {"class_code": "774621", "course_code": "IT3040", "kind": "TN", "companion": "178828",
       "meetings": [meeting("T2", "09:15", "11:45")]}
TABLE = [LECTURE, EXERCISE, MAIN, LAB]


def test_the_lecture_of_a_bt_class_is_drawn_and_written():
    card = timetable_card.card([[EXERCISE, MAIN, LAB]], TABLE, "20262")
    TimetableOptionsAction.model_validate(card)
    by_code = {row["class_code"]: row for row in card["classes"]}
    assert [(m["class_code"], m["day"], m["start"]) for m in by_code["178873"]["meetings"]] == [
        ("178873", "T3", "10:15"), ("178872", "T3", "08:25")]
    assert "kèm LT 178872: T3 sáng tiết 3-4" in by_code["178873"]["schedule"]
    assert len(by_code["774621"]["meetings"]) == 1  # its main class is in the option already: not drawn twice
    assert card["options"][0]["summary"] == "2 ngày: T2, T3 · 1 buổi chiều"


def test_a_meeting_with_periods_only_gets_the_clock_of_its_session():
    pasted = {"class_code": "1", "course_code": "AC1000", "meetings": [{"weekday": "T5", "periods": [1, 3], "session": "C"}]}
    drawn = timetable_card.card([[pasted]], [pasted])["classes"][0]["meetings"]
    assert (drawn[0]["start"], drawn[0]["end"]) == ("12:30", "14:55")
    unknown = {"class_code": "2", "course_code": "AC1000", "meetings": [{"weekday": "T5", "periods": [1, 3], "session": None}]}
    assert timetable_card.card([[unknown]], [unknown])["classes"][0]["meetings"] == []  # never a guessed time
    assert timetable_card.card([], TABLE, courses=["AC1000"])["options"] == []  # the card says nothing fits


def test_the_brief_names_every_code():
    card = timetable_card.card([[EXERCISE], [MAIN, LAB]], TABLE)
    text = timetable_card.brief([[EXERCISE], [MAIN, LAB]], card)
    assert "Phương án 1: 1 ngày: T3 · chỉ học sáng. Mã lớp: 178873 (MI2020 BT)" in text
    assert "Phương án 2:" in text and "774621 (IT3040 TN)" in text and "|" not in text


def test_the_last_card_of_the_run_is_shown_and_not_kept_in_the_cache():
    first, last = {"type": "timetable_options", "n": 1}, {"type": "timetable_options", "n": 2}
    trace = [{"tool": "a", "result": {"text": "x", "card": first, "card_text": "x"}},
             {"tool": "a", "result": {"text": "y", "card": last, "card_text": "y"}}, {"tool": "b", "error": "no"}]
    assert agent_answer.shown_card(trace) is last
    assert agent_answer.shown_card([{"tool": "b", "result": {"text": "z"}}]) is None
    assert read_cache._kept_result(trace[0]["result"]) == {"text": "x"}
