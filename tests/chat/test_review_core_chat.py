"""Fixes from the 2026-11-18 review (reports/system_review_2026-11-18.md) in the chat core: the intent-model gate,
the TaskAgent's draft deadline, uncertain tasks, receipts, session locks and the credential refusal."""
import logging
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import chat_store
from app.core.chat import api as chat_api
from app.core.tasks import task_agent as chat_tasks
from app.core.skills import bridge as skill_bridge
from app.core.tasks import gate as task_gate
from app.core.tasks import intents as task_intents
from app.core.tasks.task_agent import TaskAgentCore, agent, reply
from app.core.clock import LOCAL_TZ
from app.core.tasks.helpers import prepare_events
from app.core.tasks.intent_schema import Intent
from app.main import app
from app.schemas import ChatRequest
from app.skill_runtime.custom_skills import skills as custom_skills

PLAIN = "Điều kiện xét tốt nghiệp là gì?"


def gate(state, question=PLAIN):
    request = SimpleNamespace(question=question, control=None, draft_id=None, attachment_id=None)
    return task_gate.answers_without_model(request, state)


# --- F109 / F040: the gate -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("state", [{"agent_run": {"status": "completed"}}, {"agent_run": {"status": "cancelled"}},
                                   {"task_archive": [{"id": "t1"}]}, {"listed": [{"title": "Họp"}]}])
def test_finished_work_left_in_the_chat_no_longer_turns_the_gate_off(state):
    assert gate(state) is True


def test_a_question_about_held_work_or_a_listed_item_still_goes_to_the_model():
    assert gate({"task_archive": [{"id": "t1"}]}, "Các công việc đang giữ là gì?") is False
    assert gate({"listed": [{"title": "Họp"}]}, "Mục số 2 là lúc mấy giờ?") is False
    assert gate({}, "Mục số 2 là lúc mấy giờ?") is task_gate.plain_question("Mục số 2 là lúc mấy giờ?")


# --- F006: credentials are refused before every route ----------------------------------------------------------------
@pytest.mark.parametrize("extra", [{"question": "/hoi mật khẩu: abc12345"},
                                   {"question": "/skill demo mật khẩu: abc12345"},  # no longer a command: plain text
                                   {"question": "Quản lý skill, mật khẩu: abc12345"},
                                   {"question": "Tóm tắt dự án, password=abc12345", "project_id": str(uuid4())}])
def test_a_password_is_refused_on_every_route(extra):
    session = str(uuid4())
    body = {"session_id": session, "request_id": str(uuid4()), **extra}
    with patch.object(chat_api.service, "answer", side_effect=AssertionError("sent to /hoi or regulations")), \
         patch.object(custom_skills, "execute_skills", side_effect=AssertionError("sent to a user skill")), \
         patch.object(chat_api.project_advisor, "answer", side_effect=AssertionError("sent to the project model")), \
         patch.object(chat_api.project_store, "bind_session", side_effect=AssertionError("stored")), \
         patch.object(chat_api, "select_skills", side_effect=AssertionError("sent to the skill selector")):
        result = TestClient(app).post("/v1/chat", json=body).json()
    assert result["task_status"] == "authentication_required"
    assert chat_store.get_state(session).get("history", []) == []  # nothing stored


# --- F061: session locks are dropped when unused -------------------------------------------------------------------
def test_session_locks_leave_the_table_and_stay_reentrant():
    from app.core.tasks import session_locks
    with session_locks.session_lock("s1"):
        with session_locks.session_lock("s1"):
            assert session_locks._session_locks["s1"][1] == 2
    assert "s1" not in session_locks._session_locks


# --- F024 / F021 / F020 / F062 / F084: the TaskAgent turn -----------------------------------------------------------
def past():
    return (datetime.now(LOCAL_TZ) - timedelta(hours=1)).isoformat()


def run(session, intent, question="Xem các công việc đang giữ", **fields):
    with patch.object(task_intents, "extract", return_value=intent):
        return agent.handle(ChatRequest(question=question, session_id=session, request_id=uuid4(), **fields))


def draft(**fields):
    return {"id": str(uuid4()), "intent": Intent(action="calendar_add").model_dump(mode="json"), **fields}


