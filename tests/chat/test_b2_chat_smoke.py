"""Exercise chat receipt storage with a temporary DB and a fake answer model."""

from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app import chat_store
from app.core.chat import api as chat_api
from app.main import app


def test_chat_uses_temporary_storage_and_fake_model(tmp_path):
    db_path = tmp_path / "chat.db"
    payload = {
        "question": "Điều kiện xét tốt nghiệp là gì?",
        "mode": "linear",
        "session_id": str(uuid4()),
        "request_id": str(uuid4()),
    }
    with patch.object(chat_store, "DB_PATH", db_path), \
         patch.object(chat_store, "postgres_url", return_value=""), \
         patch.object(chat_api.agent, "handle", return_value=None), \
         patch.object(chat_api, "select_skills", return_value=([], "smoke")), \
         patch.object(chat_api, "settings", SimpleNamespace(agent_orchestrator_enabled=False)), \
         patch.object(chat_api.service, "_generate", return_value=("Câu trả lời thử.", "fake")),          patch.object(chat_api.service.graph, "enabled", False):
        response = TestClient(app).post("/v1/chat", json=payload)
    assert response.status_code == 200
    assert response.json()["answer"] == "Câu trả lời thử."
    assert db_path.exists()
