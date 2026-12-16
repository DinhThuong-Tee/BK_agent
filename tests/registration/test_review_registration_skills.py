"""Skills review 2026-11-25 on class registration and the study profile (docs/REVIEW-SKILLS.md #12–#15, #35–#38).
No browser and no QLĐT: the portal is a fake."""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.agent import confirmations
from app.core.tasks import memory as task_memory
from app.core.codes import semester_code
from app.core.tasks.intent_schema import Intent
from app.skill_runtime.academic_registration import task_registration
from app.skill_runtime.study_profile.task_profile import StudyProfileTaskMixin


class FakePortal:
    def __init__(self, result):
        self.result, self.calls = result, []

    def run(self, *args):
        self.calls.append(args)
        return self.result


def confirmed_task(minutes_ago=0, **extra):
    stamp = (task_registration.now_local() - timedelta(minutes=minutes_ago)).isoformat()
    task = {"id": "t", "confirmed": True, "confirmed_at": stamp, "term": "20261",
            "selection": [{"class_code": "174410", "course_code": "AC2010"}], **extra}
    return {"pending": task}, task


def run(state, task, result, operation=None):
    portal = FakePortal(result)
    with patch.object(task_registration, "portal", portal):
        answer = task_registration.RegistrationTaskMixin().class_registration(
            SimpleNamespace(registration_operation=operation), state, task, [])
    return answer, portal


@pytest.mark.parametrize("text, code", [
    ("20261", "20261"), ("2026.1", "20261"), ("2026-2", "20262"), ("kỳ 1 năm 2026", "20261"),
    ("Học kỳ 2 năm học 2026-2027", "20262"), ("HK1 2026", "20261"), ("học kỳ hè 2026", "20263"),
    ("Học kỳ 1", None), ("năm 2026", None), ("abc", None)])
def test_semester_code(text, code):
    assert semester_code(text) == code


def test_the_intent_stores_a_readable_semester_as_its_code_and_keeps_the_rest():
    assert Intent(action="class_register", semester="kỳ 1 năm 2026").semester == "20261"
    assert Intent(action="class_register", semester="Học kỳ 1").semester == "Học kỳ 1"


def test_a_semester_without_a_year_is_asked_before_any_draft():  # #14
    state = {"pending": {"id": "t"}}
    intent = Intent(action="class_register", semester="Học kỳ 1", registrations=[{"class_code": "174410"}])
    answer = task_registration.RegistrationTaskMixin().registration(intent, state, "s")
    assert answer.task_status == "needs_information" and "20261" in answer.answer
    intent = Intent(action="index_document", semester="Học kỳ 1", credit_limit=20)
    answer = StudyProfileTaskMixin().index_document(intent, {"pending": {"id": "t"}}, "s")
    assert answer.task_status == "needs_information" and "20261" in answer.answer


def test_the_named_semester_is_the_portal_term_and_shown_in_the_preview(monkeypatch):  # #15
    monkeypatch.setattr(task_registration.timetable, "load", lambda folder=None, semester=None: ([], None))
    monkeypatch.setattr(task_registration, "profile_report", lambda codes, semester: ([], False))
    state = {"pending": {"id": "t"}}
    intent = Intent(action="class_register", semester="20271", registrations=[{"class_code": "174410"}])
    answer = task_registration.RegistrationTaskMixin().registration(intent, state, "s")
    assert state["pending"]["term"] == "20271"
    assert "kỳ 20271" in answer.answer and answer.task_status == "awaiting_confirmation"


def test_a_stale_consent_is_shown_again_before_the_portal_is_touched():  # #35
    state, task = confirmed_task(minutes_ago=31, portal_phase="captcha", portal_codes=["174410"])
    answer, portal = run(state, task, {"status": "finished", "results": []})
    assert portal.calls == []
    assert answer.task_status == "awaiting_confirmation" and "quá 30 phút" in answer.answer
    assert task["confirmed"] is False and "portal_phase" not in task


def test_a_fresh_consent_runs():
    state, task = confirmed_task(minutes_ago=1)
    answer, portal = run(state, task, {"status": "captcha_required", "codes": ["174410"]})
    assert portal.calls and answer.task_status == "waiting"


