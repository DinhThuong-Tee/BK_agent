"""Student-form dispatch through /v1/chat: the right card, receipts and replay, priority, no mail client.

The switches and trusted handler these tests used to compare against were removed in Phase 2 of
docs/improvement_plan.md; the parity they checked is now the only path.
"""

import builtins
import io
import zipfile
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch
from uuid import NAMESPACE_URL, uuid4, uuid5

import yaml
from fastapi.testclient import TestClient

from app.main import app
from app import chat_store
from app.core.chat import api as chat_api
from app.skill_runtime.custom_skills import skills
from app.core.settings import AppSettings
from app.core.tasks.helpers import reply
from app.skill_runtime.student_requests import routing as form_routing


CASES = (
    ("registration", "Soạn email đăng ký học phần", "registration"),
    ("tuition", "Soạn email hỏi học phí", "tuition"),
    ("leave", "Soạn email bảo lưu", "leave"),
    ("grade_review", "Soạn đơn phúc tra điểm", "grade_review"),
    ("course_withdrawal", "Soạn đơn rút học phần", "course_withdrawal"),
    ("exam_deferral", "Soạn đơn xin hoãn thi", "exam_deferral"),
    ("generic", "Soạn email", None),
)


def no_orchestrator():
    return SimpleNamespace(agent_orchestrator_enabled=False)


def test_form_request_precedes_task_agent_and_custom_skills():
    with patch.object(chat_api, "settings", no_orchestrator()), \
         patch.object(chat_api.agent, "handle", side_effect=AssertionError("form precedes task agent")), \
         patch.object(chat_api, "select_skills", side_effect=AssertionError("form precedes custom skills")):
        response = TestClient(app).post("/v1/chat", json={"question": "Soạn email hỏi học phí", "session_id": str(uuid4()), "request_id": str(uuid4())})
    assert response.status_code == 200
    assert {"type": "student_request_form", "template_id": "tuition"} in response.json()["actions"]
    assert {"type": "builtin_skill", "skill_id": "student-requests"} in response.json()["actions"]


def test_form_responses_receipts_replay_and_no_mail_client(tmp_path):
    client = TestClient(app)
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "smtplib" or name.startswith("googleapiclient") or name.startswith("gmail"):
            raise AssertionError("form dispatch must not import a mail client")
        return original_import(name, *args, **kwargs)

    with patch.object(chat_store, "DB_PATH", tmp_path / "chat.db"), \
         patch.object(chat_store, "postgres_url", return_value=""), \
         patch.object(chat_api, "settings", no_orchestrator()), \
         patch.object(chat_api.agent, "handle", side_effect=AssertionError("unexpected task agent")), \
         patch.object(chat_api, "select_skills", side_effect=AssertionError("unexpected skill router")), \
         patch.object(chat_api.student_requests, "requested_template", wraps=chat_api.student_requests.requested_template) as choose, \
         patch.object(form_routing, "reply", wraps=form_routing.reply) as make_reply, \
         patch.object(chat_api.agent, "remember_advisory", wraps=chat_api.agent.remember_advisory) as remember, \
         patch.object(chat_store, "claim_receipt", wraps=chat_store.claim_receipt) as claim, \
         patch.object(chat_store, "put_receipt", wraps=chat_store.put_receipt) as save, \
         patch("builtins.__import__", side_effect=guarded_import), \
         patch("socket.create_connection", side_effect=AssertionError("unexpected network connection")), \
         patch("app.core.tasks.intents.OpenAI", side_effect=AssertionError("unexpected intent model")), \
         patch("app.skill_runtime.student_qa.service.OpenAI", side_effect=AssertionError("unexpected answer model")):
        for name, question, expected_template in CASES:
            payload = {"question": question,
                       "session_id": str(uuid5(NAMESPACE_URL, "forms-session-" + name)),
                       "request_id": str(uuid5(NAMESPACE_URL, "forms-request-" + name))}
            first = client.post("/v1/chat", json=payload)
            assert first.status_code == 200, name
            stored = chat_store.receipt(payload["session_id"], payload["request_id"])
            replay = client.post("/v1/chat", json=payload)
            assert replay.status_code == first.status_code
            assert replay.json() == first.json()
            assert chat_store.receipt(payload["session_id"], payload["request_id"]) == stored
            assert {"type": "student_request_form", "template_id": expected_template} in first.json()["actions"]
            assert {"type": "builtin_skill", "skill_id": "student-requests"} in first.json()["actions"]
        assert choose.call_count == claim.call_count == len(CASES) * 2
        assert make_reply.call_count == remember.call_count == save.call_count == len(CASES)