def test_an_expired_draft_does_not_swallow_a_new_request():
    session = str(uuid4())
    chat_store.put_state(session, {"pending": draft(awaiting_confirmation=True, expires_at=past()), "history": []})
    result = run(session, Intent(action="tasks_list"))
    assert "hết hạn" not in result.answer
    assert chat_store.get_state(session)["pending"] is None
    chat_store.put_state(session, {"pending": draft(awaiting_confirmation=True, expires_at=past()), "history": []})
    assert "hết hạn" in run(session, Intent(action="resume"), "tiếp tục").answer  # acting on the old draft


def test_a_confirmed_draft_waiting_for_sign_in_does_not_expire():
    session = str(uuid4())
    chat_store.put_state(session, {"pending": draft(confirmed=True, execution_state="waiting", expires_at=past()),
                                   "history": []})
    with patch.object(agent, "execute", return_value=reply("Đã tiếp tục.")) as execute:
        result = run(session, Intent(action="resume"), "tiếp tục")
    assert result.answer == "Đã tiếp tục." and execute.called


def test_an_uncertain_task_does_not_block_a_paused_agent_run_and_cancel_clears_it():
    session = str(uuid4())
    chat_store.put_state(session, {"pending": None, "history": [], "uncertain_task": {"id": "u1"},
                                   "agent_run": {"status": "paused_limit"}})
    with patch("app.core.agent.runtime.run", return_value=reply("Tiếp tục chạy.")) as resumed:
        assert run(session, Intent(action="resume"), "tiếp tục").answer == "Tiếp tục chạy."
    assert resumed.called
    result = run(session, Intent(action="cancel"), "hủy", control="cancel")
    assert result.task_status == "done" and "uncertain_task" not in chat_store.get_state(session)


def test_an_uncertain_task_tells_how_to_end_the_wait():
    session = str(uuid4())
    chat_store.put_state(session, {"pending": None, "history": [], "uncertain_task": {"id": "u1"}})
    result = run(session, Intent(action="resume"), "tiếp tục")
    assert result.task_status == "interrupted" and "hủy" in result.answer


def test_a_bookkeeping_error_still_leaves_an_answer_under_the_receipt():
    session, request_id = str(uuid4()), uuid4()
    chat_store.put_state(session, {"pending": None, "history": [], "uncertain_task": {"id": "u1"}})
    request = ChatRequest(question="Xem các công việc đang giữ", session_id=session, request_id=request_id)
    with patch.object(task_intents, "extract", return_value=Intent(action="tasks_list")), \
         patch.object(skill_bridge, "action_owner", side_effect=RuntimeError("boom")):
        first = agent.handle(request)
    assert first.task_status == "interrupted"
    assert agent.handle(request).answer == first.answer  # not "đang được xử lý" forever


def test_an_intent_model_error_is_logged(caplog):
    session = str(uuid4())
    chat_store.put_state(session, {"pending": None, "history": [], "uncertain_task": {"id": "u1"}})
    with caplog.at_level(logging.ERROR, logger="app.core.tasks.task_agent"), \
         patch.object(task_intents, "extract", side_effect=RuntimeError("boom")):
        result = agent.handle(ChatRequest(question="tiếp tục", session_id=session, request_id=uuid4()))
    assert result.task_status == "unavailable"
    assert "intent extraction failed" in caplog.text


# --- F039: the engine works without the calendar mixin --------------------------------------------------------------
def test_a_clarification_needs_no_calendar_mixin():
    result = TaskAgentCore()._execute_task_action(Intent(action="clarify", clarification="Bạn muốn xem lịch ngày nào?"), {}, "s")
    assert result.task_status == "needs_information"


# --- F108: a reminder for a time already gone ------------------------------------------------------------------------
def test_a_past_one_off_event_is_refused_when_asked():
    now = datetime.fromisoformat("2026-10-22T10:00:00+07:00")
    intent = Intent(action="calendar_add", events=[dict(title="Họp", day="2026-10-22", start="09:00")])
    events, missing = prepare_events(intent, str(uuid4()), now, reject_past=True)
    assert not events and "đã qua" in missing[0]
    assert prepare_events(intent, str(uuid4()), now)[0]  # a study-profile timetable may hold past dates
    future = Intent(action="calendar_add", events=[dict(title="Họp", day="2026-10-22", start="11:00")])
    assert prepare_events(future, str(uuid4()), now, reject_past=True)[0]


