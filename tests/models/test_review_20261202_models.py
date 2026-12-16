"""Review 2026-12-02: the project chat and user skills call the model the router picks (not only with the .env key),
a user skill that cannot run says so instead of silently answering from the regulations, and reading an image
asks consent with the router's OCR host, catches a Tesseract that cannot start and tells an empty reading apart
from a missing Tesseract."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.chat import api as chat_api
from app.core.models import llm
from app.core.models import client as routed_client
from app.core.models import router as model_router
from app.core.tasks.helpers import reply
from app.main import app
from app.skill_runtime.custom_skills import skills
from mcp_servers.services.document_reader import ocr
from app.skill_runtime.study_projects import project_advisor
from uuid import uuid4

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


@pytest.fixture
def on(monkeypatch):
    """The app as students run it (no MODEL_SOURCE=env), with no .env key at all."""
    monkeypatch.setattr(model_router, "dev_env_mode", lambda: False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    model_router.save_settings(model_router._empty())


class Endpoint:
    def __init__(self, text):
        self.text, self.calls = text, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.calls.append(request)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.text), finish_reason="stop")])


@pytest.fixture
def project(monkeypatch):
    monkeypatch.setattr(project_advisor.project_store, "require_project", lambda project_id: {
        "name": "Đồ án", "subject": "Mạng", "level": "", "student_goal": "", "deadlines": "",
        "custom_instructions": "", "student_notes": ""})
    monkeypatch.setattr(project_advisor.project_documents, "relevant_chunks", lambda project_id, question: [])


@pytest.fixture
def skill(monkeypatch):
    monkeypatch.setattr(skills, "get_enabled_skill", lambda skill_id, question="": {
        "name": "Kế hoạch ôn thi", "instructions": "Lập kế hoạch.", "loaded_files": ["SKILL.md"]})
    events = []
    monkeypatch.setattr(skills, "log_skill_event", lambda *args: events.append(args))
    return events


# --- item 1: the router's model answers the project chat and user skills -------------------------------------------

def test_model_ready_follows_the_router_and_the_env_mode(on, monkeypatch):
    assert llm.model_ready()  # router on: always called; no model stops the turn with a message (ModelFailed)
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    assert llm.model_ready()  # no DEEPSEEK_API_KEY needed
    monkeypatch.setattr(model_router, "dev_env_mode", lambda: True)
    assert not llm.model_ready()  # MODEL_SOURCE=env: the .env key decides
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    assert llm.model_ready()


def test_project_chat_answers_with_the_router_model_without_an_env_key(on, project, monkeypatch):
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    endpoint = Endpoint("Hướng dẫn theo dự án")
    monkeypatch.setattr(routed_client, "_client", lambda item, key: endpoint)
    result = project_advisor.answer("p1", "Tóm tắt chương 3")
    assert result.answer == "Hướng dẫn theo dự án" and result.generated_by == "project-advisor"
    assert endpoint.calls[0]["model"] == "qwen2.5:7b"


def test_project_chat_without_any_model_stops(on, project, monkeypatch):
    monkeypatch.setattr(routed_client, "_client", lambda item, key: pytest.fail("no model is on"))
    with pytest.raises(model_router.ModelFailed, match="Cài đặt model"):
        project_advisor.answer("p1", "Tóm tắt chương 3")


def test_project_chat_streams_with_the_router_model_and_a_failure_stops_the_turn(on, project, monkeypatch):
    from app.core import progress
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    text = "Hướng dẫn theo dự án, từng bước một cho sinh viên. " * 4
    chunks = [SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text[i:i + 8]), finish_reason=None)])
              for i in range(0, len(text), 8)]
    endpoint = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_: iter(chunks))))
    monkeypatch.setattr(routed_client, "_client", lambda item, key: endpoint)
    events = []
    with progress.reporting_to(lambda kind, payload: events.append((kind, payload))):
        result = project_advisor.answer("p1", "Tóm tắt chương 3")
    assert result.answer == text.strip() and any(kind == "answer" and payload for kind, payload in events)
    monkeypatch.setattr(routed_client, "_client", lambda item, key: Failing(quota_error()))
    with progress.reporting_to(lambda kind, payload: None), pytest.raises(model_router.ModelFailed, match="429"):
        project_advisor.answer("p1", "Tóm tắt chương 3")


def test_user_skill_answers_with_the_router_model_without_an_env_key(on, skill, monkeypatch):
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    endpoint = Endpoint("Kế hoạch 7 ngày")
    monkeypatch.setattr(routed_client, "_client", lambda item, key: endpoint)
    result = skills.execute_skills(["study-plan"], "Lập kế hoạch ôn thi", "manual", "test")
    assert result.answer == "Kế hoạch 7 ngày" and result.task_status == "done"
    assert endpoint.calls[0]["model"] == "qwen2.5:7b"


def test_user_skill_without_any_model_stops(on, skill):
    with pytest.raises(model_router.ModelFailed, match="Cài đặt model"):
        skills.execute_skills(["study-plan"], "Lập kế hoạch ôn thi", "manual", "test")


def test_user_skill_in_env_mode_still_needs_the_env_key(skill, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    assert model_router.dev_env_mode()  # tests run with MODEL_SOURCE=env (conftest)
    result = skills.execute_skills(["study-plan"], "Lập kế hoạch ôn thi", "manual", "test")
    assert result.task_status == "unavailable"


# --- item 2: a chosen skill that cannot run is reported, not replaced by the regulations answer --------------------

@pytest.mark.parametrize("status", ["unavailable", "needs_information"])
def test_a_chosen_skill_that_cannot_run_is_told_to_the_student(status):
    failed = reply("Model chưa xử lý được skill lúc này. Chưa có hành động nào được thực hiện.", status)
    with patch.object(chat_api.agent, "handle", return_value=None), \
         patch.object(chat_api, "keyword_routes", return_value=()), \
         patch.object(chat_api.student_requests, "requested_template", return_value=None), \
         patch.object(chat_api, "select_skills", return_value=(["study-plan"], "user skill")), \
         patch.object(skills, "execute_skills", return_value=failed), \
         patch.object(chat_api.service, "answer", side_effect=AssertionError("no silent regulations answer")):
        response = TestClient(app).post("/v1/chat", json={"question": "Lập kế hoạch ôn thi giúp mình", "session_id": str(uuid4()), "request_id": str(uuid4())})
    assert response.status_code == 200
    answer = response.json()["answer"]
    assert "`study-plan`" in answer and "chưa chạy được" in answer and "Model chưa xử lý được skill" in answer
    assert "/hoi" in answer


# --- item 3: reading an image -------------------------------------------------------------------------------------

def test_consent_names_the_router_ocr_host_without_vision_env(on, monkeypatch):
    for key in ("VISION_API_KEY", "VISION_BASE_URL", "VISION_MODEL"):
        monkeypatch.delenv(key, raising=False)
    model_router.add_model("ocr", "Reader", "reader-1", "https://ocr.example/v1")
    model_router.set_tasks({"ocr": model_router.models()[0].id})
    assert llm.vision_model() == model_router.AUTO
    with patch.object(ocr, "_tesseract", return_value=None), pytest.raises(HTTPException) as asked:
        ocr.read_image_bytes(PNG)
    assert asked.value.status_code == 428 and "ocr.example" in asked.value.detail  # was a KeyError → 500


def test_vision_host_in_env_mode_reads_vision_base_url(monkeypatch):
    monkeypatch.setenv("VISION_BASE_URL", "https://vision.example/v1")
    assert llm.vision_host() == "vision.example"
    monkeypatch.delenv("VISION_BASE_URL")
    assert llm.vision_host() is None


def test_a_tesseract_that_cannot_start_answers_503(monkeypatch):
    for key in ("VISION_API_KEY", "VISION_BASE_URL", "VISION_MODEL"):
        monkeypatch.delenv(key, raising=False)
    ocr.languages.cache_clear()

    def run(command, **kwargs):
        if "--list-langs" in command:
            return SimpleNamespace(stdout=b"eng\n", returncode=0)
        raise PermissionError("denied")

    with patch.object(ocr, "_tesseract", return_value="tesseract"), patch.object(ocr.subprocess, "run", side_effect=run), \
         pytest.raises(HTTPException) as failed:
        ocr.read_image_bytes(PNG)
    assert failed.value.status_code == 503 and "Không chạy được Tesseract" in failed.value.detail
    ocr.languages.cache_clear()


def test_an_empty_remote_reading_is_not_reported_as_missing_tesseract(monkeypatch):
    with patch("app.core.models.llm.make_client", return_value=Endpoint("")), pytest.raises(HTTPException) as failed:
        ocr._read_remotely(PNG)
    assert failed.value.status_code == 422
    assert "Tesseract" not in failed.value.detail and "không đọc được chữ" in failed.value.detail


# --- the regulations answer and the DeepAgents orchestrator also follow the router ---------------------------------

def bare_service(config):
    from app.skill_runtime.student_qa.service import StudentAdvisoryService
    service = StudentAdvisoryService.__new__(StudentAdvisoryService)
    service.linear = SimpleNamespace(public_names=lambda text: [])
    service.config = config
    return service


def test_the_regulations_answer_uses_the_router_model_without_an_env_key(on, monkeypatch):
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    endpoint = Endpoint("Theo quy chế, …")
    monkeypatch.setattr(routed_client, "_client", lambda item, key: endpoint)
    config = SimpleNamespace(deepseek_api_key=None, advisory_model="m", advisory_fallback_models=[],
                             advisory_max_tokens=4000, intent_disable_thinking=True)
    _, generated_by = bare_service(config)._generate("Điều kiện tốt nghiệp?", "NGỮ CẢNH")
    assert generated_by == "deepseek" and endpoint.calls[0]["model"] == "qwen2.5:7b"


def test_the_regulations_answer_without_any_model_stops(on, monkeypatch):
    service = bare_service(SimpleNamespace(deepseek_api_key="k", advisory_model="m", advisory_fallback_models=[],
                                           advisory_max_tokens=4000, intent_disable_thinking=True))
    monkeypatch.setattr(service, "_grounded_fallback", lambda context: pytest.fail("no quoted passages"), raising=False)
    with pytest.raises(model_router.ModelFailed, match="Cài đặt model"):
        service._generate("Điều kiện tốt nghiệp?", "NGỮ CẢNH")


def test_the_orchestrator_model_comes_from_the_router(on):
    pytest.importorskip("langchain_openai")
    from app.skill_runtime.student_qa.orchestrator import RegulationsOrchestrator
    with pytest.raises(model_router.ModelFailed):
        RegulationsOrchestrator._configured_model()
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    chat = RegulationsOrchestrator._configured_model()
    assert chat.model_name == "qwen2.5:7b" and str(chat.openai_api_base).startswith("http://127.0.0.1:11434")


# --- owner, 2026-12-02: a failing model stops the turn, says which model and why, and nothing falls back ------------

import json as _json
from uuid import uuid4

import httpx
import openai

from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.clock import now_local


def quota_error():
    return openai.RateLimitError("quota", response=httpx.Response(429, request=httpx.Request("POST", "https://x.test")),
                                 body=None)


class Failing:
    def __init__(self, error):
        self.error, self.calls = error, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.calls.append(request)
        raise self.error


@pytest.fixture
def regulations_only():
    """Straight to the regulations answer: no task agent, keyword route or user skill in front of it."""
    with patch.object(chat_api.agent, "handle", return_value=None), \
         patch.object(chat_api, "keyword_routes", return_value=()), \
         patch.object(chat_api.student_requests, "requested_template", return_value=None), \
         patch.object(chat_api, "select_skills", return_value=([], "")):
        yield


def test_a_failing_answer_model_stops_the_turn_and_the_chat_says_why(on, regulations_only, monkeypatch):
    first = model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    other = model_router.add_model("llm", "Khác", "other-model", "https://other.test/v1")
    model_router.set_tasks({"answer": other.id})  # the default (Ollama) is not tried after it
    endpoints = {"other-model": Failing(quota_error()), "qwen2.5:7b": Endpoint("không được gọi")}
    monkeypatch.setattr(routed_client, "_client", lambda item, key: endpoints[item.model_id])
    session, request_id = str(uuid4()), str(uuid4())
    body = {"question": "Điều kiện xét tốt nghiệp là gì?", "session_id": session, "request_id": request_id}
    result = TestClient(app).post("/v1/chat", json=body).json()
    assert result["generated_by"] == "model-error" and result["task_status"] == "unavailable"
    assert "Model Khác (other-model) gặp lỗi: hết lượt" in result["answer"] and "(429)" in result["answer"]
    assert "Cài đặt model" in result["answer"] and not result["citations"]  # no quoted passages instead
    assert len(endpoints["other-model"].calls) == 1 and endpoints["qwen2.5:7b"].calls == []
    saved = chat_store.transcript(session)
    assert [item["role"] for item in saved] == ["user", "assistant"] and "gặp lỗi" in saved[1]["text"]
    assert first.id != other.id


def test_the_stream_ends_with_the_model_error_as_its_answer(on, regulations_only, monkeypatch):
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(routed_client, "_client", lambda item, key: Failing(openai.APITimeoutError(
        request=httpx.Request("POST", "https://x.test"))))
    response = TestClient(app).post("/v1/chat/stream", json={"question": "Điều kiện xét tốt nghiệp là gì?"})
    final = [_json.loads(block.split("data: ", 1)[1]) for block in response.text.split("\n\n")
             if block.startswith("event: final")]
    assert final and final[0]["generated_by"] == "model-error" and "quá thời gian chờ" in final[0]["answer"]


def test_no_model_at_all_stops_the_turn_with_the_settings_link(on, regulations_only):
    result = TestClient(app).post("/v1/chat", json={"question": "Điều kiện xét tốt nghiệp là gì?"}).json()
    assert result["generated_by"] == "model-error" and "Chưa có model nào dùng được" in result["answer"]


def test_an_empty_streamed_reply_is_a_failure_too(on, monkeypatch):
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    chunk = SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=""), finish_reason="length")])
    endpoint = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_: iter([chunk]))))
    monkeypatch.setattr(routed_client, "_client", lambda item, key: endpoint)
    reply = routed_client.RoutedClient("answer").create(messages=[], stream=True)
    with pytest.raises(model_router.ModelFailed, match="rỗng vì hết token"):
        list(reply)


def test_an_empty_reply_raises_at_create(on, monkeypatch):
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(routed_client, "_client", lambda item, key: Endpoint(""))
    with pytest.raises(model_router.ModelFailed, match="rỗng"):
        routed_client.RoutedClient("answer").create(messages=[])


def test_a_failing_intent_model_is_not_replaced_by_keyword_rules(on, monkeypatch):
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(routed_client, "_client", lambda item, key: Failing(quota_error()))
    monkeypatch.setattr(task_intents, "local_extract", lambda *args, **kwargs: pytest.fail("no rule-based fallback"))
    with pytest.raises(model_router.ModelFailed, match="429"):
        task_intents.extract("Thêm lịch học nhóm Giải tích tối thứ 5 tuần này lúc 19h", {}, now_local())


def test_a_failing_ocr_model_answers_503_with_its_name(on, monkeypatch):
    model_router.add_model("ocr", "Reader", "reader-1", "https://ocr.example/v1")
    model_router.set_tasks({"ocr": model_router.models()[0].id})
    monkeypatch.setattr(routed_client, "_client", lambda item, key: Failing(quota_error()))
    with pytest.raises(HTTPException) as failed:
        ocr._read_remotely(PNG)
    assert failed.value.status_code == 503 and "Model Reader (reader-1) gặp lỗi" in failed.value.detail


def test_the_skill_router_runs_with_the_router_model_and_stops_when_it_fails(on, monkeypatch):
    from app.skill_runtime.custom_skills import skill_router
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(skill_router, "enabled_skill_metadata", lambda: [{"id": "study-plan", "name": "Kế hoạch ôn thi",
                                                                          "description": "Lập kế hoạch ôn thi"}])
    monkeypatch.setattr(skill_router, "plausible_skills", lambda question, catalog: catalog)
    monkeypatch.setattr(skill_router, "log_skill_event", lambda *args: None)
    endpoint = Endpoint('{"selected": ["study-plan"], "clear_match": true, "reason": "plan"}')
    monkeypatch.setattr(routed_client, "_client", lambda item, key: endpoint)
    assert skill_router.select_skills("Lập kế hoạch ôn thi giúp mình")[0] == ["study-plan"]  # no .env key needed
    monkeypatch.setattr(routed_client, "_client", lambda item, key: Failing(quota_error()))
    with pytest.raises(model_router.ModelFailed, match="429"):
        skill_router.select_skills("Lập kế hoạch ôn thi giúp mình")


def test_the_step_running_when_the_model_failed_is_saved_and_streamed_as_stopped(on, regulations_only, monkeypatch):
    model_router.add_model("llm", "Ollama", "qwen2.5:7b", "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(routed_client, "_client", lambda item, key: Failing(quota_error()))
    session = str(uuid4())
    body = {"question": "Điều kiện xét tốt nghiệp là gì?", "session_id": session, "request_id": str(uuid4())}
    response = TestClient(app).post("/v1/chat/stream", json=body)
    final = [_json.loads(block.split("data: ", 1)[1]) for block in response.text.split("\n\n")
             if block.startswith("event: final")][0]
    assert final["generated_by"] == "model-error"
    assert final["steps"] and final["steps"][-1]["state"] == "stopped"
    assert all(step["state"] != "running" for step in final["steps"])
    saved = chat_store.transcript(session)[1]["payload"]
    assert saved["steps"][-1]["state"] == "stopped"