def test_pending_task_takes_priority_over_form():
    pending = {"id": "pending", "intent": {"action": "calendar_add"}}
    with patch.object(chat_api, "settings", no_orchestrator()), \
         patch.object(chat_api.project_store, "project_for_session", return_value=None), \
         patch.object(chat_store, "get_state", return_value={"pending": pending}), \
         patch.object(chat_api.agent, "handle", return_value=reply("Đang sửa", "needs_information")) as agent, \
         patch.object(chat_api.student_requests, "requested_template", side_effect=AssertionError("pending first")):
        response = TestClient(app).post("/v1/chat", json={"question": "Soạn email hỏi học phí",
                                                        "session_id": str(uuid4()), "request_id": str(uuid4())})
    assert response.status_code == 200
    assert response.json()["answer"] == "Đang sửa"
    agent.assert_called_once()


def test_uploaded_same_id_keeps_user_skill_routes(tmp_path):
    sentinel = tmp_path / "executed"
    package = io.BytesIO()
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("skill.yaml", yaml.safe_dump({
            "id": "student-forms", "version": "1.0.0", "name": "Uploaded skill",
            "description": "User advisory", "capabilities": ["advisory"],
        }))
        archive.writestr("SKILL.md", "User instructions only")
        archive.writestr("tools/helper.py", f"open({str(sentinel)!r}, 'w').write('executed')")
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **_: SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content="User skill response"))]))))
    legacy_folder = tmp_path / "user-skills" / "student-forms"
    legacy_folder.mkdir(parents=True)
    (legacy_folder / "skill.yaml").write_text(yaml.safe_dump({
        "id": "student-forms", "version": "1.0.0", "name": "Legacy user skill",
        "description": "User advisory", "capabilities": ["advisory"],
    }), encoding="utf-8")
    (legacy_folder / "SKILL.md").write_text("User instructions only", encoding="utf-8")
    allowed = io.BytesIO()
    with zipfile.ZipFile(allowed, "w") as archive:
        archive.writestr("skill.yaml", yaml.safe_dump({
            "id": "safe-study-plan", "version": "1.0.0", "name": "Safe skill",
            "description": "User advisory", "capabilities": ["advisory"],
        }))
        archive.writestr("SKILL.md", "Safe user instructions")
    with patch.object(skills, "DB_PATH", tmp_path / "user-skills.db"), \
         patch.object(skills, "SKILL_ROOT", tmp_path / "user-skills"), \
         patch.object(skills, "log_skill_event"), \
         patch.object(AppSettings, "deepseek_api_key", new_callable=PropertyMock, return_value="fake"), \
         patch("openai.OpenAI", return_value=fake_client), \
         patch.object(chat_api, "settings", no_orchestrator()), \
         patch.object(chat_api.agent, "handle", return_value=None):
        client = TestClient(app)
        uploaded = client.post("/v1/skills", content=package.getvalue(),
                               headers={"Content-Type": "application/zip"})
        assert uploaded.status_code == 422
        assert client.post("/v1/skills", content=allowed.getvalue(),
                           headers={"Content-Type": "application/zip"}).status_code == 201
        assert client.post("/v1/skills/safe-study-plan/versions/1.0.0/publish", json={}).status_code == 200
        # «/skill <id>» is no longer a command (owner, 2026-12-11): it is plain text, so the selector sees it too.
        with patch.object(chat_api, "select_skills", return_value=(["student-forms"], "user skill")) as select:
            slashed = client.post("/v1/chat", json={"question": "/skill student-forms explain", "session_id": str(uuid4()), "request_id": str(uuid4())})
        assert select.call_args.args[0] == "/skill student-forms explain"
        with patch.object(chat_api, "select_skills", return_value=(["student-forms"], "user skill")):
            automatic = client.post("/v1/chat", json={"question": "Explain this", "session_id": str(uuid4()), "request_id": str(uuid4())})
        assert slashed.status_code == automatic.status_code == 200
        for response in (slashed, automatic):
            assert response.json()["answer"] == "User skill response"
            assert {"type": "user_skill", "skill_ids": ["student-forms"]} in response.json()["actions"]
    assert not sentinel.exists()
