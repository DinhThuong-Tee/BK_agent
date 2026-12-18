"""Langfuse traces of a chat turn (app/core/tracing.py): what is recorded, where it nests, and what never leaves."""
import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.core import progress, tracing
from app.core.chat import api as chat_api
from app.core.tasks.task_agent import agent
from app.main import app
from app.schemas import ChatResponse, RetrievalMode, RetrievalStatus

LOCAL = "http://localhost:3000"


@pytest.fixture
def spans(monkeypatch):
    """A real Langfuse client whose spans land in memory; returns a function giving the finished spans by name."""
    from langfuse import Langfuse

    def use(url=LOCAL):
        # Langfuse shares one exporter per public key in a process: a new key per test keeps their spans apart.
        public = "pk-lf-" + uuid4().hex
        monkeypatch.setenv("LANGFUSE_ENABLED", "true")
        monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", public)
        monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
        monkeypatch.setenv("LANGFUSE_BASE_URL", url)
        monkeypatch.delenv("LANGFUSE_CAPTURE_CONTENT", raising=False)
        exporter = InMemorySpanExporter()
        client = Langfuse(public_key=public, secret_key="sk-lf-test", base_url=url, span_exporter=exporter,
                          tracer_provider=TracerProvider())
        monkeypatch.setattr(tracing, "_client", client)
        monkeypatch.setattr(tracing, "_client_key", (public, "sk-lf-test", url))

        made.append(client)

        def finished():
            client.flush()
            return {span.name: span for span in exporter.get_finished_spans()}
        return finished
    made = []
    yield use
    # Stop each client's upload threads: left running, they call time.monotonic, which a later test patches with a
    # fixed list of values (test_agent_runtime's time budget) and then finds used up.
    for client in made:
        try:
            client.shutdown()
        except Exception:  # noqa: BLE001
            pass


def attr(span, key):
    """An attribute as Langfuse shows it: JSON values decoded, so Vietnamese text reads as written."""
    value = span.attributes.get(f"langfuse.observation.{key}")
    try:
        return json.dumps(json.loads(value), ensure_ascii=False) if isinstance(value, str) and value[:1] in "{[" else value
    except ValueError:
        return value


def everything(spans) -> str:
    return json.dumps({name: {key: attr(span, key.removeprefix("langfuse.observation.")) if key.startswith(
        "langfuse.observation.") else value for key, value in span.attributes.items()} for name, span in spans.items()},
        ensure_ascii=False, default=str)


def response(text="Xin chào", tokens=(12, 3)):
    message = SimpleNamespace(content=text)
    return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")],
                           usage=SimpleNamespace(prompt_tokens=tokens[0], completion_tokens=tokens[1]))


def test_off_without_keys_and_calls_pass_through(monkeypatch):
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.setattr(tracing, "_client", None)
    assert not tracing.enabled() and tracing.client() is None
    with tracing.turn("câu hỏi", "s", "r") as root:
        assert not root
        progress.report("Đọc lịch")
        assert tracing.record_llm("m", {"messages": []}, lambda: "kết quả") == "kết quả"


def test_a_turn_records_init_steps_model_calls_and_tools_in_order(spans):
    finished = spans()
    with tracing.turn("Tìm giờ học tối mai", "session-1", "request-1", picked_model="auto") as root:
        progress.report("Đọc lịch 01/12–07/12 (trên máy)")
        progress.detail("3 lịch")
        with tracing.naming("agent-decide"):
            tracing.record_llm("qwen2.5:7b", {"messages": [{"role": "user", "content": "Tìm giờ"}], "temperature": 0},
                               lambda: response('{"tool":"read_schedule"}'))
        tool = tracing.start("read_schedule", as_type="tool", input=tracing.content({"from_day": "2026-12-01"}))
        tool.end(output=tracing.content({"events": 3}))
        tracing.finish(root, ChatResponse(answer="Có 2 khung giờ trống.", citations=[], generated_by="agent",
                                          retrieval=RetrievalStatus(linear=False, graph=False,
                                                                    selected_mode=RetrievalMode.AUTO, selection_reason="")))
    found = finished()
    turn = found["chat-turn"]
    assert {"agent-init", "Đọc lịch 01/12–07/12 (trên máy)", "agent-decide", "read_schedule"} <= set(found)
    for name in ("agent-init", "Đọc lịch 01/12–07/12 (trên máy)", "agent-decide", "read_schedule"):
        assert found[name].parent.span_id == turn.context.span_id, name
    assert found["agent-init"].end_time <= found["Đọc lịch 01/12–07/12 (trên máy)"].start_time
    assert attr(found["agent-decide"], "type") == "generation"
    assert attr(found["agent-decide"], "model.name") == "qwen2.5:7b"
    assert json.loads(attr(found["agent-decide"], "usage_details")) == {"input": 12, "output": 3, "total": 15}
    assert "read_schedule" in attr(found["agent-decide"], "output")
    assert attr(found["Đọc lịch 01/12–07/12 (trên máy)"], "output") == "3 lịch"
    assert "Tìm giờ học tối mai" in attr(turn, "input")
    assert "Có 2 khung giờ trống." in attr(turn, "output")
    assert turn.attributes.get("session.id") == "session-1"


