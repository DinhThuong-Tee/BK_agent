"""Free models (docs/model_settings.md): what a 429 says, waiting for the calls of the next minute, and the time a run gets."""
import json
from types import SimpleNamespace

import httpx
import openai
import pytest

from app.core.agent import runtime as agent_runtime
from app.core.models import client as routed_client
from app.core.models import ollama as ollama_setup
from app.core.models import router as model_router
from app.core.models.client import RoutedClient
from app.core.models.router import ModelFailed


def refused(text="", **headers):
    response = httpx.Response(429, text=text, headers=headers, request=httpx.Request("POST", "https://x.test"))
    return openai.RateLimitError("Error code: 429", response=response, body=None)


def gemini(metric, limit, delay="34s"):
    """The shape of Gemini's answer through its OpenAI-compatible address."""
    return refused(json.dumps([{"error": {
        "code": 429, "status": "RESOURCE_EXHAUSTED",
        "message": f"You exceeded your current quota.\n* Quota exceeded for metric: {metric}, limit: {limit}\nPlease retry in {delay}.",
        "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay}]}}]))


@pytest.mark.parametrize("error, wait, day, none", [
    (gemini("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", 5), 34, False, False),
    (gemini("GenerateRequestsPerDayPerProjectPerModel-FreeTier", 20), 34, True, False),
    (gemini("GenerateRequestsPerDayPerProjectPerModel-FreeTier", 0), None, False, True),
    (refused('{"error":{"message":"Rate limit exceeded: free-models-per-day"}}'), None, True, False),
    (refused("", **{"Retry-After": "7"}), 7, False, False),
    (refused("", **{"Retry-After": "Wed, 30 Dec 2026 00:00:00 GMT"}), None, False, False),
    (openai.RateLimitError("quota", response=httpx.Response(429, request=httpx.Request("POST", "https://x.test")), body=None), None, False, False),
])
def test_a_429_is_read_in_each_providers_words(error, wait, day, none):
    found = model_router.quota(error)
    assert (found.wait, found.day, found.none) == (wait, day, none)
    assert model_router.failure_reason(error) == found.words


def test_openrouter_names_the_moment_the_minute_ends(monkeypatch):
    monkeypatch.setattr(model_router.time, "time", lambda: 1_000.0)
    assert model_router.quota(refused("", **{"X-RateLimit-Reset": "1012000"})).wait == 12


@pytest.fixture
def ask(monkeypatch):
    """Ask a model that answers with ``outcomes`` in turn: (its calls, the seconds waited, the lines shown in the chat)."""
    monkeypatch.setattr(model_router, "dev_env_mode", lambda: False)
    model_router.save_settings(model_router._empty())
    waited, shown, calls = [], [], []
    monkeypatch.setattr(routed_client.time, "sleep", waited.append)
    monkeypatch.setattr(routed_client.progress, "report", shown.append)

    def run(*outcomes, options=None):
        left = list(outcomes)

        def create(**request):
            calls.append(request)
            outcome = left.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=outcome), finish_reason="stop")])

        model_router.add_model("llm", "Gemini", "gemini-helium", "https://a.test/v1", None, {"wait_for_quota": True} if options is None else options)
        monkeypatch.setattr(routed_client, "_client", lambda item, key: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
        return RoutedClient("agent").create(messages=[]).choices[0].message.content

    return SimpleNamespace(run=run, waited=waited, shown=shown, calls=calls)


def test_a_free_model_waits_for_the_next_minute_and_says_so(ask):
    assert ask.run(gemini("PerMinute", 5, "34s"), "ok") == "ok"
    assert sum(ask.waited) == 35 and len(ask.calls) == 2
    assert ask.shown == ["Chờ lượt miễn phí của Gemini, khoảng 35 giây"]


@pytest.mark.parametrize("error", [gemini("PerDay", 20), gemini("PerMinute", 0), gemini("PerMinute", 5, "300s")])
def test_a_wait_that_would_not_help_ends_the_turn_at_once(ask, error):
    with pytest.raises(ModelFailed):
        ask.run(error, "ok")
    assert ask.waited == [] and len(ask.calls) == 1


def test_a_paid_model_keeps_the_short_wait(ask):
    with pytest.raises(ModelFailed):
        ask.run(refused("", **{"Retry-After": "30"}), "ok", options={})
    assert ask.waited == []


def test_stop_ends_a_long_wait_at_once(ask, monkeypatch):
    def pressed():
        if len(ask.waited) == 3:
            raise routed_client.progress.Stopped()

    monkeypatch.setattr(routed_client.progress, "checkpoint", pressed)
    with pytest.raises(routed_client.progress.Stopped):
        ask.run(gemini("PerMinute", 5), "ok")
    assert sum(ask.waited) == 3 and len(ask.calls) == 1


def test_a_run_on_a_free_model_gets_the_time_its_waits_take(ask):
    seconds = agent_runtime.settings.agent_max_seconds
    assert agent_runtime.limits()[1] == seconds  # no model yet
    own = model_router.add_model("llm", "Ollama", "qwen2.5:7b", model_router.OLLAMA_BASE)
    free = model_router.add_model("llm", "Gemini", "gemini-helium", "https://a.test/v1", None, {"wait_for_quota": True})
    paid = model_router.add_model("llm", "DeepSeek", "deepseek-flash", "https://b.test/v1")
    for model, expected in ((own, agent_runtime.LOCAL_RUN_SECONDS), (free, agent_runtime.QUOTA_RUN_SECONDS), (paid, seconds)):
        model_router.set_default(model.id)
        assert agent_runtime.limits()[1] == expected


def test_the_settings_page_models_do_not_change_the_developers_mode(ask, monkeypatch):
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", model_router.OLLAMA_BASE)
    monkeypatch.setattr(model_router, "dev_env_mode", lambda: True)
    assert agent_runtime.limits()[1] == agent_runtime.settings.agent_max_seconds


def test_a_model_on_this_computer_is_waited_for_and_keeps_the_whole_prompt(ask, monkeypatch):
    def timeout(model_id="qwen2.5:7b", base=model_router.OLLAMA_BASE, options=None):
        item = model_router.Model(id="x", type="llm", name="", model_id=model_id, base_url=base, options=options or {})
        return routed_client.apply_options(item, {"timeout": 20})["timeout"]

    assert timeout() == routed_client.LOCAL_TIMEOUT
    assert timeout(options={"timeout_seconds": 45}) == 45
    assert timeout("gpt-oss:120b-cloud") == timeout(base="https://a.test/v1") == 20
    monkeypatch.delenv("OLLAMA_CONTEXT_LENGTH", raising=False)
    assert int(ollama_setup.launch_env()["OLLAMA_CONTEXT_LENGTH"]) == ollama_setup.CONTEXT_TOKENS
