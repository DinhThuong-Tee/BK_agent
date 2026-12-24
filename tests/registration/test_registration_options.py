"""Numbered options and spans to avoid when the app picks classes (skill_specs 7.2 step 6, avoid_slots, A2).
No browser, no QLĐT and no model: the timetable is built in memory and intents are given by hand."""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from app.core.tasks import intents as task_intents
from app.core.tasks.intent_schema import Intent
from mcp_servers.services.academic_registration import class_table, timetable

HEADER = ["Kỳ", "Mã_lớp", "Mã_lớp_kèm", "Mã_HP", "Tên_HP", "Ghi_chú", "Thứ", "Thời_gian", "BĐ", "KT", "Kíp", "Tuần",
          "Phòng", "Cần_TN", "SLĐK", "SL_Max", "Loại_lớp"]
MORNING, AFTERNOON = ("0645-0910", "1", "3", "Sáng"), ("1230-1455", "7", "9", "Chiều")


def row(code, course, day, when, registered="10"):
    clock, start, end, kip = when
    return ["20261", code, code, course, "Môn", "", day, clock, start, end, kip, "2-9", "D9-101", "NULL", registered, "50", "LT+BT"]


def table(*rows):
    return timetable.rows_from_table([HEADER, *rows])


@pytest.mark.parametrize("text, avoid, prefer", [
    ("Kỳ này mình học IT1110 với MI1114, xếp lớp nào đừng học sáng thứ 7", [("T7", "S")], None),
    ("dung hoc sang thu 7 nhe", [("T7", "S")], None),
    ("tránh buổi tối và chiều thứ 6", [(None, "T"), ("T6", "C")], None),
    ("không muốn có lớp chiều thứ 2, thứ 3", [("T2", "C"), ("T3", "C")], None),
    ("không học thứ 7", [("T7", None)], None),
    ("Đổi MI1114 sang lớp buổi chiều", [], "C"),
    ("Chọn giúp mình lớp IT1110, MI1114 không trùng lịch", [], None),
])
def test_time_wishes(text, avoid, prefer):
    wishes = class_table.time_wishes(text)
    assert (wishes["avoid"], wishes["prefer"]) == (avoid, prefer)
    assert wishes["prefer_courses"] == (["MI1114"] if prefer else [])


def test_avoided_span_is_respected():
    rows = table(row("100001", "AC1000", "7", MORNING), row("100002", "AC1000", "7", AFTERNOON, "40"))
    assert [r["class_code"] for r in class_table.plan_classes(["AC1000"], rows)["selection"]] == ["100001"]
    plan = class_table.plan_classes(["AC1000"], rows, avoid=[("T7", "S")])
    assert [r["class_code"] for r in plan["selection"]] == ["100002"]
    assert len(plan["options"]) == 1


def test_nothing_outside_the_avoided_span_is_said():
    rows = table(row("100001", "AC1000", "7", MORNING))
    plan = class_table.plan_classes(["AC1000"], rows, avoid=[("T7", "S")])
    assert plan["selection"] == []
    assert plan["problems"] == ["AC1000: mọi lớp còn chỗ đều học vào sáng T7; chưa chọn được lớp tránh khung này."]


def test_preferred_session_comes_first():
    rows = table(row("100001", "AC1000", "3", MORNING), row("100002", "AC1000", "3", AFTERNOON, "40"))
    plan = class_table.plan_classes(["AC1000"], rows, prefer="C")
    assert plan["selection"][0]["class_code"] == "100002"


def test_the_preferred_session_holds_in_every_option_for_the_named_course():  # T-REG-12
    rows = table(row("100001", "AC1000", "2", MORNING), row("100002", "AC1000", "3", AFTERNOON),
                 row("100003", "AC1000", "4", MORNING),
                 row("200001", "AC2000", "5", MORNING), row("200002", "AC2000", "6", AFTERNOON),
                 row("200003", "AC2000", "7", MORNING))
    plan = class_table.plan_classes(["AC1000", "AC2000"], rows, prefer="C", prefer_courses=("AC2000",))
    assert len(plan["options"]) == 3
    assert all(r["class_code"] == "200002" for option in plan["options"] for r in option if r["course_code"] == "AC2000")
    assert {r["class_code"] for option in plan["options"] for r in option if r["course_code"] == "AC1000"} == {"100001", "100002", "100003"}


