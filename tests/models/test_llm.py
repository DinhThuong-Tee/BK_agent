"""app.core.models.llm: one way to build model clients and walk fallback models (Phase 3 of docs/lich_su/improvement_plan.md)."""
from types import SimpleNamespace

import pytest

from app.core.models import llm

CONFIG = SimpleNamespace(
    intent_api_key="ik", intent_base_url="https://intent.example", intent_timeout_seconds=20,
    deepseek_api_key="ak", deepseek_base_url="https://advisory.example", advisory_timeout_seconds=60,
    advisory_model="deepseek-main", advisory_fallback_models=["qwen-backup", "deepseek-main"],
    intent_disable_thinking=True,
)


def recorder():
    made = []
    return made, lambda **kwargs: made.append(kwargs) or SimpleNamespace(**kwargs)


@pytest.mark.parametrize("kind, key, base, timeout", [
    ("intent", "ik", "https://intent.example", 20), ("advisory", "ak", "https://advisory.example", 60)])
def test_client_settings_per_endpoint(kind, key, base, timeout):
    made, factory = recorder()
    llm.make_client(kind, config=CONFIG, factory=factory)
    assert made == [{"api_key": key, "base_url": base, "timeout": timeout, "max_retries": 0}]
    llm.make_client(kind, config=CONFIG, timeout=5, factory=factory)
    assert made[-1]["timeout"] == 5


def test_vision_client_reads_its_own_environment(monkeypatch):
    monkeypatch.setenv("VISION_API_KEY", "vk")
    monkeypatch.setenv("VISION_BASE_URL", "https://vision.example")
    made, factory = recorder()
    llm.make_client("vision", factory=factory)
    assert made == [{"api_key": "vk", "base_url": "https://vision.example", "timeout": 30, "max_retries": 0}]


def test_thinking_is_disabled_only_for_deepseek_when_configured():
    assert llm.thinking_options("reseller/deepseek-flash", CONFIG) == {"extra_body": {"thinking": {"type": "disabled"}}}
    assert llm.thinking_options("qwen-backup", CONFIG) == {}
    assert llm.thinking_options("deepseek-main", SimpleNamespace(intent_disable_thinking=False)) == {}


def test_advisory_models_are_deduplicated_in_order():
    assert llm.advisory_models(CONFIG) == ["deepseek-main", "qwen-backup"]


def test_first_answer_skips_errors_and_empty_text():
    replies = {"a": RuntimeError("down"), "b": "  ", "c": "Trả lời"}
    seen, errors = [], []

    def create(**kwargs):
        seen.append(kwargs)
        reply = replies[kwargs["model"]]
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    assert llm.first_answer(client, ["a", "b", "c"], config=CONFIG, on_error=lambda m, e: errors.append(m),
                            temperature=0.2) == ("Trả lời", "c")
    assert [call["model"] for call in seen] == ["a", "b", "c"] and errors == ["a"]
    assert all(call["temperature"] == 0.2 for call in seen)
    replies["c"] = ""
    assert llm.first_answer(client, ["b", "c"], config=CONFIG) == (None, "EmptyResponse")


def test_real_clients_are_reused_per_endpoint_and_replaced_factories_are_not():
    """2.3: one HTTPS connection pool per endpoint instead of a new client (and TLS handshake) per call."""
    from types import SimpleNamespace
    from app.core.models import llm
    config = SimpleNamespace(deepseek_api_key="k-test", deepseek_base_url="https://api.example/v1", advisory_timeout_seconds=60,
                             intent_api_key="k-test", intent_base_url="https://intent.example/v1", intent_timeout_seconds=20)
    first = llm.make_client("advisory", config=config)
    assert llm.make_client("advisory", config=config) is first
    assert llm.make_client("advisory", config=config, timeout=5) is not first   # another timeout, another client
    assert llm.make_client("intent", config=config) is not first
    made = []
    fake = lambda **kwargs: made.append(kwargs) or object()  # noqa: E731
    assert llm.make_client("advisory", config=config, factory=fake) is not llm.make_client("advisory", config=config, factory=fake)
    assert len(made) == 2


def test_client_cache_does_not_grow_with_each_timeout(monkeypatch):
    """F059: the agent loop passes its remaining seconds; each float used to add a cached client."""
    from types import SimpleNamespace
    from app.core.models import llm
    monkeypatch.setattr(llm, "_clients", {})
    config = SimpleNamespace(intent_api_key="k-test", intent_base_url="https://intent.example/v1", intent_timeout_seconds=20)
    base = llm.make_client("intent", config=config)
    copies = [llm.make_client("intent", config=config, timeout=90 - step * 0.37) for step in range(20)]
    assert len(llm._clients) == 1
    assert copies[3].timeout == 90 - 3 * 0.37 and base.timeout == 20
