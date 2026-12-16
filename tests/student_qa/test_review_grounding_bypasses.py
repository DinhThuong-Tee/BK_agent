"""Skills review 2026-11-25 (docs/REVIEW-SKILLS.md #9, #10, #67): user skills and project chats do not answer the
school's rules from general knowledge, and a regulations question always has a way to a cited answer."""
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.chat import api as chat_api
from app.core.tasks import intents as task_intents
from app.main import app
from app.skill_runtime.custom_skills import skills
from app.skill_runtime.study_projects import project_advisor
from tests.models.test_advisory_model_budget import FakeOpenAI, fake  # noqa: F401  (the fake model and its fixture)
from tests.chat.test_chat_commands import reply_with_sources


@pytest.fixture
def client():
    with TestClient(app) as http, patch.object(task_intents, "semantic_extract", side_effect=AssertionError("no model")):
        yield http


def test_hoi_works_inside_a_project_chat(client):  # #10
    project = client.post("/v1/projects", json={"name": "Đồ án"}).json()
    body = {"question": "/hoi điều kiện làm đồ án tốt nghiệp?", "session_id": str(uuid4()), "request_id": str(uuid4()),
            "project_id": project["id"]}
    with patch.object(chat_api.service, "answer", return_value=reply_with_sources()) as answer:
        result = client.post("/v1/chat", json=body).json()
    assert answer.called and {"type": "builtin_skill", "skill_id": "student-qa"} in result["actions"]


def test_the_project_advisor_never_answers_school_rules_from_general_knowledge():  # #10
    assert "không bao giờ trả lời từ kiến thức chung" in " ".join(project_advisor.SYSTEM_PROMPT.split())
    assert "/hoi" in project_advisor.SYSTEM_PROMPT


def test_a_user_skill_answer_is_labelled_and_told_not_to_state_school_rules(fake, monkeypatch):  # #9
    monkeypatch.setattr(skills, "get_enabled_skill", lambda skill_id, question="": {
        "name": "Kế hoạch", "instructions": "Lập kế hoạch học.", "context": "", "loaded_files": ["skill.md"]})
    monkeypatch.setattr(skills, "log_skill_event", lambda *args: None)
    fake.replies = {"main-model": "Kế hoạch tuần.", "backup-1": "", "backup-2": ""}
    result = skills.execute_skills(["plan"], "Học phí kỳ này bao nhiêu và lập kế hoạch giúp mình", "automatic", "test")
    system = fake.calls[0]["messages"][0]["content"]
    assert result.generated_by == "user-skill"
    assert "/hoi" in system and "quy định" in system


def test_an_auto_selected_skill_that_fails_is_told_to_the_student(client):  # #67, changed by review 2026-12-02
    # It used to fall through to the regulations answer silently; the student now learns the skill did not run.
    failed = chat_api.reply("Model chưa xử lý được skill lúc này.", "unavailable")
    with patch.object(chat_api, "select_skills", return_value=(["plan"], "router")), \
         patch("app.skill_runtime.custom_skills.skills.execute_skills", return_value=failed), \
         patch.object(chat_api.service, "answer", return_value=reply_with_sources()) as answer:
        body = {"question": "Điều kiện tốt nghiệp là gì?", "session_id": str(uuid4()), "request_id": str(uuid4())}
        result = client.post("/v1/chat", json=body).json()
    assert not answer.called
    assert "`plan`" in result["answer"] and "chưa chạy được" in result["answer"] and "/hoi" in result["answer"]
