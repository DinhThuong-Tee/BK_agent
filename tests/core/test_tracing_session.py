"""A conversation in Langfuse (app/core/tracing.py, docs/tracing.md): one session, one trace per turn, every model
call and tool nested in its turn's trace in the order it ran, the model's reasoning kept, a failing tool marked
ERROR with its message while the turn goes on, the memory work after a turn in that turn's trace, no secret sent."""
from __future__ import annotations

import dataclasses
import json
import threading
import time
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core import tracing
from app.core.agent import tools as agent_tools
from app.core.chat import api as chat_api
from app.core.mcp import server_link
from app.core.memory import review as memory_review
from app.core.tasks import intents as task_intents
from app.main import app
from tests.core.test_tracing import attr, spans  # noqa: F401 - the fixture: a real Langfuse client, spans in memory

SERVER = "mcp__system__"  # school_week is a tool of the sub-server system


def message(content, reasoning="", tool_calls=None):
    return SimpleNamespace(content=content, reasoning_content=reasoning or None, tool_calls=tool_calls)


def completion(content, reasoning="", tokens=(40, 10), reasoning_tokens=0):
    usage = SimpleNamespace(prompt_tokens=tokens[0], completion_tokens=tokens[1],
                            completion_tokens_details=SimpleNamespace(reasoning_tokens=reasoning_tokens))
    return SimpleNamespace(choices=[SimpleNamespace(message=message(content, reasoning), finish_reason="stop")],
                           usage=usage)


class FakeModel:
    """The OpenAI factory (tasks.intents.OpenAI): each decision of the agent in order, with its reasoning; any other
    call (the answer, the memory review) a plain reply. Wrapped in ``tracing.traced`` as the .env path of
    llm.make_client wraps the real client, so every call is a generation."""

    def __init__(self, decisions):
        self.decisions = list(decisions)
        self.seen = []

    def __call__(self, **_options):
        return tracing.traced(SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=self.create))))

    def create(self, **request):
        self.seen.append(request)
        system = request["messages"][0]["content"]
        if request.get("response_format") and self.decisions and "finish" in system:  # an agent decision
            tool, arguments = self.decisions.pop(0)
            return completion(json.dumps({"tool": tool, "arguments": arguments, "step": f"Bước {tool}"}),
                              reasoning=f"Suy nghĩ trước khi gọi {tool}", reasoning_tokens=7)
        if request.get("response_format"):
            return completion("{}")  # the memory review: nothing to note
        return completion("Tuần này là tuần 15 của năm học.")


@pytest.fixture
def main_path(monkeypatch):
    monkeypatch.setattr(agent_tools, "settings", dataclasses.replace(agent_tools.settings, agent_main_path=True))
    monkeypatch.setattr(chat_api, "select_skills", lambda *a, **k: ([], ""))


def ask(http, text, session):
    response = http.post("/v1/chat", json={"question": text, "session_id": session, "request_id": str(uuid4())})
    assert response.status_code == 200, response.text
    return response.json()


def ancestors(span, by_id):
    found = []
    while span.parent is not None and span.parent.span_id in by_id:
        span = by_id[span.parent.span_id]
        found.append(span)
    return found


