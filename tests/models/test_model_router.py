"""The «Cài đặt model» page (owner, 2026-11-30; docs/model_settings.md): models by type, a default model, a model per
task, advanced options, the conversion of the version-1 file, Ollama as the built-in default, the API and /model."""
from __future__ import annotations

import json
from types import SimpleNamespace
from uuid import uuid4

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from app import chat_store
from app.core import local_secrets
from app.core.models import llm
from app.core.models import router as model_router
from app.core.models import ollama as ollama_setup
from app.core.models.client import RoutedClient
from app.core.models import client as routed_client
from app.core.models.router import ModelFailed
from app.main import app
from app.schemas import ChatRequest

HEADERS = {"Origin": "http://127.0.0.1:8000"}


@pytest.fixture
def on(monkeypatch):
    """The app as students run it (no MODEL_SOURCE=env)."""
    monkeypatch.setattr(model_router, "dev_env_mode", lambda: False)
    model_router.save_settings(model_router._empty())


class Fake:
    """An endpoint: each call pops the next outcome (an exception to raise or a text to answer)."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.calls.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=outcome), finish_reason="stop")])


def rate_limited():
    response = httpx.Response(429, request=httpx.Request("POST", "https://x.test"))
    return openai.RateLimitError("quota", response=response, body=None)


def add(type="llm", model_id="m1", base="https://a.test/v1", **extra):
    return model_router.add_model(type, extra.pop("name", model_id), model_id, base, extra.pop("api_key", None), **extra)


# --- models, default, tasks ---------------------------------------------------------------------------------------

def test_the_first_llm_becomes_the_default_and_every_task_uses_it(on):
    first = add(model_id="deepseek-v4.1-flash", api_key="sk-secret-1234")
    add(model_id="other")
    add("embedding", "text-embedding-3-small")
    settings = model_router.load_settings()
    assert settings["default"] == first.id
    assert [item.id for item in model_router.chain("agent")] == [first.id]
    assert [item.id for item in model_router.chain("answer")] == [first.id]
    assert model_router.chain("ocr") == []          # no OCR model: images are read by Tesseract on this computer
    assert model_router.key_hint(first) == "…1234"


def test_a_task_model_comes_first_then_the_default(on):
    default, agent = add(model_id="a"), add(model_id="b")
    ocr = add("ocr", "qwen2.5vl:7b")
    model_router.set_tasks({"agent": agent.id, "ocr": ocr.id})
    assert [item.id for item in model_router.chain("agent")] == [agent.id, default.id]
    assert [item.id for item in model_router.chain("answer")] == [default.id]
    assert [item.id for item in model_router.chain("ocr")] == [ocr.id]
    with pytest.raises(ValueError):
        model_router.set_tasks({"ocr": agent.id})   # an LLM is not an OCR model
    with pytest.raises(ValueError):
        model_router.set_default(ocr.id)


def test_turning_a_model_off_or_removing_it_frees_the_default_and_the_tasks(on):
    first, second = add(model_id="a"), add(model_id="b")
    model_router.set_tasks({"answer": first.id})
    model_router.update_model(first.id, {"enabled": False})
    settings = model_router.load_settings()
    assert settings["default"] == second.id and settings["tasks"]["answer"] is None
    model_router.remove_model(second.id)
    assert model_router.load_settings()["default"] is None
    assert model_router.key_for(second) is None


def test_only_https_or_this_computer(on):
    with pytest.raises(ValueError):
        add(base="http://example.com/v1")
    assert add(base="http://localhost:1234/v1").local


# --- calls ---------------------------------------------------------------------------------------------------------

def test_a_failing_task_model_stops_without_trying_the_default(on, monkeypatch):
    # Owner, 2026-12-02: no fallback model; the same one is called once more (2026-12-19), then the turn stops and the message names the model and the reason.
    default, agent = add(model_id="a"), add(model_id="b")
    model_router.set_tasks({"agent": agent.id})
    monkeypatch.setattr(routed_client, "RETRY_WAIT", 0)
    fakes = {"b": Fake(rate_limited(), rate_limited()), "a": Fake("ok")}
    monkeypatch.setattr(routed_client, "_client", lambda item, key: fakes[item.model_id])
    with pytest.raises(model_router.ModelFailed, match=r"Model b gặp lỗi: hết lượt .*\(429\)"):
        RoutedClient("agent").create(messages=[])
    assert [call["model"] for call in fakes["b"].calls] == ["b", "b"] and fakes["a"].calls == []


def status_error(status, headers=None, code=None):
    response = httpx.Response(status, headers=headers, request=httpx.Request("POST", "https://x.test"))
    kind = {401: openai.AuthenticationError, 404: openai.NotFoundError, 429: openai.RateLimitError}.get(
        status, openai.InternalServerError)
    return kind("failed", response=response, body={"code": code} if code else None)


def timeout_error():
    return openai.APITimeoutError(request=httpx.Request("POST", "https://x.test"))


@pytest.fixture
def waits(on, monkeypatch):
    """One model; the seconds waited before a retry are recorded instead of slept."""
    add(model_id="a")
    slept = []
    monkeypatch.setattr(routed_client.time, "sleep", slept.append)
    return slept


def endpoint(monkeypatch, *outcomes):
    fake = Fake(*outcomes)
    monkeypatch.setattr(routed_client, "_client", lambda item, key: fake)
    return fake


@pytest.mark.parametrize("error", [status_error(429), status_error(503), timeout_error(), "",
                                   openai.APIConnectionError(request=httpx.Request("POST", "https://x.test"))])
def test_a_passing_failure_is_tried_once_more_on_the_same_model(waits, monkeypatch, error):
    fake = endpoint(monkeypatch, error, "ok")
    assert RoutedClient("agent").create(messages=[]).choices[0].message.content == "ok"
    assert [call["model"] for call in fake.calls] == ["a", "a"] and waits == [1.0]


@pytest.mark.parametrize("error", [status_error(401), status_error(404), status_error(429, code="insufficient_quota"),
                                   status_error(429, headers={"retry-after": "60"})])
def test_a_failure_that_would_only_repeat_is_not_retried(waits, monkeypatch, error):
    fake = endpoint(monkeypatch, error, "ok")
    with pytest.raises(ModelFailed):
        RoutedClient("agent").create(messages=[])
    assert len(fake.calls) == 1 and waits == []


def test_the_retry_waits_as_asked_and_a_timeout_gets_less_time(waits, monkeypatch):
    endpoint(monkeypatch, status_error(429, headers={"retry-after": "3"}), "ok")
    RoutedClient("agent").create(messages=[])
    assert waits == [3.0]
    fake = endpoint(monkeypatch, timeout_error(), "ok")
    RoutedClient("agent", timeout=60).create(messages=[])
    assert [call["timeout"] for call in fake.calls] == [60, 30.0]


def test_stop_pressed_before_the_retry_ends_the_call(waits, monkeypatch):
    fake = endpoint(monkeypatch, status_error(503), "ok")

    def stopped():
        raise routed_client.progress.Stopped()

    monkeypatch.setattr(routed_client.progress, "checkpoint", stopped)
    with pytest.raises(routed_client.progress.Stopped) as raised:
        RoutedClient("agent").create(messages=[])
    assert not isinstance(raised.value, ModelFailed) and len(fake.calls) == 1


def streams(monkeypatch, *attempts):
    """An endpoint whose streams give the texts of an attempt, raising an exception where one stands."""
    calls = []

    def create(**request):
        calls.append(request)

        def chunks(parts=attempts[len(calls) - 1]):
            for part in parts:
                if isinstance(part, Exception):
                    raise part
                yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=part), finish_reason=None)])
        return chunks()

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(routed_client, "_client", lambda item, key: fake)
    return calls


def read(reply):
    return "".join(chunk.choices[0].delta.content for chunk in reply)


@pytest.mark.parametrize("first", [[httpx.ReadError("cut")], [timeout_error()], [""]])
def test_a_stream_that_fails_before_any_text_is_tried_once_more(waits, monkeypatch, first):
    calls = streams(monkeypatch, first, ["Xin ", "chào"])
    assert read(RoutedClient("answer").create(messages=[], stream=True)) == "Xin chào" and len(calls) == 2


def test_a_stream_cut_after_some_text_is_not_started_again(waits, monkeypatch):
    calls = streams(monkeypatch, ["Xin ", httpx.ReadError("cut")], ["không được gọi"])
    with pytest.raises(ModelFailed):
        read(RoutedClient("answer").create(messages=[], stream=True))
    assert len(calls) == 1


def test_a_stream_is_tried_twice_at_most(waits, monkeypatch):
    calls = streams(monkeypatch, [httpx.ReadError("cut")], [""], ["không được gọi"])
    with pytest.raises(ModelFailed):
        read(RoutedClient("answer").create(messages=[], stream=True))
    assert len(calls) == 2


def test_no_model_says_what_to_do(on):
    with pytest.raises(ModelFailed, match="Cài đặt model"):
        RoutedClient("answer").create(messages=[])


def test_advanced_options_replace_the_call_sites_values(on, monkeypatch):
    item = add(model_id="deepseek-v4.1-flash")
    fake = Fake("ok", "ok")
    monkeypatch.setattr(routed_client, "_client", lambda item, key: fake)
    RoutedClient("answer").create(messages=[], temperature=0.2, max_tokens=4000)
    assert fake.calls[0]["extra_body"] == {"thinking": {"type": "disabled"}}   # "auto": DeepSeek as before
    assert fake.calls[0]["temperature"] == 0.2
    model_router.update_model(item.id, {"options": {"temperature": 0.7, "max_tokens": 500, "thinking": "enabled",
                                                    "reasoning_effort": "high", "timeout_seconds": 30}})
    RoutedClient("answer").create(messages=[], temperature=0.2, max_tokens=4000)
    call = fake.calls[1]
    assert (call["temperature"], call["max_tokens"], call["reasoning_effort"], call["timeout"]) == (0.7, 500, "high", 30.0)
    assert call["extra_body"] == {"thinking": {"type": "enabled"}}


def test_llm_clients_map_to_tasks(on):
    assert llm.make_client("advisory", public=True).task == "answer"
    assert llm.make_client("intent").task == "agent"
    assert llm.make_client("vision").task == "ocr"
    assert llm.vision_model() is None


# --- the version-1 file ------------------------------------------------------------------------------------------

def test_the_version_1_file_becomes_models_with_their_keys(on, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    model_router.SETTINGS_FILE.write_text(json.dumps({
        "order": ["custom-1", "gemini", "ollama", "groq", "chatgpt"],
        "providers": {"ollama": {"chat_model": "qwen2.5:7b", "vision_model": "qwen2.5vl:7b"},
                      "custom-1": {"no_training": True, "chat_model": "deepseek-v4.1-flash", "vision_model": "deepseek-v4.1-flash"}},
        "custom": [{"id": "custom-1", "name": "XAH", "base_url": "https://api.xah.io/v1", "chat_model": "deepseek-v4.1-flash"}],
    }), encoding="utf-8")
    local_secrets.save(model_router.KEYS_FILE, {"custom-1": "sk-xah-123456789", "signin:chatgpt": {"token": "x"}})
    settings = model_router.load_settings()
    found = {(item.type, item.model_id): item for item in model_router.models(settings)}
    assert set(found) == {("llm", "deepseek-v4.1-flash"), ("llm", "qwen2.5:7b"), ("ocr", "qwen2.5vl:7b")}
    xah = found[("llm", "deepseek-v4.1-flash")]
    assert settings["default"] == xah.id and model_router.key_for(xah) == "sk-xah-123456789"
    assert found[("llm", "qwen2.5:7b")].id == model_router.OLLAMA_ID
    assert settings["tasks"]["ocr"] == model_router.OLLAMA_OCR_ID      # images were read by Ollama before
    assert "signin:chatgpt" not in local_secrets.load(model_router.KEYS_FILE)  # gemini had no key: not kept
    assert json.loads(model_router.SETTINGS_FILE.read_text(encoding="utf-8"))["version"] == 2


# --- Ollama, the built-in default --------------------------------------------------------------------------------

def test_a_fresh_install_has_no_model_and_installs_nothing(monkeypatch):
    """Chủ dự án, 2026-12-09: Ollama is downloaded only from «Tải về Ollama»; a fresh install asks for a model."""
    monkeypatch.setattr(model_router, "dev_env_mode", lambda: False)
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    monkeypatch.setattr(ollama_setup, "start", lambda model=None: pytest.fail("nothing is installed by itself"))
    monkeypatch.setattr(ollama_setup.subprocess, "Popen", lambda *a, **k: pytest.fail("no Ollama to start"))
    monkeypatch.setattr(model_router, "OLLAMA_EXE", model_router.SETTINGS_FILE.parent / "no-ollama" / "ollama.exe")
    assert not model_router.SETTINGS_FILE.exists()
    ollama_setup.on_startup()
    settings = model_router.load_settings()
    assert settings["default"] is None and settings["models"] == []
    status = model_router.readiness()
    assert status["ready"] is False and status["default_is_ollama"] is False


def test_developer_mode_never_installs_anything(monkeypatch):
    started = []
    monkeypatch.setattr(ollama_setup, "start", lambda model=None: started.append(model))
    ollama_setup.on_startup()                         # conftest: MODEL_SOURCE=env
    assert started == [] and not model_router.SETTINGS_FILE.exists()


def test_the_pulled_model_is_the_ollama_model_and_stays_default_unless_the_student_chose_another(on):
    other = add(model_id="gpt")
    model_router.use_ollama_model("hf.co/bartowski/Qwen2.5-7B-Instruct-GGUF:Q4_K_M")
    settings = model_router.load_settings()
    assert model_router.get(model_router.OLLAMA_ID).model_id.startswith("hf.co/")
    assert settings["default"] == other.id


# --- the API ---------------------------------------------------------------------------------------------------------

def test_the_page_adds_changes_and_removes_models_without_reading_keys_back(on):
    http = TestClient(app)
    state = http.post("/v1/models/items", headers=HEADERS, json={
        "type": "llm", "name": "XAH", "model_id": "deepseek-v4.1-flash", "base_url": "https://api.xah.io/v1",
        "api_key": "sk-abcdefgh1234"}).json()
    item = state["models"][0]
    assert item["key_hint"] == "…1234" and "sk-abcdefgh1234" not in json.dumps(state)
    assert state["default"] == item["id"] and state["using"]["answer"] == "XAH"
    state = http.post(f"/v1/models/items/{item['id']}", headers=HEADERS,
                      json={"options": {"temperature": 0.3, "thinking": "disabled"}}).json()
    assert state["models"][0]["options"] == {"temperature": 0.3, "thinking": "disabled"}
    assert http.post(f"/v1/models/items/{item['id']}", headers=HEADERS,
                     json={"options": {"temperature": 5}}).status_code == 422
    ocr = http.post("/v1/models/items", headers=HEADERS, json={
        "type": "ocr", "model_id": "qwen2.5vl:7b", "base_url": "http://127.0.0.1:11434/v1"}).json()["models"][1]
    assert http.post("/v1/models/tasks", headers=HEADERS, json={"ocr": ocr["id"]}).json()["tasks"]["ocr"] == ocr["id"]
    assert http.post("/v1/models/default", headers=HEADERS, json={"model_id": ocr["id"]}).status_code == 422
    assert http.post(f"/v1/models/items/{item['id']}/remove", headers=HEADERS, json={}).json()["default"] is None


def test_writes_need_the_apps_own_page(on):
    http = TestClient(app)
    assert http.post("/v1/models/items", headers={"Origin": "https://evil.test"}, json={
        "model_id": "x", "base_url": "https://a.test/v1"}).status_code in (403, 415)


def test_kiem_tra_ket_noi_lists_the_endpoints_models(on, monkeypatch):
    seen = {}

    def get(url, headers, timeout):
        seen.update(url=url, headers=headers)
        return httpx.Response(200, json={"data": [{"id": "deepseek-v4.1-flash"}]}, request=httpx.Request("GET", url))
    monkeypatch.setattr(httpx, "get", get)
    found = TestClient(app).post("/v1/models/test", headers=HEADERS, json={
        "base_url": "https://api.xah.io/v1", "api_key": "sk-1", "model_id": "nope"}).json()
    assert found["ok"] and found["missing"] and seen == {"url": "https://api.xah.io/v1/models",
                                                         "headers": {"Authorization": "Bearer sk-1"}}


# --- the chat's model picker ------------------------------------------------------------------------------------------

def test_the_picker_lists_the_llms_that_are_on_and_the_message_saves_its_choice(on, monkeypatch):
    from app.core.chat import api as chat_api
    first, second = add(model_id="deepseek-v4.1-flash", name="XAH"), add(model_id="qwen2.5:7b", name="Ollama")
    add("ocr", "qwen2.5vl:7b")
    off = add(model_id="off")
    model_router.update_model(off.id, {"enabled": False})
    session = str(uuid4())
    http = TestClient(app)
    found = http.get(f"/v1/models/choices?session_id={session}", headers=HEADERS).json()
    assert [item["id"] for item in found["models"]] == [first.id, second.id] and found["chosen"] is None
    assert found["auto"] == "XAH"

    assert chat_api.conversation_model(session, second.id) == {"model": second.id}
    assert http.get(f"/v1/models/choices?session_id={session}", headers=HEADERS).json()["chosen"] == second.id
    assert chat_api.conversation_model(session, None) == {"model": second.id}     # a message without the field keeps it
    assert chat_api.conversation_model(session, off.id) is None                    # a model that is off: "Tự động"
    assert chat_api.conversation_model(session, "auto") is None
    assert "model_choice" not in chat_store.get_state(session)


def test_a_chat_message_uses_the_picked_model(on, monkeypatch):
    first, second = add(model_id="a"), add(model_id="b")
    seen = []
    from app.core.chat import api as chat_api

    def fake_chat(request, http_request):
        seen.append([item.id for item in model_router.chain("answer")])
        return chat_api.reply("ok", "done")
    monkeypatch.setattr(chat_api, "chat", chat_api.serialize_session(lambda request, http_request: fake_chat(request, http_request)))
    body = {"question": "xin chào bạn ơi", "session_id": str(uuid4()), "request_id": str(uuid4()), "model": second.id}
    assert TestClient(app).post("/v1/chat/stream", headers=HEADERS, json=body).status_code == 200
    assert seen == [[second.id, first.id]]


def test_the_ollama_entry_is_named_just_ollama(on):
    settings = model_router._empty()
    settings["models"] = [{"id": model_router.OLLAMA_ID, "type": "llm", "name": "Ollama trên máy", "model_id": "qwen2.5:7b",
                           "base_url": model_router.OLLAMA_BASE, "enabled": True, "options": {}}]
    model_router.save_settings(settings)
    assert model_router.get(model_router.OLLAMA_ID).label == "Ollama"
    assert json.loads(model_router.SETTINGS_FILE.read_text(encoding="utf-8"))["models"][0]["name"] == "Ollama"


def test_a_call_that_never_answers_is_given_up_in_all(waits, monkeypatch):
    """The SDK's timeout is per read: a connection kept alive without an answer held a decision for 5,397 s."""
    import threading

    release, calls = threading.Event(), []

    def create(**request):
        calls.append(request)
        release.wait(10)

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(routed_client, "_client", lambda item, key: fake)
    monkeypatch.setattr(routed_client, "TOTAL_MARGIN", 0.05)
    try:
        with pytest.raises(ModelFailed) as failed:
            RoutedClient("agent", 0.05).create(messages=[])
    finally:
        release.set()
    assert isinstance(failed.value.__cause__, openai.APITimeoutError) and len(calls) == 2
