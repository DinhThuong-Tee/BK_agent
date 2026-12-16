"""Project chat through /v1/chat: receipts, citations, redaction and isolation between projects.

The switches and trusted handler these tests used to compare against were removed in Phase 2 of
docs/improvement_plan.md; the parity they checked is now the only path.
"""

import sys
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import chat_store
from app.core.chat import api as chat_api
from app.skill_runtime.study_projects import project_advisor
from app.db.repositories import project_store
from app.main import app
from app.core.tasks.helpers import reply


PROJECT_ID = "11111111-1111-4111-8111-111111111111"
OTHER_ID = "22222222-2222-4222-8222-222222222222"
SESSION_ID = "33333333-3333-4333-8333-333333333333"
REQUEST_ID = "44444444-4444-4444-8444-444444444444"


def no_orchestrator():
    return SimpleNamespace(agent_orchestrator_enabled=False)


def seed_projects():
    with project_store.connection() as (conn, p):
        fields = project_store.FIELDS
        for project_id, name in ((PROJECT_ID, "Giải tích"), (OTHER_ID, "Dự án khác")):
            values = (name, "Toán", "Năm 1", "Học đạo hàm", "", "", "")
            conn.execute(f"INSERT INTO study_projects(id, {', '.join(fields)}) VALUES ({', '.join([p] * 8)})",
                         (project_id, *values))
        conn.execute(f"INSERT INTO study_documents(id, project_id, filename, content) VALUES ({', '.join([p] * 4)})",
                     ("target-doc", PROJECT_ID, "target.md", "Đạo hàm là tốc độ biến thiên. Nguyễn Văn An, student@example.com, MSSV 20201234."))
        conn.execute(f"INSERT INTO study_documents(id, project_id, filename, content) VALUES ({', '.join([p] * 4)})",
                     ("other-doc", OTHER_ID, "other.md", "Đạo hàm trong dự án khác. OTHER_ONLY."))


def test_project_chat_receipt_citations_model_redaction_and_isolation(tmp_path):
    client = TestClient(app)
    question = "Giải thích đạo hàm cho Nguyễn Văn An, MSSV 20201234, student@example.com"
    payload = {"project_id": PROJECT_ID, "session_id": SESSION_ID,
               "request_id": REQUEST_ID, "question": question}
    for _ in (1,):
        model_messages = []
        events = []

        def fake_completion(**kwargs):
            model_messages.append(kwargs["messages"])
            return SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(content="Đạo hàm là tốc độ biến thiên."))])

        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fake_completion)))
        def forbidden_langfuse():
            raise AssertionError("project Q&A must not call Langfuse")

        original_bind = chat_api.project_store.bind_session
        original_claim = chat_store.claim_receipt
        original_save = chat_store.put_receipt
        original_answer = chat_api.project_advisor.answer

        def traced_bind(*args, **kwargs):
            events.append("bind")
            return original_bind(*args, **kwargs)

        def traced_claim(*args, **kwargs):
            events.append("claim")
            return original_claim(*args, **kwargs)

        def traced_save(*args, **kwargs):
            events.append("save")
            return original_save(*args, **kwargs)

        def traced_answer(*args, **kwargs):
            events.append("answer")
            return original_answer(*args, **kwargs)

        model_settings = SimpleNamespace(deepseek_api_key="fake", deepseek_base_url="https://example.invalid",
                                         intent_timeout_seconds=1, advisory_model="fake-model",
                                         advisory_fallback_models=[], advisory_timeout_seconds=1,
                                         advisory_max_tokens=4000, intent_disable_thinking=False)
        with patch.object(chat_store, "DB_PATH", tmp_path / "chat.db"), \
             patch.object(chat_store, "postgres_url", return_value=""):
            seed_projects()
            with patch.object(chat_api, "settings", no_orchestrator()), \
                 patch.object(project_advisor, "settings", model_settings), \
                 patch.object(project_advisor, "OpenAI", return_value=fake_client), \
                 patch.object(chat_api.project_store, "bind_session", side_effect=traced_bind) as bind, \
                 patch.object(chat_api.project_advisor, "answer", side_effect=traced_answer) as advisor, \
                 patch.object(chat_store, "claim_receipt", side_effect=traced_claim) as claim, \
                 patch.object(chat_store, "put_receipt", side_effect=traced_save) as save, \
                 patch.dict(sys.modules, {"langfuse": SimpleNamespace(get_client=forbidden_langfuse)}), \
                 patch("app.skill_runtime.student_qa.orchestrator.record_regulations_trace", side_effect=AssertionError("no telemetry")):
                first = client.post("/v1/chat", json=payload)
                assert first.status_code == 200, first.text
                stored = chat_store.receipt(SESSION_ID, REQUEST_ID)
                replay = client.post("/v1/chat", json=payload)
                assert replay.status_code == 200
                assert replay.json() == first.json()
                assert chat_store.receipt(SESSION_ID, REQUEST_ID) == stored
                assert first.request.method == replay.request.method == "POST"
                assert first.request.url.path == replay.request.url.path == "/v1/chat"
                assert project_store.project_for_session(SESSION_ID) == PROJECT_ID
                assert {"type": "builtin_skill", "skill_id": "study-projects"} in first.json()["actions"]
                citations = first.json()["citations"]
                assert citations and {item["source"] for item in citations} == {"target.md"}
                assert "other.md" not in {item["source"] for item in citations}
                assert bind.call_count == claim.call_count == 2
                assert advisor.call_count == save.call_count == 1
                assert events == ["bind", "claim", "answer", "save", "bind", "claim"]
                assert len(model_messages) == 1
                sent = model_messages[0][1]["content"]
                assert "Nguyễn Văn An" not in sent
                assert "student@example.com" not in sent
                assert "20201234" not in sent
                assert "OTHER_ONLY" not in sent
                assert "[tên đã che]" in sent
                assert "[email đã che]" in sent
                assert "[mã định danh đã che]" in sent