def test_a_conversation_is_one_session_and_each_turn_one_trace(spans, main_path, monkeypatch):
    """Two turns, three tool calls (one fails on purpose): one session, two traces, nothing outside them."""
    finished = spans()
    model = FakeModel([
        (f"{SERVER}school_week", {"day": "2026-12-10"}),   # read through the mcp_servers process
        (f"{SERVER}school_week", {"day": 5}),              # refused by the server: ERROR, the run goes on
        ("finish", {}),
        (f"{SERVER}school_week", {"day": "2026-12-17"}),
        ("finish", {}),
    ])
    monkeypatch.setattr(task_intents, "OpenAI", model)
    # As in the app once Langfuse has started: a global tracer provider, so FastAPI opens a real span for each
    # request (FastAPI 0.165+ telemetry), which Langfuse never exports. Before the fix every turn after the first
    # hung under it and lost its root.
    from opentelemetry import trace as otel_trace
    from opentelemetry.sdk.trace import TracerProvider
    framework = TracerProvider()
    monkeypatch.setattr(otel_trace, "get_tracer_provider", lambda: framework)
    monkeypatch.setattr(memory_review, "settings", dataclasses.replace(memory_review.settings, memory_background=True))
    session = str(uuid4())
    with TestClient(app) as http:
        first = ask(http, "Tuần này là tuần mấy?", session)
        second = ask(http, "Còn tuần sau thì sao?", session)
    for thread in [t for t in threading.enumerate() if t.name == "memory-after-turn"]:
        thread.join(timeout=10)
    time.sleep(0.05)
    assert first["answer"] and second["answer"]
    assert not model.decisions  # every decision was asked for

    named = finished()  # flushes; keeps the last span of each name, so every span is read from the exporter
    exported = _all_spans()
    by_id = {span.context.span_id: span for span in exported}
    turns = [span for span in exported if span.name == "chat-turn"]
    assert len(turns) == 2
    assert all(turn.parent is None for turn in turns)  # each turn is the root of its trace, not under FastAPI's span
    trace_ids = {span.context.trace_id for span in exported}
    assert trace_ids == {turn.context.trace_id for turn in turns}  # no trace outside the two turns
    for span in exported:  # one session: every observation carries it
        assert span.attributes.get("session.id") == session, span.name
        root = ([span] + ancestors(span, by_id))[-1]
        assert root.name == "chat-turn", span.name  # nothing hangs loose: each span reaches its turn's root

    first_turn, second_turn = sorted(turns, key=lambda span: span.start_time)
    in_first = sorted((span for span in exported if span.context.trace_id == first_turn.context.trace_id),
                      key=lambda span: span.start_time)

    # The order of the agent: decision -> tool -> decision -> tool -> decision -> answer.
    tools = [span for span in in_first if span.name == f"{SERVER}school_week"]
    decisions = [span for span in in_first if span.name == "agent-decide"]
    assert len(tools) == 2 and len(decisions) == 3
    answer = next(span for span in in_first if span.name == "agent-answer")
    assert decisions[0].start_time < tools[0].start_time < decisions[1].start_time < tools[1].start_time \
        < decisions[2].start_time < answer.start_time

    # Each tool: its arguments and result; the call to the mcp_servers process nested under it.
    ok, failed = tools
    assert attr(ok, "type") == "tool" and "2026-12-10" in attr(ok, "input") and attr(ok, "output")
    calls = [span for span in in_first if span.name == "mcp_servers/school_week"]
    assert len(calls) == 2 and {call.parent.span_id for call in calls} == {ok.context.span_id, failed.context.span_id}
    # The failing one: ERROR with its message, and the turn went on to its answer.
    assert attr(failed, "level") == "ERROR" and attr(failed, "status_message").startswith("ToolRetry: ")
    assert len(attr(failed, "status_message")) > len("ToolRetry: ")
    assert attr(next(call for call in calls if call.parent.span_id == failed.context.span_id), "level") == "ERROR"
    assert attr(first_turn, "level") != "ERROR"

    # Each decision is a generation with its messages, its reply, the model's reasoning and the tokens.
    decision = decisions[0]
    assert attr(decision, "type") == "generation" and json.loads(attr(decision, "input"))[0]["role"] == "system"
    output = json.loads(attr(decision, "output"))
    assert output["reasoning"] == f"Suy nghĩ trước khi gọi {SERVER}school_week" and "school_week" in output["content"]
    # Reasoning tokens apart from the reply's, so Langfuse's total is the provider's count (50), not more.
    assert json.loads(attr(decision, "usage_details")) == {"input": 40, "output": 3, "output_reasoning_tokens": 7,
                                                            "total": 50}
    # The memory work after the turn is in the turn's own trace.
    assert any(span.name == "memory-after-turn" for span in in_first)
    assert "memory-after-turn" in named


_EXPORTERS: list = []


def _all_spans():
    return [span for exporter in _EXPORTERS for span in exporter.get_finished_spans()]


@pytest.fixture(autouse=True)
def _keep_exporter(monkeypatch):
    """The spans fixture keeps only the last span of a name; this test needs them all, so it watches the exporter."""
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    _EXPORTERS.clear()
    made = InMemorySpanExporter.__init__

    def keep(self, *args, **kwargs):
        made(self, *args, **kwargs)
        _EXPORTERS.append(self)
    monkeypatch.setattr(InMemorySpanExporter, "__init__", keep)


def test_reasoning_and_tool_calls_of_a_reply_are_kept(spans):
    finished = spans()
    call = SimpleNamespace(id="c1", function=SimpleNamespace(name="read_schedule", arguments='{"day": "2026-12-17"}'))
    reply = completion("", reasoning="Cần đọc lịch trước.")
    reply.choices[0].message.tool_calls = [call]
    with tracing.turn("q", "s", "r"):
        tracing.record_llm("m", {"messages": [{"role": "user", "content": "q"}]}, lambda: reply)
    output = json.loads(attr(finished()["llm"], "output"))
    assert output == {"reasoning": "Cần đọc lịch trước.",
                      "tool_calls": [{"id": "c1", "name": "read_schedule", "arguments": {"day": "2026-12-17"}}]}