def test_the_pair_that_clashes_is_named():  # 7.2 A2
    rows = table(row("100001", "AC1000", "2", MORNING), row("200001", "AC2000", "2", MORNING),
                 row("300001", "AC3000", "4", MORNING))
    plan = class_table.plan_classes(["AC1000", "AC2000", "AC3000"], rows)
    assert plan["selection"] == []
    assert "Mọi lớp còn chỗ của AC1000 và AC2000 đều trùng lịch nhau." in plan["problems"][-1]


def test_up_to_three_options_that_differ():
    rows = table(*[row(f"10000{index}", "AC1000", str(day), MORNING) for index, day in enumerate((2, 3, 4, 5), 1)],
                 row("200001", "AC2000", "6", MORNING), row("200002", "AC2000", "7", MORNING))
    plan = class_table.plan_classes(["AC1000", "AC2000"], rows)
    assert len(plan["options"]) == 3 and plan["alternatives"] == 7
    codes = [{r["class_code"] for r in option} for option in plan["options"]]
    assert len({frozenset(item) for item in codes}) == 3
    assert {"200001", "200002"} <= set().union(*codes)  # the second course varies too, not only the first


@pytest.mark.parametrize("text, number", [("Phương án 2", 2), ("chọn pa 1 nhé", 1), ("3", 3), ("phuong an so 2", 2),
                                          ("Phương án 2 có học thứ 7 không?", None), ("2 lớp", None)])
def test_option_choice(text, number):
    assert task_intents.option_choice(text) == number


def test_a_choice_repeats_the_open_request_without_the_model():
    now = datetime(2026, 11, 26, 10, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
    pending = {"id": "t", "intent": Intent(action="class_register", registrations=[{"course_code": "AC1000"}]).model_dump(mode="json")}
    config = SimpleNamespace(intent_api_key="key", intent_local_fast_path=False)
    with patch.object(task_intents, "settings", config), \
         patch.object(task_intents, "semantic_extract", side_effect=AssertionError("no model call")):
        intent = task_intents.extract("Phương án 2", {"pending": pending, "draft_options": {"action": "class_register"}}, now)
    assert intent.action == "class_register" and intent.registrations[0].course_code == "AC1000"


def test_the_whole_exchange(tmp_path):
    """Options → "phương án 2" → a draft of that option; a number past the options asks again."""
    from uuid import uuid4
    from app import chat_store
    from app.core.tasks.task_agent import TaskAgent
    from app.schemas import ChatRequest
    from mcp_servers.services.study_profile import private_graph
    sheet = "\n".join("\t".join(cells) for cells in [HEADER, row("100001", "AC1000", "2", MORNING),
                                                      row("100002", "AC1000", "3", AFTERNOON, "20")])
    request = Intent(action="class_register", registrations=[{"course_code": "AC1000"}])
    session, agent = str(uuid4()), TaskAgent()
    with patch.object(chat_store, "DB_PATH", tmp_path / "chat.db"), patch.object(chat_store, "postgres_url", return_value=""), \
         patch.object(private_graph, "DB_PATH", tmp_path / "graph.db"), \
         patch.object(timetable, "load", return_value=([], None)), \
         patch.object(task_intents, "extract", return_value=request):
        ask = lambda text: agent.handle(ChatRequest(question=text, session_id=session, request_id=uuid4()))  # noqa: E731
        offered = ask("Đăng ký lớp cho AC1000\n" + sheet)
        assert offered.task_status == "needs_information" and "Phương án 2:" in offered.answer
        assert "100002 (AC1000" in offered.answer.split("Phương án 2:")[1]
        card = next(action for action in offered.actions if action["type"] == "timetable_options")
        assert [option["class_codes"] for option in card["options"]] == [["100001"], ["100002"]]
        again = ask("Phương án 5")
        assert again.task_status == "needs_information" and "Chỉ có 2 phương án" in again.answer
        draft = ask("Phương án 2")
    assert draft.task_status == "awaiting_confirmation", draft.answer
    assert "| 100002 | AC1000 |" in draft.answer and "100001" not in draft.answer
    assert "Theo phương án 2 bạn chọn." in draft.answer
