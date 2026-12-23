"""Registration drafts that must not be made (skill_specs 7.2 E8, A4, REG-07, REG-12), and the intent rule for
course codes the student wants classes for (the former "mã học phần → course_register" rule sent "chọn lớp
IT1110 …" to the checklist only).

A class code missing from the term's timetable or pasted class table, and a selection over the student's own
credit limit, used to become a draft with a "chốt" button and only a note. Missing prerequisites stay advice.
"""
from unittest.mock import patch
from uuid import uuid4

import pytest

from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.tasks.task_agent import TaskAgent
from app.core.tasks.intent_schema import Intent
from app.schemas import ChatRequest
from skills import registry
from app.skill_runtime.academic_registration import task_registration
from mcp_servers.services.academic_registration import timetable
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile import course_checks
from tests.registration.test_class_registration import HEADER, SHEET, xlsx


@pytest.fixture
def agent(tmp_path, monkeypatch):
    folder = tmp_path / "tkb"
    folder.mkdir()
    (folder / "tkb-20261.xlsx").write_bytes(xlsx([HEADER, *SHEET]))
    monkeypatch.setattr(timetable, "FOLDER", folder)
    monkeypatch.setattr(task_registration.portal, "run", lambda *a: pytest.fail("the portal needs 'chốt'"))
    session = uuid4()

    def ask(intent):
        # Codes the student did not write are dropped (chat_tasks), so the message names them.
        text = "Đăng ký lớp " + " ".join(item["class_code"] for item in intent["registrations"])
        with patch.object(task_intents, "extract", return_value=Intent.model_validate(intent)):
            return TaskAgent().handle(ChatRequest(question=text, session_id=session, request_id=uuid4()))
    ask.session = session
    return ask


def check(failures=(), over=False):
    return patch.object(course_checks, "academic_check",
                        return_value={"missing": [], "failures": list(failures), "credit_limit_exceeded": over})


def test_a_class_code_missing_from_the_timetable_makes_no_draft(agent):
    with check():
        result = agent({"action": "class_register", "semester": "20261", "registrations": [{"class_code": "999999"}]})
    assert result.task_status == "needs_information"
    assert "999999" in result.answer and "chưa lập bản nháp" in result.answer
    assert not (chat_store.get_state(str(agent.session)).get("pending") or {}).get("selection")


def test_a_known_class_still_makes_a_draft(agent):
    with check():
        result = agent({"action": "class_register", "semester": "20261", "registrations": [{"class_code": "174410"}]})
    assert result.task_status == "awaiting_confirmation", result.answer


def test_without_any_timetable_the_draft_goes_ahead_with_a_note(agent, tmp_path, monkeypatch):
    monkeypatch.setattr(timetable, "FOLDER", tmp_path / "empty")
    with check():
        result = agent({"action": "class_register", "semester": "20262", "registrations": [{"class_code": "999999"}]})
    assert result.task_status == "awaiting_confirmation", result.answer
    assert "chưa kiểm tra được" in result.answer


def test_over_the_saved_credit_limit_makes_no_draft(agent):
    with check(["Tổng tín chỉ 20 + 2 vượt giới hạn 20 trong dữ liệu đã cung cấp"], over=True):
        result = agent({"action": "class_register", "semester": "20261", "registrations": [{"class_code": "174410"}]})
    assert result.task_status == "needs_information"
    assert "vượt giới hạn tín chỉ" in result.answer and "bỏ bớt" in result.answer


def test_a_missing_prerequisite_is_advice_the_student_may_overrule(agent):
    with check(["AC2010: chưa đạt tiên quyết IT1110"]):
        result = agent({"action": "class_register", "semester": "20261", "registrations": [{"class_code": "174410"}]})
    assert result.task_status == "awaiting_confirmation", result.answer
    assert "chưa đạt tiên quyết IT1110" in result.answer


def test_academic_check_flags_the_credit_limit_apart_from_other_failures():
    private_graph.parse_and_index_document({"facts": [{"code": "IT1110", "credits": 4, "prerequisites": []}],
                                           "events": [], "semester": "20261", "credit_limit": 3, "used_credits": 0})
    report = course_checks.academic_check([{"course_code": "IT1110"}], "20261")
    assert report["credit_limit_exceeded"] is True


def test_the_intent_rule_sends_class_picking_for_course_codes_to_class_register():
    rule = registry.intent_action_text()
    assert "đăng ký lớp cho IT1110" in rule and "khi đó là class_register" in rule


WORK = {"id": "work", "title": "Đi làm thêm", "day": "2026-09-07", "start": "07:00:00", "end": "10:00:00", "reminder_minutes": 15,
        "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=MO;UNTIL=20270125T165959Z"]}


def class_draft(code, operation="register"):
    return {"action": "class_register", "semester": "20261", "registration_operation": operation, "registrations": [{"class_code": code}]}


@pytest.mark.parametrize("code, operation, event, warned", [
    ("174410", "register", {}, True),  # Monday 09:20-11:45, work until 10:00
    ("174410", "register", {"end": "09:20:00"}, False),  # ends as the class starts
    ("162559", "register", {}, False),  # Thursday
    ("174410", "cancel", {}, False),  # leaving the class clears the clash
    ("174410", "register", {"class_code": "174410"}, False),  # the class's own events, already in the calendar
])
def test_a_clash_with_the_saved_calendar_is_a_note_on_the_card(agent, code, operation, event, warned):
    from app.skill_runtime.personal_calendar import calendar_store
    calendar_store.save_events([{**WORK, **event}])
    with check():
        result = agent(class_draft(code, operation))
    assert result.task_status == "awaiting_confirmation", result.answer  # a note, never a refusal
    assert ("trùng giờ với “Đi làm thêm”" in result.answer) is warned, result.answer