def test_reasoning_of_a_streamed_reply_is_kept(spans):
    finished = spans()

    def chunk(text="", thinking=None, finish=None):
        return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text, reasoning_content=thinking),
                                                        finish_reason=finish)], usage=None)
    with tracing.turn("q", "s", "r"):
        stream = tracing.record_llm("m", {"messages": [], "stream": True},
                                    lambda: iter([chunk(thinking="Nghĩ "), chunk(thinking="kỹ"), chunk("Đáp "), chunk("án", finish="stop")]))
        assert "".join(part.choices[0].delta.content for part in stream) == "Đáp án"  # what the caller reads: unchanged
    assert json.loads(attr(finished()["llm"], "output")) == {"reasoning": "Nghĩ kỹ", "content": "Đáp án"}


def test_a_plain_reply_stays_plain_text(spans):
    finished = spans()
    with tracing.turn("q", "s", "r"):
        tracing.record_llm("m", {"messages": []}, lambda: completion("Chỉ có chữ"))
    assert attr(finished()["llm"], "output") == "Chỉ có chữ"


def test_secrets_never_reach_the_trace(spans):
    finished = spans()
    secret = "sk-proj-" + "A1b2C3d4" * 4
    with tracing.turn(f"khóa của em là {secret}", "s", "r") as root:
        tool = tracing.start("connect", as_type="tool", input=tracing.content(
            {"api_key": "abcdef123456", "headers": {"Authorization": "Bearer abc.def.ghi.jkl"}, "day": "2026-12-17"}))
        tool.end(output=tracing.content({"token": "xyz987654", "note": "password=hunter2hunter"}))
        tracing.finish(root, {"answer": "ok", "citations": [], "actions": []})
    found = finished()
    texts = json.dumps({name: dict(span.attributes) for name, span in found.items()}, ensure_ascii=False, default=str)
    for leaked in (secret, "abcdef123456", "abc.def.ghi.jkl", "xyz987654", "hunter2hunter"):
        assert leaked not in texts, leaked
    sent = json.loads(attr(found["connect"], "input"))
    assert sent == {"api_key": tracing.REDACTED, "headers": {"Authorization": tracing.REDACTED}, "day": "2026-12-17"}


def test_work_carried_to_another_thread_stays_in_the_turns_trace(spans):
    finished = spans()
    with tracing.turn("q", "session-7", "r"):
        work = tracing.carried("memory-after-turn", lambda: tracing.record_llm("m", {"messages": []},
                                                                                lambda: completion("{}"), name="review"))
    thread = threading.Thread(target=work)
    thread.start()
    thread.join()
    found = finished()
    turn, background, call = found["chat-turn"], found["memory-after-turn"], found["review"]
    assert background.context.trace_id == call.context.trace_id == turn.context.trace_id
    assert background.parent.span_id == turn.context.span_id and call.parent.span_id == background.context.span_id
    assert call.attributes.get("session.id") == "session-7"


def test_an_unrelated_thread_without_carried_starts_its_own_trace(spans):
    """Why ``carried`` exists: a plain thread loses the turn (the memory review's traces before this fix)."""
    finished = spans()
    with tracing.turn("q", "s", "r"):
        thread = threading.Thread(target=lambda: tracing.record_llm("m", {"messages": []}, lambda: completion("{}"),
                                                                    name="lost"))
        thread.start()
        thread.join()
    found = finished()
    assert found["lost"].context.trace_id != found["chat-turn"].context.trace_id


def test_a_call_to_the_mcp_server_nests_under_the_tool_that_made_it(spans):
    finished = spans()
    with tracing.turn("q", "s", "r"):
        tool = tracing.start("mcp__system__school_week", as_type="tool")
        with tracing.within(tool):
            answer = server_link.call("school_week", {"day": "2026-12-10"})
        tool.end()
    found = finished()
    assert not answer["failed"]
    call = found["mcp_servers/school_week"]
    assert call.parent.span_id == found["mcp__system__school_week"].context.span_id
    assert "2026-12-10" in attr(call, "input") and attr(call, "output")


def test_a_span_of_the_web_framework_is_no_parent(spans):
    """Outside a turn too (POST /retrieval, a model check): an observation started under a span Langfuse does not
    export (FastAPI's request span, a caller's traceparent) is a root, not the child of a parent that never arrives."""
    from opentelemetry import trace as otel_trace
    from opentelemetry.sdk.trace import TracerProvider
    finished = spans()
    foreign = TracerProvider().get_tracer("fastapi")
    with foreign.start_as_current_span("POST /retrieval"):
        with tracing.observe("regulations-search", as_type="retriever"):
            tracing.record_llm("m", {"messages": []}, lambda: completion("x"))
        with tracing.turn("q", "s", "r"):
            pass
        assert otel_trace.get_current_span().name == "POST /retrieval"  # the framework's own span is left as it was
    found = finished()
    assert found["regulations-search"].parent is None and found["chat-turn"].parent is None
    assert found["llm"].parent.span_id == found["regulations-search"].context.span_id