def test_a_stray_class_on_the_portal_keeps_the_draft_and_explains():  # #2
    state, task = confirmed_task()
    answer, _ = run(state, task, {"status": "stray_pending", "codes": ["162559"], "undone": False})
    assert answer.task_status == "waiting" and state["pending"] is task
    assert "162559" in answer.answer and "Hủy thay đổi" in answer.answer


def test_a_stop_reports_whether_hủy_thay_đổi_was_pressed():  # #38
    state, task = confirmed_task()
    answer, _ = run(state, task, {"status": "portal_warning", "code": "174410", "messages": ["Trùng thời khoá biểu"], "undone": False})
    assert "không bấm được “Hủy thay đổi”" in answer.answer
    state, task = confirmed_task()
    answer, _ = run(state, task, {"status": "not_found", "code": "174410", "undone": True})
    assert "đã bấm “Hủy thay đổi”" in answer.answer


def test_a_switched_task_starts_the_portal_over():  # #36
    state = {"pending": None, "task_archive": [{"id": "a", "confirmed": True, "confirmed_at": "x", "portal_phase": "captcha",
                                                "portal_codes": ["174410"], "intent": {"action": "class_register"}}]}
    task_memory.switch(state, "a")
    assert not ({"portal_phase", "portal_codes", "confirmed_at"} & state["pending"].keys())
    assert state["pending"]["confirmed"] is False


def test_dropping_a_class_is_a_dangerous_confirmation():  # #37
    pending = {"id": "t", "intent": {"action": "class_register", "registration_operation": "cancel"}}
    action = confirmations.confirm_action(pending, task_registration.now_local())
    assert action["danger"] is True and action["confirm_label"] == "Xác nhận hủy lớp"
    pending["intent"]["registration_operation"] = "register"
    assert confirmations.confirm_action(pending, task_registration.now_local())["danger"] is False


def class_row(code, course, kind, weekday="T2", start=1, companion=None, status=None):
    return {"class_code": code, "course_code": course, "kind": kind, "companion": companion or code, "status": status,
            "meetings": [{"weekday": weekday, "session": "S", "periods": [start, start + 2], "weeks": [2, 3]}]}


def test_a_tn_class_goes_with_the_main_class_it_names():  # #40
    from mcp_servers.services.academic_registration import class_table
    table = [class_row("162560", "EE6868", "LT+BT", "T2"), class_row("162559", "EE6868", "LT+BT", "T3"),
             class_row("760816", "EE6868", "TN", "T4", companion="162559")]
    plan = class_table.plan_classes(["EE6868"], table)
    assert {row["class_code"] for row in plan["selection"]} == {"760816", "162559"}
    warnings = class_table.check_selection([{"class_code": "760816"}, {"class_code": "162560"}], table)
    assert any("đi kèm lớp 162559" in text for text in warnings)


def test_a_cancelled_class_is_not_planned_and_is_flagged():  # #41
    from mcp_servers.services.academic_registration import class_table
    table = [class_row("100001", "AC1000", "LT+BT", status="Hủy lớp"), class_row("100002", "AC1000", "LT+BT", "T3", status="Hoạt động")]
    plan = class_table.plan_classes(["AC1000"], table)
    assert [row["class_code"] for row in plan["selection"]] == ["100002"]
    assert any("Hủy lớp" in text for text in class_table.check_selection([{"class_code": "100001"}], table))
    assert not class_table.check_selection([{"class_code": "100002"}], table)


def test_a_timetable_file_that_gives_no_class_is_named(tmp_path):  # #42
    from mcp_servers.services.academic_registration import timetable
    (tmp_path / "tkb_20261.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (tmp_path / "cu.xls").write_bytes(b"x")
    note = timetable.unreadable_note(folder=tmp_path)
    assert "tkb_20261.csv" in note and "Mã_lớp" in note and "cu.xls" in note


def test_a_profile_code_the_student_never_wrote_is_dropped():  # #44
    from app.core.tasks.intent_schema import AcademicFact
    state = {"pending": {"id": "t"}, "dropped_fact_codes": ["IT9999"]}
    intent = Intent(action="index_document", facts=[AcademicFact(code="IT3080", title="Mạng máy tính", credits=3)])
    answer = StudyProfileTaskMixin().index_document(intent, state, "s")
    assert "IT9999" in answer.answer and "IT3080 (Mạng máy tính)" in answer.answer
