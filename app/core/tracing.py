"""One Langfuse trace per chat turn: start → agent init → each model call → each tool → the answer (docs/tracing.md).

Off unless ``.env`` has LANGFUSE_ENABLED=true and the project's two keys. The owner runs Langfuse on this machine
(scripts/langfuse_local.py, http://localhost:3000); there the trace carries everything (the question, the prompts sent
to each model and what came back, each tool's arguments and result, the answer), because it never leaves the machine.
Sent anywhere else (Langfuse Cloud), only names, models, timings, token counts and sizes go, never text or the
student's data, unless LANGFUSE_CAPTURE_CONTENT=true says otherwise.

The trace of a turn (``turn``, around the chat pipeline in chat_api):
- ``chat-turn`` (agent): input the student's message, output the answer, status, actions and citations; the
  conversation is the Langfuse session;
- ``agent-init``: from the start until the first step (what the turn was given: model choice, attachment, command);
- one span per step the chat shows (``progress.report``), with the step's detail;
- inside them, in time order: each model call (generation: model, messages, reply, the model's reasoning and tool
  calls, tokens; recorded where the client sends it, ``traced``/``record_llm``), each agent tool (``tool``; what
  runs inside a tool, such as its call to the mcp_servers process or the regulations search, nests under it:
  ``within``), the regulations search (retriever);
- the memory work started after the turn (``carried``) nests in the same trace, so a conversation leaves no trace
  outside its session.

A failure (a model call, a tool) is level ERROR with its message; secrets (keys, tokens, passwords, bearer headers)
are replaced before anything is sent (``redact``). Tracing never changes or breaks a turn: every Langfuse call is
guarded, and without a trace every helper is a no-op.
"""
from __future__ import annotations

import contextvars
import json
import logging
import os
import re
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)
TEXT_LIMIT = 20_000  # characters of one input or output kept in the trace

_lock = threading.Lock()
_client: Any = None
_client_key: tuple | None = None
_call_name: ContextVar[str | None] = ContextVar("tracing_call_name", default=None)
_turn: ContextVar["_Turn | None"] = ContextVar("tracing_turn", default=None)


def _settings():
    from app.core.settings import settings
    return settings


def base_url() -> str:
    return os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_HOST") or "https://cloud.langfuse.com"