# --- 2026-11-20: regulation questions and an intent-model outage ---------------------------------------------------
REGULATION_QUESTIONS = [
    "Sinh viên năm 2 đang bị cảnh báo học tập mức 1 muốn đăng ký 24 tín chỉ trong học kỳ chính để kịp tiến độ. "
    "Quy chế có giới hạn số tín chỉ tối đa đối với sinh viên bị cảnh báo không?",
    "Chương trình 4 năm có 130 tín chỉ. Sinh viên đã tích lũy 70 tín chỉ sau 5 học kỳ chính. Thời gian tối đa "
    "sinh viên được phép học là bao lâu, và có khả thi với giới hạn đăng ký tối đa mỗi kỳ không?",
    "Sinh viên đã đăng ký một học phần tự chọn nhưng lớp bị hủy do không đủ số lượng. Sinh viên có bị xử lý "
    "vì đăng ký dưới mức tối thiểu không và phải làm gì?",
]


@pytest.mark.parametrize("question", REGULATION_QUESTIONS)
def test_regulation_questions_about_students_skip_the_intent_model(question):
    # Folded, "đối với" read as "đổi" and "hủy" as an order to the app, so these needed the intent model.
    assert task_gate.plain_question(question)


def test_an_intent_outage_still_answers_a_question_from_the_regulations():
    session = str(uuid4())
    chat_store.put_state(session, {"pending": None, "history": [], "listed": [{"title": "Họp"}]})
    question = "Mục số 2 trong quy chế đào tạo nói gì về học phí?"  # reaches the model: a listed item is named
    with patch.object(task_intents, "extract", side_effect=task_intents.IntentUnderstandingUnavailable("down")):
        result = agent.handle(ChatRequest(question=question, session_id=session, request_id=uuid4()))
    assert result is None  # the chat answers it from the regulations
    with patch.object(task_intents, "extract", side_effect=task_intents.IntentUnderstandingUnavailable("down")):
        task = agent.handle(ChatRequest(question="Nhắc tôi 2h chiều mai họp nhóm", session_id=session, request_id=uuid4()))
    assert task.task_status == "unavailable" and "công việc đang chờ" not in task.answer  # nothing was waiting


def test_reading_the_personal_calendar_is_a_task_not_a_regulations_question():
    # "Hiện tại lịch cá nhân đang có gì" was answered from the regulations (2026-11-20).
    for text in ("hiện tại lịch cá nhân đang có gì", "lịch riêng tuần này có gì"):
        assert task_intents.is_task(text) and not task_gate.plain_question(text)
    assert task_gate.plain_question("Lịch thi cuối kỳ khi nào?")


def test_an_intent_outage_answers_a_statement_too():
    # "em rớt môn rồi" asks nothing of the app: without the intent model it still gets the regulations answer.
    session = str(uuid4())
    chat_store.put_state(session, {"pending": None, "history": [], "listed": [{"title": "Họp"}]})
    with patch.object(task_intents, "extract", side_effect=task_intents.IntentUnderstandingUnavailable("down")):
        assert agent.handle(ChatRequest(question="em rớt môn rồi", session_id=session, request_id=uuid4())) is None


def test_an_intent_outage_still_reads_the_personal_calendar():
    # api.xah.io refused the key (401) on 2026-11-22 and "hiện tại lịch cá nhân có gì" got "try again": a read
    # changes nothing, so it is parsed locally when the model fails. Writes still wait for the model.
    from datetime import datetime
    now = datetime(2026, 11, 22, 10)
    with patch.object(task_intents, "semantic_extract", side_effect=RuntimeError("401")):
        assert task_intents.extract("hiện tại lịch cá nhân có gì", {}, now).action == "calendar_list"
        today = task_intents.extract("hôm nay tôi có lịch gì", {}, now)
        assert (today.action, today.from_day, today.to_day) == ("calendar_list", now.date(), now.date())
        for write in ("thêm lịch họp nhóm vào chiều thứ sáu", "xóa lịch cá nhân hôm nay"):
            try:
                task_intents.extract(write, {}, now)
            except task_intents.IntentUnderstandingUnavailable:
                continue
            raise AssertionError(write)
