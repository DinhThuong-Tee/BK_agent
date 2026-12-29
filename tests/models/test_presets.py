"""The provider cards (app/core/models/presets.py, docs/model_settings.md «Thêm nhanh»): the key is tried, then saved with a
model that answers. The provider is a stand-in; nothing leaves the machine."""
import json
from unittest.mock import patch

import httpx
import openai
import pytest

from app.core.models import client as routed_client
from app.core.models import presets
from app.core.models import router as model_router

GEMINI, DEEPSEEK, OPENROUTER = (presets.get(name) for name in ("gemini", "deepseek", "openrouter"))
KEY = "test-key-12345678"


@pytest.fixture(autouse=True)
def store(tmp_path):
    with patch.object(model_router, "SETTINGS_FILE", tmp_path / "model-settings.json"), \
         patch.object(model_router, "KEYS_FILE", tmp_path / "model-keys.bin"), \
         patch.dict("os.environ", {"MODEL_SOURCE": "settings"}):
        yield tmp_path


def refusal(status, body=None, **headers):
    response = httpx.Response(status, json=body or {"error": {"message": "no"}}, headers=headers, request=httpx.Request("POST", "https://x.example"))
    kind = {401: openai.AuthenticationError, 404: openai.NotFoundError, 429: openai.RateLimitError}.get(status, openai.APIStatusError)
    return kind("no", response=response, body=None)


class Provider:
    """Answers like a provider: ``models`` it lists, and per model id an error to raise (missing: it answers)."""

    def __init__(self, models=(), errors=None):
        self.models, self.errors, self.tried = list(models), errors or {}, []

    def ask(self, item, key, messages, timeout=30.0):
        assert key == KEY
        self.tried.append(item.model_id)
        if item.model_id in self.errors:
            raise self.errors[item.model_id]

    def connect(self, preset):
        with patch.object(routed_client, "test_endpoint", lambda *args, **kwargs: {"ok": True, "models": self.models}), \
             patch.object(routed_client, "ask", self.ask):
            return presets.connect(preset, KEY)


def test_the_first_model_that_answers_becomes_the_default():
    provider = Provider(GEMINI.models, {GEMINI.models[0]: refusal(404)})
    item, problem = provider.connect(GEMINI)
    assert (item.model_id, problem) == (GEMINI.models[1], "")
    assert provider.tried == list(GEMINI.models[:2])
    assert model_router.load_settings()["default"] == item.id
    assert model_router.key_for(item) == KEY
    assert item.options["wait_for_quota"] is True


def test_only_models_the_provider_lists_are_tried_and_none_listed_means_all():
    listed = Provider(["something-else", OPENROUTER.models[2]])
    assert listed.connect(OPENROUTER)[0].model_id == OPENROUTER.models[2]
    assert listed.tried == [OPENROUTER.models[2]]
    silent = Provider()  # the list could not be read: the models are tried one by one
    assert silent.connect(DEEPSEEK)[0].model_id == DEEPSEEK.models[0]


def test_the_whole_list_is_read():
    """OpenRouter lists over 300 models: a cut list lost the ones named late in the alphabet."""
    names = [f"a/model-{number:03}" for number in range(400)] + ["z-ai/glm-5.3:free"]
    answer = httpx.Response(200, json={"data": [{"id": name} for name in names]}, request=httpx.Request("GET", "https://x.example"))
    with patch("httpx.get", return_value=answer):
        assert len(routed_client.test_endpoint(OPENROUTER.base_url, KEY)["models"]) == 300
        assert routed_client.test_endpoint(OPENROUTER.base_url, KEY, most=None)["models"][-1] == "z-ai/glm-5.3:free"


@pytest.mark.parametrize("error, told", [
    (refusal(429, {"error": {"message": "Quota exceeded for metric generate_requests_per_day, limit: 20"}}), "hết lượt gọi của hôm nay"),
    (refusal(402), "nạp tiền"),
])
def test_a_right_key_that_cannot_answer_yet_is_kept_and_says_why(error, told):
    item, problem = Provider(errors={DEEPSEEK.models[0]: error}).connect(DEEPSEEK)
    assert item.model_id == DEEPSEEK.models[0]
    assert problem.startswith("Key đúng") and told in problem
    assert model_router.key_for(item) == KEY


def test_a_model_without_free_calls_for_this_key_is_passed_over():
    none = refusal(429, {"error": {"message": "Quota exceeded, limit: 0, model: gemini-helium"}})
    assert Provider(errors={GEMINI.models[0]: none}).connect(GEMINI)[0].model_id == GEMINI.models[1]


@pytest.mark.parametrize("error, told", [
    (refusal(401), "không nhận key này"),
    (openai.APIConnectionError(request=httpx.Request("POST", "https://x.example")), "Kiểm tra mạng"),
])
def test_a_key_that_cannot_be_used_is_not_saved(error, told):
    with pytest.raises(ValueError, match=told):
        Provider(errors={DEEPSEEK.models[0]: error}).connect(DEEPSEEK)
    assert presets.saved(DEEPSEEK) is None


def test_no_known_model_left_sends_to_the_settings():
    gone = Provider(errors={name: refusal(404) for name in DEEPSEEK.models})
    with pytest.raises(ValueError, match="Thêm model"):
        gone.connect(DEEPSEEK)


def test_a_model_the_student_chose_for_that_provider_stays_while_it_answers():
    own = model_router.add_model("llm", "Của tôi", "deepseek-v4-pro", DEEPSEEK.base_url, "old-key-12345678", {"temperature": 0.5})
    item, _ = Provider().connect(DEEPSEEK)
    assert (item.id, item.model_id, item.name) == (own.id, "deepseek-v4-pro", "Của tôi")
    assert item.options == {"temperature": 0.5}
    assert model_router.key_for(item) == KEY
    assert len([model for model in model_router.models() if model.base_url == DEEPSEEK.base_url]) == 1


def test_the_short_question_carries_the_models_own_options():
    """A model that thinks needs room for it; the answer is not read."""
    sent = {}

    class Completions:
        def create(self, **request):
            sent.update(request)

    client = type("Client", (), {"chat": type("Chat", (), {"completions": Completions()})()})()
    item = model_router.Model(id="gemini", type="llm", name="Gemini", model_id="gemini-helium", base_url=GEMINI.base_url, options=GEMINI.options)
    with patch.object(routed_client, "_client", lambda *args: client):
        routed_client.ask(item, KEY, presets.HELLO)
    assert (sent["model"], sent["max_tokens"], sent["reasoning_effort"]) == ("gemini-helium", 8000, "low")
    assert "wait_for_quota" not in json.dumps(sent, default=str)


def test_each_card_says_what_it_costs_where_the_text_goes_and_links_to_the_providers_pages():
    assert [preset.id for preset in presets.PRESETS].count(presets.RECOMMENDED) == 1
    for preset in presets.PRESETS:
        assert preset.price and preset.limits and preset.privacy and len(preset.steps) >= 2
        assert all(url.startswith("https://") for url in (preset.base_url, preset.key_url, *(url for _, url in preset.links)))
