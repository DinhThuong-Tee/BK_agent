"""Regulations Q&A through /v1/chat: citations, receipts and replay; uploaded skills cannot take its ID.

The switches and trusted handler these tests used to compare against were removed in Phase 2 of
docs/improvement_plan.md; the parity they checked is now the only path.
"""

import io
import json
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
from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings, ROOT
from scripts.eval_regulations import load_cases


def no_orchestrator():
    return SimpleNamespace(agent_orchestrator_enabled=False)


def test_74_old_cases_match_response_citations_receipts_and_replay(tmp_path):
    previous = json.loads((ROOT / "evals/regulations/model_full_74.json").read_text(encoding="utf-8"))
    old_ids = {row["id"] for row in previous["cases"]}
    cases = [case for case in load_cases(ROOT / "evals/regulations/real.jsonl") if case["id"] in old_ids]
    assert len(old_ids) == len(cases) == 74
    service = StudentAdvisoryService(AppSettings(
        root=ROOT, input_dir=ROOT / "input", output_dir=ROOT / "output",
        graph_enabled=False, embedding_hybrid_enabled=False,
        linear_top_k=6,
    ))
    client = TestClient(app)
    with patch.object(chat_store, "DB_PATH", tmp_path / "chat.db"), \
         patch.object(chat_store, "postgres_url", return_value=""), \
         patch.object(chat_api, "settings", no_orchestrator()), \
         patch.object(chat_api, "service", service), \
         patch.object(chat_api.agent, "handle", return_value=None), \
         patch.object(chat_api, "keyword_routes", return_value=()), \
         patch.object(chat_api.student_requests, "requested_template", return_value=None), \
         patch.object(chat_api, "select_skills", return_value=([], "test")), \
         patch.object(service, "_generate", side_effect=lambda question, context, previous=None: ("Fake: " + question, "fake")) as generate, \
         patch.object(service, "answer", wraps=service.answer) as answer, \
         patch.object(chat_store, "claim_receipt", wraps=chat_store.claim_receipt) as claim, \
         patch.object(chat_store, "put_receipt", wraps=chat_store.put_receipt) as save:
        for case in cases:
            payload = {
                "question": case["question"], "mode": "linear",
                "session_id": str(uuid5(NAMESPACE_URL, "d1-session-" + case["id"])),
                "request_id": str(uuid5(NAMESPACE_URL, "d1-request-" + case["id"])),
            }
            first = client.post("/v1/chat", json=payload)
            assert first.status_code == 200, case["id"]
            stored = chat_store.receipt(payload["session_id"], payload["request_id"])
            replay = client.post("/v1/chat", json=payload)
            assert replay.status_code == first.status_code
            assert replay.json() == first.json()
            assert chat_store.receipt(payload["session_id"], payload["request_id"]) == stored
            assert {"type": "builtin_skill", "skill_id": "student-qa"} in first.json()["actions"]
            assert first.json()["citations"], case["id"]
        assert generate.call_count == answer.call_count == 74
        assert claim.call_count == 148
        assert save.call_count == 74


def test_uploaded_same_id_stays_on_user_skill_routes(tmp_path):
    sentinel = tmp_path / "executed"
    package = io.BytesIO()
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("skill.yaml", yaml.safe_dump({
            "id": "regulations-qa", "version": "1.0.0", "name": "Uploaded skill",
            "description": "User advisory", "capabilities": ["advisory"],
        }))
        archive.writestr("SKILL.md", "User instructions only")
        archive.writestr("tools/helper.py", f"open({str(sentinel)!r}, 'w').write('executed')")
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **_: SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content="User skill response"))]))))
    legacy_folder = tmp_path / "user-skills" / "regulations-qa"
    legacy_folder.mkdir(parents=True)
    (legacy_folder / "skill.yaml").write_text(yaml.safe_dump({
        "id": "regulations-qa", "version": "1.0.0", "name": "Legacy user skill",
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
         patch.object(chat_api.agent, "handle", return_value=None), \
         patch.object(chat_api, "keyword_routes", return_value=()), \
         patch.object(chat_api.student_requests, "requested_template", return_value=None), \
         patch.object(chat_api.service, "answer", side_effect=AssertionError("built-in Q&A must not run")):
        client = TestClient(app)
        uploaded = client.post("/v1/skills", content=package.getvalue(),
                               headers={"Content-Type": "application/zip"})
        assert uploaded.status_code == 422
        assert client.post("/v1/skills", content=allowed.getvalue(),
                           headers={"Content-Type": "application/zip"}).status_code == 201
        assert client.post("/v1/skills/safe-study-plan/versions/1.0.0/publish", json={}).status_code == 200
        # «/skill <id>» is no longer a command (owner, 2026-12-11): it is plain text, so the selector sees it too.
        with patch.object(chat_api, "select_skills", return_value=(["regulations-qa"], "user skill")) as select:
            slashed = client.post("/v1/chat", json={"question": "/skill regulations-qa explain", "session_id": str(uuid4()), "request_id": str(uuid4())})
        assert select.call_args.args[0] == "/skill regulations-qa explain"
        with patch.object(chat_api, "select_skills", return_value=(["regulations-qa"], "user skill")):
            automatic = client.post("/v1/chat", json={"question": "Explain this", "session_id": str(uuid4()), "request_id": str(uuid4())})
        assert slashed.status_code == automatic.status_code == 200
        for response in (slashed, automatic):
            assert response.json()["answer"] == "User skill response"
            assert {"type": "user_skill", "skill_ids": ["regulations-qa"]} in response.json()["actions"]
    assert not sentinel.exists()