def test_hoi_and_session_conflict_come_before_project_chat():
    answered = reply("Quy chế", "done")
    answered.retrieval.linear = True
    with patch.object(chat_api, "settings", no_orchestrator()), \
         patch.object(chat_api.project_store, "bind_session") as bind, \
         patch.object(chat_api.service, "answer", return_value=answered) as regulations, \
         patch.object(chat_api, "claim_advisory_request", return_value=None), \
         patch.object(chat_api.agent, "remember_advisory"), \
         patch.object(chat_api.project_advisor, "answer", side_effect=AssertionError("/hoi comes first")) as advisor:
        response = TestClient(app).post("/v1/chat", json={
            "project_id": PROJECT_ID, "session_id": SESSION_ID,
            "request_id": REQUEST_ID, "question": "/hoi điều kiện tốt nghiệp",
        })
    assert response.status_code == 200
    assert response.json()["answer"] == "Quy chế"
    regulations.assert_called_once()
    advisor.assert_not_called()
    bind.assert_not_called()  # /hoi answers before the project route binds the session

    # «/skill …» is no longer a command (owner, 2026-12-11): in a project it is a question for the project advisor.
    with patch.object(chat_api, "settings", no_orchestrator()), \
         patch.object(chat_api.project_store, "bind_session") as bind, \
         patch.object(chat_api, "claim_advisory_request", return_value=None), \
         patch.object(chat_api.agent, "remember_advisory"), \
         patch.object(chat_api.project_advisor, "answer", return_value=reply("Dự án", "done")) as advisor:
        response = TestClient(app).post("/v1/chat", json={
            "project_id": PROJECT_ID, "session_id": SESSION_ID,
            "request_id": REQUEST_ID, "question": "/skill study-plan explain",
        })
    assert response.status_code == 200
    bind.assert_called_once_with(PROJECT_ID, SESSION_ID)
    advisor.assert_called_once()

    with patch.object(chat_api.project_store, "project_for_session", return_value=PROJECT_ID) as belonging:
        response = TestClient(app).post("/v1/chat", json={
            "session_id": SESSION_ID, "request_id": REQUEST_ID, "question": "Giải thích đạo hàm",
        })
    assert response.status_code == 409
    belonging.assert_called_with(SESSION_ID)  # also looked up for the memory (chat_api.turn_project)