def enabled() -> bool:
    return bool(_settings().langfuse_enabled and os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def full_content() -> bool:
    """Text and data go into the trace only when Langfuse runs on this machine (or the owner says so)."""
    explicit = os.getenv("LANGFUSE_CAPTURE_CONTENT", "").strip().lower()
    if explicit in ("true", "false"):
        return explicit == "true"
    return (urlparse(base_url()).hostname or "") in ("localhost", "127.0.0.1", "::1")


def client():
    """The Langfuse client, made once per key and address; None when tracing is off or cannot start."""
    global _client, _client_key
    if not enabled():
        return None
    key = (os.getenv("LANGFUSE_PUBLIC_KEY"), os.getenv("LANGFUSE_SECRET_KEY"), base_url())
    with _lock:
        if _client is None or _client_key != key:
            try:
                from langfuse import Langfuse
                _client = Langfuse(public_key=key[0], secret_key=key[1], base_url=key[2], environment="bk-agent")
                _client_key = key
            except Exception as exc:  # noqa: BLE001 - a missing package or bad setting must not stop the chat
                logger.warning("Langfuse tracing unavailable: %s", type(exc).__name__)
                return None
        return _client


_project: dict[str, str | None] = {}  # base url → Langfuse project id, looked up once in the background


def local_server() -> bool:
    """Langfuse runs on this machine: the only place the chat links to (a trace there may carry full text)."""
    return (urlparse(base_url()).hostname or "") in ("localhost", "127.0.0.1", "::1")


def _look_up_project(lf: Any, base: str) -> None:
    try:
        found = lf.api.projects.get()
        _project[base] = found.data[0].id if found.data else None
    except Exception:  # noqa: BLE001 - Langfuse down: no link this time, asked again on a later turn
        _project.pop(base, None)


def trace_url() -> str | None:
    """The current turn's trace in a local Langfuse (``project/<id>/traces/<trace id>``), or None: tracing off,
    Langfuse elsewhere, or the project id not known yet. Never waits on the network inside a turn: the project id is
    asked for once in a background thread, so the first turn after a start may have no link."""
    lf = client()
    if lf is None or not local_server():
        return None
    base = base_url().rstrip("/")
    try:
        trace_id = lf.get_current_trace_id()
    except Exception:  # noqa: BLE001
        return None
    if base not in _project:
        _project[base] = None
        threading.Thread(target=_look_up_project, args=(lf, base), name="langfuse-project", daemon=True).start()
        return None
    project = _project.get(base)
    return f"{base}/project/{project}/traces/{trace_id}" if project and trace_id else None


def flush() -> None:
    if _client is not None:
        try:
            _client.flush()
        except Exception:  # noqa: BLE001
            pass


def shutdown() -> None:
    """At the app's end (app/main.py lifespan): send what is left, then stop the exporter."""
    if _client is not None:
        try:
            _client.shutdown()
        except Exception:  # noqa: BLE001
            pass


# --- secrets -----------------------------------------------------------------------------------------------------

REDACTED = "[đã che]"
_SECRET_KEY = re.compile(r"(^|[_\-])(api[_\-]?key|secret|client[_\-]secret|password|passwd|pwd|token|access[_\-]token|"
                         r"refresh[_\-]token|id[_\-]token|authorization|cookie|set[_\-]cookie|x[_\-]bk[_\-]agent[_\-]key)$",
                         re.IGNORECASE)
_SECRET_TEXT = [
    (re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=\-]{8,}", re.IGNORECASE), r"\1 " + REDACTED),
    (re.compile(r"\b(sk|pk|rk)-(lf-|proj-|ant-)?[A-Za-z0-9_\-]{12,}"), REDACTED),
    (re.compile(r"\bya29\.[A-Za-z0-9_\-]{10,}"), REDACTED),               # Google OAuth access token
    (re.compile(r"\b1//[A-Za-z0-9_\-]{20,}"), REDACTED),                    # Google OAuth refresh token
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"), REDACTED),
    (re.compile(r"\b\d{8,10}:[A-Za-z0-9_\-]{30,}"), REDACTED),               # Telegram bot token
    (re.compile(r"(?i)\b((?:api[_\-]?key|token|password|secret)\s*[=:]\s*)[^\s&\"',;]{6,}"), r"\1" + REDACTED),
]


def redact(value: Any) -> Any:
    """``value`` with secrets replaced: the values of secret-named keys, and key- or token-shaped text anywhere."""
    if isinstance(value, str):
        for pattern, replacement in _SECRET_TEXT:
            value = pattern.sub(replacement, value)
        return value
    if isinstance(value, dict):
        return {key: REDACTED if isinstance(key, str) and _SECRET_KEY.search(key) and value[key] not in (None, "")
                else redact(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    return value


def failure(exc: BaseException) -> str:
    """A failure's status message: its type, and its own words (secrets out) when the trace may carry text."""
    name = type(exc).__name__
    text = str(exc).strip()
    if not text or not full_content():
        return name
    return f"{name}: {redact(text)[:500]}"


def _cut(value: Any) -> Any:
    if isinstance(value, str):
        return value if len(value) <= TEXT_LIMIT else value[:TEXT_LIMIT] + f"… (+{len(value) - TEXT_LIMIT} ký tự)"
    if isinstance(value, dict):
        return {key: _cut(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_cut(item) for item in value]
    return value


def content(value: Any) -> Any:
    """``value`` (secrets out, cut to size) when the trace may carry text and data; None otherwise."""
    return _cut(redact(value)) if full_content() else None


class _Observation:
    """A started observation, or nothing (tracing off): ``update``/``end`` are always safe to call."""

    def __init__(self, raw: Any = None):
        self.raw = raw

    def __bool__(self) -> bool:
        return self.raw is not None

    def update(self, **fields: Any) -> None:
        if self.raw is None:
            return
        try:
            self.raw.update(**{key: value for key, value in fields.items() if value is not None})
        except Exception:  # noqa: BLE001
            pass

    def end(self, **fields: Any) -> None:
        if self.raw is None:
            return
        self.update(**fields)
        try:
            self.raw.end()
        except Exception:  # noqa: BLE001
            pass
        self.raw = None

    def child(self, name: str, as_type: str = "span", **fields: Any) -> "_Observation":
        if self.raw is None:
            return _Observation()
        try:
            return _Observation(self.raw.start_observation(
                name=name, as_type=as_type, **{key: value for key, value in fields.items() if value is not None}))
        except Exception:  # noqa: BLE001
            return _Observation()


NOTHING = _Observation()


class _Turn:
    def __init__(self, root: _Observation):
        self.root = root
        self.step = root.child("agent-init")

    def begin(self, title: str) -> None:
        self.step.end()
        self.step = self.root.child(title[:200])

    def detail(self, text: str) -> None:
        self.step.update(output=text[:300])


LANGFUSE_SCOPE = "langfuse-sdk"  # the OpenTelemetry scope of Langfuse's own spans


def _foreign_parent() -> bool:
    """The current span is not one of ours: FastAPI's own request span (FastAPI 0.165+ opens one per request with
    the global tracer provider, which Langfuse sets once its client exists), or a ``traceparent`` a caller sent.
    Langfuse does not export such spans, so an observation under one points at a parent that never arrives: the
    turns after the first of a conversation lost their root that way."""
    try:
        from opentelemetry import trace as otel_trace
        span = otel_trace.get_current_span()
        if not span.get_span_context().is_valid:
            return False
        scope = getattr(span, "instrumentation_scope", None) or getattr(span, "_instrumentation_scope", None)
        return getattr(scope, "name", None) != LANGFUSE_SCOPE
    except Exception:  # noqa: BLE001
        return False


@contextmanager
def _root(always: bool = False) -> Iterator[None]:
    """No current span while the block runs (``always``, or when the current one is foreign): what starts in it is
    the root of a trace of its own."""
    token = None
    if always or _foreign_parent():
        try:
            from opentelemetry import context as otel_context
            from opentelemetry import trace as otel_trace
            token = otel_context.attach(otel_trace.set_span_in_context(otel_trace.INVALID_SPAN))
        except Exception:  # noqa: BLE001
            token = None
    try:
        yield
    finally:
        if token is not None:
            try:
                from opentelemetry import context as otel_context
                otel_context.detach(token)
            except Exception:  # noqa: BLE001
                pass


def start(name: str, as_type: str = "span", **fields: Any) -> _Observation:
    """An observation under the current one (the turn, a step, the agent run), ended by the caller with ``end``."""
    lf = client()
    if lf is None:
        return NOTHING
    try:
        with _root():
            return _Observation(lf.start_observation(
                name=name, as_type=as_type, **{key: value for key, value in fields.items() if value is not None}))
    except Exception:  # noqa: BLE001
        return NOTHING


@contextmanager
def observe(name: str, as_type: str = "span", **fields: Any) -> Iterator[_Observation]:
    """An observation that is current while the block runs, so model calls and tools inside nest under it."""
    with _root():  # a foreign current span (FastAPI's request span) is no parent; contexts unwind in order
        lf = client()
        manager = raw = None
        if lf is not None:
            try:
                manager = lf.start_as_current_observation(
                    name=name, as_type=as_type, **{key: value for key, value in fields.items() if value is not None})
                raw = manager.__enter__()
            except Exception:  # noqa: BLE001
                manager = raw = None
        observation = _Observation(raw)
        try:
            yield observation
        except BaseException as exc:  # progress.Stopped too: the trace says how the turn ended
            stopped = type(exc).__name__ == "Stopped"  # Dừng; a failed model (ModelFailed) is an error
            observation.update(level="WARNING" if stopped else "ERROR", status_message=failure(exc))
            _exit(manager, None)
            raise
        else:
            _exit(manager, None)


def _exit(manager: Any, exc: BaseException | None) -> None:
    if manager is None:
        return
    try:
        manager.__exit__(None, None, None)
    except BaseException:  # noqa: BLE001 - closing a span must never replace the turn's own outcome
        pass


@contextmanager
def within(observation: "_Observation") -> Iterator[None]:
    """``observation`` (started with ``start``) is the current one while the block runs: what happens inside (a call
    to the mcp_servers process, a search, a model call) nests under it instead of beside it."""
    span = getattr(observation.raw, "_otel_span", None)
    if span is None:
        yield
        return
    try:
        from opentelemetry import trace as otel_trace
        manager = otel_trace.use_span(span, end_on_exit=False)
        manager.__enter__()
    except Exception:  # noqa: BLE001
        yield
        return
    try:
        yield
    finally:
        try:
            manager.__exit__(None, None, None)
        except Exception:  # noqa: BLE001
            pass


def carried(name: str, work):
    """``work`` for another thread, keeping this turn's trace and session: run there, it is a span ``name`` in the
    turn's trace (its model calls under it) instead of a trace of its own without a session. Steps of the chat are
    not touched from there."""
    context = contextvars.copy_context()

    def run(*args, **kwargs):
        def inside():
            _turn.set(None)
            with observe(name, as_type="chain", metadata={"background": True}):
                return work(*args, **kwargs)
        return context.run(inside)
    return run


@contextmanager
def turn(question: str, session_id: str | None, request_id: str | None, **given: Any) -> Iterator[_Observation]:
    """The trace of one chat turn; ``progress.report`` steps open spans in it (``step``)."""
    lf = client()
    if lf is None:
        yield NOTHING
        return
    with _root(always=True):  # each turn is a trace of its own, whatever span the web framework has open
        with _turn_trace(question, session_id, request_id, given) as root:
            yield root


@contextmanager
def _turn_trace(question: str, session_id: str | None, request_id: str | None, given: dict) -> Iterator[_Observation]:
    try:
        from langfuse import propagate_attributes
        attributes = propagate_attributes(session_id=session_id, user_id=os.getenv("LANGFUSE_USER_ID") or None,
                                          trace_name="chat-turn", tags=["chat"])
        attributes.__enter__()
    except Exception:  # noqa: BLE001
        attributes = None
    metadata = {"request_id": request_id, **{key: value for key, value in given.items() if value not in (None, "")}}
    try:
        with observe("chat-turn", as_type="agent", input=content({"question": question}), metadata=metadata) as root:
            state = _Turn(root)
            token = _turn.set(state)
            try:
                yield root
            finally:
                _turn.reset(token)
                state.step.end()
    finally:
        if attributes is not None:
            try:
                attributes.__exit__(None, None, None)
            except Exception:  # noqa: BLE001
                pass


def finish(root: _Observation, result: Any) -> None:
    """The turn's output: the answer and what came with it."""
    if not root:
        return
    try:
        data = result.model_dump(mode="json") if hasattr(result, "model_dump") else dict(result)
    except Exception:  # noqa: BLE001
        return
    actions = [item.get("type") for item in data.get("actions") or [] if isinstance(item, dict)]
    citations = data.get("citations") or []
    root.update(
        output=content({"answer": data.get("answer"), "citations": [
            {key: item.get(key) for key in ("source", "title", "section", "url")} for item in citations
            if isinstance(item, dict)]}),
        metadata={"task_status": data.get("task_status"), "generated_by": data.get("generated_by"),
                  "actions": actions, "citations": len(citations), "answer_chars": len(data.get("answer") or "")})


def step(title: str) -> None:
    """progress.report: the previous step ends and ``title`` begins."""
    state = _turn.get()
    if state is not None:
        state.begin(title)


def step_detail(text: str) -> None:
    state = _turn.get()
    if state is not None and text:
        state.detail(text)


@contextmanager
def naming(name: str) -> Iterator[None]:
    """The name model calls inside get in the trace ("intent", "agent-decide", "answer")."""
    token = _call_name.set(name)
    try:
        yield
    finally:
        _call_name.reset(token)


# --- model calls -------------------------------------------------------------------------------------------------

def _usage(usage: Any) -> dict[str, int] | None:
    """Tokens as Langfuse adds them up (every key counts toward the total): the cached part of the prompt and the
    reasoning part of the reply are their own keys, taken out of ``input``/``output``, and ``total`` is what the
    provider counted."""
    if usage is None:
        return None

    def number(value):
        return int(value) if isinstance(value, int) and not isinstance(value, bool) else None
    prompt, reply = number(getattr(usage, "prompt_tokens", None)), number(getattr(usage, "completion_tokens", None))
    cached = number(getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", None)) or 0
    reasoning = number(getattr(getattr(usage, "completion_tokens_details", None), "reasoning_tokens", None)) or 0
    found: dict[str, int] = {}
    if prompt is not None:
        found["input"] = max(prompt - cached, 0)
        if cached:
            found["input_cached_tokens"] = cached
    if reply is not None:
        found["output"] = max(reply - reasoning, 0)
        if reasoning:
            found["output_reasoning_tokens"] = reasoning
    if found and (prompt is not None or reply is not None):
        found["total"] = (prompt or 0) + (reply or 0)
    return found or None


def _reasoning(part: Any) -> str:
    """The model's reasoning in a message or a stream delta: ``reasoning_content`` (DeepSeek, Qwen, vLLM) or
    ``reasoning`` (OpenRouter, Ollama); also when the SDK keeps it among the extra fields."""
    for key in ("reasoning_content", "reasoning"):
        value = getattr(part, key, None)
        if value is None:
            value = (getattr(part, "model_extra", None) or {}).get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def _tool_calls(message: Any) -> list[dict] | None:
    calls = []
    for call in getattr(message, "tool_calls", None) or []:
        function = getattr(call, "function", None)
        arguments = getattr(function, "arguments", None)
        try:
            arguments = json.loads(arguments) if isinstance(arguments, str) else arguments
        except ValueError:
            pass
        calls.append({"id": getattr(call, "id", None), "name": getattr(function, "name", None), "arguments": arguments})
    return calls or None


def _output(text: Any, reasoning: str, tool_calls: list | None) -> Any:
    """A generation's output: the reply alone, or with the reasoning and tool calls that came with it."""
    if not reasoning and not tool_calls:
        return content(text)
    return content({key: value for key, value in (("reasoning", reasoning), ("content", text),
                                                  ("tool_calls", tool_calls)) if value})


def _parameters(request: dict) -> dict:
    keep = ("temperature", "top_p", "max_tokens", "reasoning_effort", "stream", "response_format")
    return {key: str(request[key]) if key == "response_format" else request[key] for key in keep if key in request}


def record_llm(model: str, request: dict, call, *, provider: str | None = None, name: str = "llm"):
    """Send ``request`` with ``call()`` and record it as a generation: messages, reply, tokens, time."""
    lf = client()
    if lf is None:
        return call()
    generation = start(_call_name.get() or name, as_type="generation", model=model,
                       input=content(request.get("messages")), model_parameters=_parameters(request),
                       metadata={"provider": provider} if provider else None)
    started = time.monotonic()
    try:
        response = call()
    except BaseException as exc:
        generation.end(level="ERROR", status_message=failure(exc))
        raise
    if request.get("stream"):
        return _Stream(response, generation, started)
    try:
        choice = response.choices[0]
        reasoning = _reasoning(choice.message)
        generation.end(output=_output(choice.message.content, reasoning, _tool_calls(choice.message)),
                       usage_details=_usage(getattr(response, "usage", None)),
                       metadata={"finish_reason": choice.finish_reason, "seconds": round(time.monotonic() - started, 2),
                                 "reasoning_chars": len(reasoning) or None})
    except Exception:  # noqa: BLE001 - an odd response shape is still returned to the caller untouched
        generation.end()
    return response


class _Stream:
    """A streamed reply passed through unchanged; the generation ends with the whole text when the stream does."""

    def __init__(self, response, generation: _Observation, started: float):
        self._response = response
        self._generation = generation
        self._started = started
        self._parts: list[str] = []
        self._thinking: list[str] = []
        self._usage = None
        self._finish = None

    def __iter__(self):
        try:
            for chunk in self._response:
                try:
                    if chunk.choices:
                        self._parts.append(chunk.choices[0].delta.content or "")
                        self._thinking.append(_reasoning(chunk.choices[0].delta))
                        self._finish = chunk.choices[0].finish_reason or self._finish
                    self._usage = getattr(chunk, "usage", None) or self._usage
                except Exception:  # noqa: BLE001
                    pass
                yield chunk
        except GeneratorExit:  # the reader stopped early (Dừng, or it had enough): not an error
            raise
        except BaseException as exc:
            self._generation.end(level="ERROR", status_message=failure(exc))
            raise
        finally:
            reasoning = "".join(self._thinking)
            self._generation.end(output=_output("".join(self._parts), reasoning, None), usage_details=_usage(self._usage),
                                 metadata={"finish_reason": self._finish, "streamed": True,
                                           "reasoning_chars": len(reasoning) or None,
                                           "seconds": round(time.monotonic() - self._started, 2)})

    def __getattr__(self, name):
        return getattr(self._response, name)


class traced:
    """An OpenAI client whose ``chat.completions.create`` calls are recorded (the .env path of llm.make_client)."""

    def __init__(self, inner):
        self._inner = inner
        self.chat = _Chat(inner)

    def with_options(self, **options):
        return traced(self._inner.with_options(**options))

    def __getattr__(self, name):
        return getattr(self._inner, name)


class _Chat:
    def __init__(self, inner):
        self.completions = _Completions(inner)


class _Completions:
    def __init__(self, inner):
        self._inner = inner

    def create(self, **request):
        return record_llm(str(request.get("model")), request, lambda: self._inner.chat.completions.create(**request))
