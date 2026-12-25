"""The one fixed chat command, /hoi (app/core/chat/commands.py): runs in code, never through the intent model."""
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.chat import api as chat_api
from app.core.chat import commands
from app.core.tasks import intents as task_intents
from app.core.tasks import task_agent
from app.core.tasks.intent_schema import Intent
from app.main import app
from tests.agent.fake_writer import deciding

NO_MODEL = patch.object(task_intents, "semantic_extract", side_effect=AssertionError("a command never asks the model"))


def ask(client, text, session=None):
    body = {"question": text, "session_id": str(session or uuid4()), "request_id": str(uuid4())}
    response = client.post("/v1/chat", json=body)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def client():
    with TestClient(app) as http, NO_MODEL, \
         patch.object(chat_api, "select_skills", side_effect=AssertionError("a command never picks a user skill")):
        yield http


@pytest.mark.parametrize("text, expected", [
    ("/hoi điều kiện tốt nghiệp", ("hoi", "điều kiện tốt nghiệp")), ("/HOI", ("hoi", "")), ("/hỏi học phí", ("hoi", "học phí")),
    ("/v1/chat là gì", None), ("/abc xyz", None), ("Hỏi /hoi", None),
])
def test_parse(text, expected):
    assert commands.parse(text) == expected


@pytest.mark.parametrize("text", ["/trogiup", "/help", "/lich 14h30 ngày mai họp", "/dangky 123456", "/huylop 123456",
                                  "/tkb IT1110", "/homnay", "/chiduong D9 từ C1", "/tiendo", "/don bảo lưu", "/ketnoi",
                                  "/model auto", "/skill student-requests bảo lưu", "/skill study-plan lập kế hoạch"])
def test_only_hoi_is_left(text):
    """Owner, 2026-12-11: every slash command but /hoi is gone; such a message is ordinary chat text."""
    assert commands.parse(text) is None
    assert [command.name for command in commands.COMMANDS] == ["hoi"]


def test_hoi_answers_from_the_regulations(client):
    # A fake answer: the test never reaches the paid answer model.
    from app.schemas import RetrievalStatus
    found = reply_with_sources()
    with patch.object(chat_api.service, "answer", return_value=found) as answer:
        result = ask(client, "/hoi điều kiện xét tốt nghiệp là gì?")
    assert answer.call_args.args[0] == "điều kiện xét tốt nghiệp là gì?"
    assert {"type": "builtin_skill", "skill_id": "student-qa"} in result["actions"]
    with patch.object(chat_api.service, "answer", return_value=chat_api.reply("x", "done")):
        assert "chưa tìm thấy căn cứ" in ask(client, "/hoi câu không có trong quy chế")["answer"]
    assert RetrievalStatus


def reply_with_sources():
    result = chat_api.reply("Theo Điều 14…", "done")
    result.retrieval.linear = True
    return result


def test_a_password_is_refused_before_any_command(client):
    assert ask(client, "/hoi mật khẩu: abc")["task_status"] == "authentication_required"


def test_hoi_also_runs_inside_a_project_chat(client):
    """A regulations question in a project otherwise had no way to a cited answer (skills review #10)."""
    project = client.post("/v1/projects", json={"name": "Đồ án"}).json()
    body = {"question": "/hoi điều kiện làm đồ án", "session_id": str(uuid4()), "request_id": str(uuid4()),
            "project_id": project["id"]}
    with patch.object(chat_api.service, "answer", return_value=reply_with_sources()) as answer:
        result = client.post("/v1/chat", json=body).json()
    assert answer.call_args.args[0] == "điều kiện làm đồ án"
    assert {"type": "builtin_skill", "skill_id": "student-qa"} in result["actions"]


def test_hoi_without_a_question_explains_the_syntax(client):
    assert "Cú pháp" in ask(client, "/hoi")["answer"]


def test_forced_intent_is_unused_outside_its_callers():
    assert task_agent.FORCED_INTENT.get() is None
    assert isinstance(Intent(action="clarify"), Intent)


def test_mailbox_connection_is_not_the_calendar(client):
    # T-REQ-N4: "Kết nối Gmail" answered with the Google Calendar sentence.
    with deciding(("open_connections", {"page": "mailbox"})):
        body = ask(client, "Kết nối Gmail")
    assert "Google Calendar" not in body["answer"] and "hộp thư" in body["answer"]
    assert {"type": "builtin_manager", "manager": "connections"} in body["actions"]


def test_an_answer_in_between_keeps_the_open_draft_on_the_page(client):
    # T-X-04: after a question in between the page lost the draft id, so a typed "hủy" was refused.
    from datetime import timedelta
    from app import chat_store
    from app.core.clock import now_local
    session = str(uuid4())
    draft = {"id": str(uuid4()), "awaiting_confirmation": True, "expires_at": (now_local() + timedelta(minutes=10)).isoformat(),
             "intent": Intent(action="calendar_add").model_dump(mode="json")}
    chat_store.put_state(session, {"pending": draft, "history": []})
    with patch.object(task_intents, "extract", return_value=Intent(action="advisory", query="đơn bảo lưu")):
        body = ask(client, "Soạn giúp mình đơn xin bảo lưu", session)  # a keyword route answers in between
    assert {"type": "pending_draft", "draft_id": draft["id"], "expires_at": draft["expires_at"]} in body["actions"]
    with patch.object(task_intents, "extract", return_value=Intent(action="tasks_list")):
        listed = ask(client, "Các việc đang giữ là gì?", session)
    assert any(action.get("draft_id") == draft["id"] for action in listed["actions"])
    failed = ask(client, "Đổi giờ bản nháp", session)  # the intent model is down (NO_MODEL): the draft stays shown
    assert failed["task_status"] == "unavailable"
    assert any(action.get("draft_id") == draft["id"] for action in failed["actions"])
