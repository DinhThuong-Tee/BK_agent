"""GET/POST /v1/models/presets: the key goes in once and only its last characters come back."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.models import presets
from app.core.models import router as model_router
from app.main import app

LOCAL = {"Origin": "http://127.0.0.1:8000"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(model_router, "dev_env_mode", lambda: False)
    model_router.save_settings(model_router._empty())
    return TestClient(app)


def test_a_key_is_saved_and_never_read_back(client):
    def connect(preset, key):
        assert key == "test-key-12345678"  # the spaces of a paste are gone
        return presets._keep(preset, preset.models[0], key), ""

    before = client.get("/v1/models/presets").json()
    assert [(card["id"], card["key_hint"], card["in_use"]) for card in before] == [(preset.id, None, False) for preset in presets.PRESETS]
    with patch.object(presets, "connect", connect):
        answer = client.post("/v1/models/presets/deepseek", json={"api_key": " test-key-12345678 "}, headers=LOCAL)
    assert answer.json()["ready"] is True and "là model mặc định" in answer.json()["message"]
    after = client.get("/v1/models/presets")
    card = next(card for card in after.json() if card["id"] == "deepseek")
    assert (card["key_hint"], card["in_use"]) == ("…5678", True)
    assert "test-key" not in answer.text + after.text + client.get("/v1/models/settings").text


def test_a_problem_is_told_in_words(client):
    with patch.object(presets, "connect", side_effect=ValueError("Gemini không nhận key này: API key bị từ chối (401).")):
        refused = client.post("/v1/models/presets/gemini", json={"api_key": "test-key-12345678"}, headers=LOCAL)
    assert (refused.status_code, refused.json()["detail"]) == (422, "Gemini không nhận key này: API key bị từ chối (401).")
    assert client.post("/v1/models/presets/nowhere", json={"api_key": "test-key-12345678"}, headers=LOCAL).status_code == 404
    assert client.post("/v1/models/presets/gemini", json={"api_key": "test-key-12345678"}, headers={"Origin": "http://evil.example"}).status_code == 403


def test_the_openrouter_alias_of_the_latest_model_can_be_added_by_hand(client):
    added = client.post("/v1/models/items", json={"model_id": "~z-ai/glm-latest:free", "base_url": "https://openrouter.ai/api/v1"}, headers=LOCAL)
    assert added.status_code == 200


def test_the_settings_page_learns_what_this_computer_can_run(client):
    told = client.get("/v1/models/settings").json()["ollama"]["machine"]
    assert told["level"] in ("good", "slow", "no") and told["why"]
