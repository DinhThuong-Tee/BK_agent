"""Skills review 2026-11-25 on the engine and user skills (docs/REVIEW-SKILLS.md #16–#18, #61, #66)."""
import io
import json
import zipfile
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
import yaml
from fastapi.testclient import TestClient

from app.core.tasks import intents as task_intents
from app.core.tasks.intent_schema import Intent
from app.main import app
from app.skill_runtime.custom_skills import skill_router
from app.skill_runtime.custom_skills.skill_package import SkillManifest


def package(main="SKILL.md", **manifest):
    data = {"id": "exam-plan", "version": "1.0.0", "name": "Ôn thi", "description": "Lập kế hoạch ôn thi.",
            "capabilities": ["advisory"], "references": [{"path": "context/a.md", "when": ["ôn"]}], **manifest}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("skill.yaml", yaml.safe_dump(data, allow_unicode=True))
        archive.writestr(main, "Hướng dẫn.")
        archive.writestr("context/a.md", "Tham chiếu.")
    return buffer.getvalue()


def test_a_skill_md_package_with_references_publishes():  # #16
    with TestClient(app) as client:
        uploaded = client.post("/v1/skills", content=package(), headers={"Content-Type": "application/zip"})
        assert uploaded.status_code == 201, uploaded.text
        published = client.post("/v1/skills/exam-plan/versions/1.0.0/publish", json={})
        assert published.status_code == 200, published.text


def test_requires_confirmation_is_refused():  # #61
    with pytest.raises(ValueError, match="requires_confirmation"):
        SkillManifest(id="exam-plan", version="1.0.0", name="x", description="x", capabilities=["advisory"],
                      requires_confirmation=True)


CATALOG = [{"id": "study-plan", "name": "Lập kế hoạch học tập", "description": "Lập kế hoạch học theo mục tiêu, thời hạn và thời gian rảnh.",
            "activation": ["Lập kế hoạch học tập hoặc ôn thi theo mục tiêu và thời hạn."]}]


@pytest.mark.parametrize("question", ["Học phí học lại bao nhiêu?", "Thời hạn nộp đơn bảo lưu là khi nào?",
                                      "Mục 3 quy định điều kiện tốt nghiệp thế nào?"])
def test_common_school_words_do_not_wake_the_skill_router(question):  # #17
    assert skill_router.plausible_skills(question, CATALOG) == []


@pytest.mark.parametrize("question", ["Lập kế hoạch ôn thi giúp mình", "Tạo lộ trình ôn Giải tích"])
def test_skill_requests_still_reach_the_router(question):
    assert skill_router.plausible_skills(question, CATALOG) == CATALOG


def test_ok_in_a_project_without_a_draft_goes_to_the_advisor():  # #18
    from app.core.chat import api as chat_api
    from app.schemas import ChatResponse, RetrievalMode, RetrievalStatus
    answer = ChatResponse(answer="Tiếp nhé.", citations=[], generated_by="project-advisor",
                          retrieval=RetrievalStatus(linear=False, graph=False, selected_mode=RetrievalMode.LINEAR, selection_reason=""))
    with TestClient(app) as client, patch.object(task_intents, "semantic_extract", side_effect=AssertionError("no model")), \
            patch.object(chat_api.project_advisor, "answer", return_value=answer) as advisor:
        project = client.post("/v1/projects", json={"name": "Đồ án"}).json()
        body = {"question": "ok", "session_id": str(uuid4()), "request_id": str(uuid4()), "project_id": project["id"]}
        result = client.post("/v1/chat", json=body).json()
    assert advisor.called and result["answer"] == "Tiếp nhé."


def test_a_json_the_schema_rejects_is_retried_with_what_was_wrong(monkeypatch):  # #66
    calls = []

    def create(**kwargs):
        calls.append(kwargs["messages"])
        content = '{"action": "no_such_action"}' if len(calls) == 1 else '{"action": "advisory"}'
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=content))])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(task_intents.llm, "make_client", lambda *args, **kwargs: client)
    intent = task_intents.semantic_extract("Học phí bao nhiêu?", {}, datetime.now(timezone.utc))
    assert isinstance(intent, Intent) and intent.action == "advisory"
    assert len(calls) == 2 and len(calls[1]) == 4
    assert calls[1][2]["content"] == '{"action": "no_such_action"}' and "không hợp lệ" in calls[1][3]["content"]