def test_elsewhere_than_this_machine_no_text_leaves(spans):
    finished = spans("https://cloud.langfuse.com")
    with tracing.turn("Mật khẩu của em là abc", "s", "r") as root:
        tracing.record_llm("m", {"messages": [{"role": "user", "content": "Mật khẩu của em là abc"}]},
                           lambda: response("bí mật"))
        tracing.finish(root, {"answer": "bí mật", "citations": [], "actions": []})
    found = finished()
    texts = everything(found)
    assert "abc" not in texts and "bí mật" not in texts and "Mật khẩu" not in texts
    assert attr(found["llm"], "model.name") == "m"  # names, models and tokens still go


def test_a_streamed_reply_is_recorded_whole_once_read(spans):
    finished = spans()

    def chunk(text, finish=None):
        return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text), finish_reason=finish)], usage=None)
    with tracing.turn("q", "s", "r"):
        with tracing.naming("answer"):
            stream = tracing.record_llm("m", {"messages": [], "stream": True}, lambda: iter([chunk("Cần "), chunk("đủ", "stop")]))
        assert "".join(part.choices[0].delta.content for part in stream) == "Cần đủ"
    assert attr(finished()["answer"], "output") == "Cần đủ"


def test_a_failing_call_is_marked_and_raised_unchanged(spans):
    finished = spans()

    def fail():
        raise TimeoutError("chậm")
    with pytest.raises(TimeoutError):
        with tracing.turn("q", "s", "r"):
            tracing.record_llm("m", {"messages": []}, fail)
    found = finished()
    assert attr(found["llm"], "level") == "ERROR" and attr(found["chat-turn"], "level") == "ERROR"


def test_a_stopped_turn_is_a_warning_not_an_error(spans):
    finished = spans()
    with pytest.raises(progress.Stopped):
        with tracing.turn("q", "s", "r"):
            raise progress.Stopped()
    assert attr(finished()["chat-turn"], "level") == "WARNING"


def test_the_chat_endpoint_traces_each_turn(spans):
    finished = spans()

    class Service:
        def answer(self, question, mode, previous):
            progress.detail("2 đoạn từ 1 văn bản: Quy chế đào tạo")
            return ChatResponse(answer="Cần đủ tín chỉ.", citations=[], generated_by="test", retrieval=RetrievalStatus(
                linear=True, graph=False, selected_mode=RetrievalMode.AUTO, selection_reason="test"))
    with patch.object(chat_api, "service", Service()), patch.object(chat_api, "select_skills", return_value=([], "")), \
         patch.object(agent, "handle", return_value=None):
        reply = TestClient(app).post("/v1/chat", json={"question": "Điều kiện xét tốt nghiệp là gì?"})
    assert reply.status_code == 200
    found = finished()
    step = "Tra cứu quy chế sinh viên: “Điều kiện xét tốt nghiệp là gì?”"
    assert step in found and attr(found[step], "output") == "2 đoạn từ 1 văn bản: Quy chế đào tạo"
    assert "Cần đủ tín chỉ." in attr(found["chat-turn"], "output")


def test_no_trace_link_without_tracing_or_away_from_this_machine(monkeypatch, spans):
    """The chat links a trace only in a local Langfuse, and never waits on the network for it inside a turn."""
    monkeypatch.delenv("LANGFUSE_ENABLED", raising=False)
    assert tracing.trace_url() is None
    spans("https://cloud.langfuse.com")
    assert tracing.trace_url() is None


def test_the_trace_link_needs_the_project_id_looked_up_in_the_background(monkeypatch, spans):
    spans()
    client = tracing.client()
    monkeypatch.setattr(tracing, "_project", {})
    monkeypatch.setattr(client, "get_current_trace_id", lambda: "abc123")
    asked = []
    monkeypatch.setattr(tracing, "_look_up_project", lambda lf, base: asked.append(base))
    assert tracing.trace_url() is None  # first turn: asked in the background, no link yet
    assert asked == [tracing.base_url().rstrip("/")]
    tracing._project[asked[0]] = "proj1"
    assert tracing.trace_url() == f"{asked[0]}/project/proj1/traces/abc123"
