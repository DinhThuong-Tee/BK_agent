"""Progress of a chat turn for the stream: status lines ("Đang tìm trong quy chế…"), typed steps, the answer text as it
is written, and the student's Dừng (docs/desktop_agent_plan.md, bước 3).

POST /v1/chat/stream runs the chat pipeline with a sink installed; the pipeline calls ``report`` at its slow steps
and ``answer_text`` while the answer model writes. Without a sink (POST /v1/chat, tests, evals, the Telegram worker)
both do nothing, so callers never check whether anyone is listening; ``listening`` is for the one caller that would
ask the model differently (streamed) when someone is.

Steps: with a ``Turn`` installed, each ``report`` closes the step before it and opens a new one, and the sink also
gets a ``("step", {...})`` event. ``steps`` is the turn's list as it is saved with the answer, so a conversation opened
again shows what was done. Kinds: ``tool_call`` (a step of the pipeline or one tool of the agent loop),
``approval_request`` (the answer waits for Cho phép / Từ chối) and ``plan`` (the agent's plan for a turn of several
steps, on the main path: ``plan``).

Titles say what this turn actually did, built from its own data, not a fixed sentence per stage (owner, 2026-11-30):
"Tra cứu quy chế sinh viên: “điều kiện tốt nghiệp”", "Đọc lịch 01/12–07/12". ``detail`` adds what the step found once it is
known ("5 đoạn từ 2 văn bản: Quy chế đào tạo…", "3 lịch"): counts and document names, never the student's own data
(no event names, grades or file text). The chat shows only "Đang suy nghĩ…" while the turn runs, and the steps,
collapsed, under the finished answer (web/src/chat/Steps.tsx). A step that took ``SLOW_MS`` or more carries ``ms``; a
read the agent's tool refused is closed ``failed`` with the tool's own words (``failed``), and the run goes on.

Stopping: ``checkpoint`` raises ``Stopped`` once the student pressed Dừng. Callers put checkpoints only where nothing
has been written yet (before the request is claimed, before the answer model, between agent steps), never inside an
external write, so a stopped turn leaves no half-done record. ``Stopped`` is a BaseException, like asyncio's
CancelledError, so the pipeline's ``except Exception`` fallbacks do not turn it into an error reply. A slow read
between two such places (a model call, a search) runs through ``interruptible``, so Dừng ends it at once and the
student can send the next message without waiting for it.
"""
from __future__ import annotations

import contextvars
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, TypeVar

from app.core import tracing

Sink = Callable[[str, Any], None]  # (kind, payload): "status" (text), "answer" (text) or "step" (a step dict)
_sink: ContextVar[Sink | None] = ContextVar("chat_progress_sink", default=None)
APPROVAL_TITLE = "Chờ bạn duyệt"
SLOW_MS = 1000  # a step this long or longer shows its time in the chat; quicker ones do not
T = TypeVar("T")


class Stopped(BaseException):
    """The student pressed Dừng; raised at a checkpoint, before anything of the turn is written."""


class Turn:
    """The steps of one streamed turn and its stop switch (one per request_id, see chat_api.RUNNING)."""

    def __init__(self) -> None:
        self.steps: list[dict] = []
        self.stop = threading.Event()
        self.model: str | None = None  # the source and model that answered (model_router), shown under the answer
        self.resumable = False  # a stopped turn kept work that "tiếp tục" continues (keep_for_resume)
        self.trace_url: str | None = None  # the turn's trace in a local Langfuse (tracing.trace_url)
        self._started = 0.0  # when the running step began (time.monotonic)
        self._lock = threading.Lock()

    def begin(self, title: str, kind: str = "tool_call", detail: str | None = None) -> list[dict]:
        """Close the running step and open ``title``; returns the steps that changed, for the stream."""
        with self._lock:
            changed = self._close("done")
            step = {"id": len(self.steps) + 1, "kind": kind, "title": title[:200], "state": "running"}
            if detail:
                step["detail"] = detail[:300]
            self.steps.append(step)
            self._started = time.monotonic()
            return [*changed, dict(step)]

    def describe(self, detail: str) -> list[dict]:
        """Set what the running step found; returns it for the stream ([] when no step runs)."""
        with self._lock:
            if not self.steps or self.steps[-1]["state"] != "running" or not detail:
                return []
            self.steps[-1]["detail"] = detail[:300]
            return [dict(self.steps[-1])]

    def fail(self, reason: str) -> list[dict]:
        """Close the running step as failed, with the tool's own words; returns it for the stream."""
        with self._lock:
            changed = self._close("failed")
            if changed and reason:
                self.steps[-1]["detail"] = changed[0]["detail"] = reason[:300]
            return changed

    def _close(self, state: str) -> list[dict]:
        if self.steps and self.steps[-1]["state"] == "running":
            step = self.steps[-1]
            step["state"] = state
            took = int((time.monotonic() - self._started) * 1000)
            if took >= SLOW_MS:
                step["ms"] = took
            return [dict(step)]
        return []

    def snapshot(self, actions: Iterable[dict] | None = None, final: str = "done") -> list[dict]:
        """The steps as saved with the answer: nothing left running, plus "Chờ bạn duyệt" for a draft to confirm."""
        with self._lock:
            steps = [dict(step) for step in self.steps]
            took = int((time.monotonic() - self._started) * 1000)
        if steps and steps[-1]["state"] == "running":
            steps[-1]["state"] = final
            if took >= SLOW_MS:
                steps[-1]["ms"] = took
        if any(isinstance(action, dict) and action.get("type") == "confirm_draft" for action in actions or ()):
            steps.append({"id": len(steps) + 1, "kind": "approval_request", "title": APPROVAL_TITLE, "state": "waiting"})
        return steps


_turn: ContextVar[Turn | None] = ContextVar("chat_progress_turn", default=None)


def _send(kind: str, payload: Any) -> None:
    sink = _sink.get()
    if sink is None:
        return
    try:
        sink(kind, payload)
    except Exception:  # noqa: BLE001 - progress must never break the answer
        pass


def report(text: str, detail: str | None = None) -> None:
    """A step of this turn: ``text`` names what it does with this turn's data ("Tra cứu quy chế sinh viên: “…”")."""
    _send("status", text)
    tracing.step(text)
    turn = _turn.get()
    if turn is not None:
        for step in turn.begin(text, detail=detail):
            _send("step", step)


ANSWER_TITLE = "Soạn câu trả lời"
_answer_title: ContextVar[str | None] = ContextVar("chat_progress_answer_title", default=None)


@contextmanager
def answer_titled(title: str | None) -> Iterator[None]:
    """The answer step's line within: the agent's own for its finish ("Giải thích điều kiện tốt nghiệp")."""
    token = _answer_title.set(title or None)
    try:
        yield
    finally:
        _answer_title.reset(token)


def answer_title() -> str:
    """The line of the step that writes the answer: the agent's (answer_titled), else "Soạn câu trả lời"."""
    return _answer_title.get() or ANSWER_TITLE


def plan(items: list[str]) -> None:
    """The agent's plan for this turn, as one step of kind ``plan`` ("Kế hoạch: Đọc lịch → Tìm giờ trống → …"): what it
    means to do, not what it did; the tool steps that follow are the record."""
    title = 'Kế hoạch: ' + ' → '.join(' '.join(item.split()) for item in items)
    _send("status", title)
    tracing.step(title)
    turn = _turn.get()
    if turn is not None:
        for step in turn.begin(title, kind="plan"):
            _send("step", step)


def failed(reason: str) -> None:
    """The running step's read failed or was refused (the tool's own words, never upstream error text): it shows as
    failed under the answer, and the next ``report`` opens the step after it."""
    turn = _turn.get()
    if turn is not None:
        for step in turn.fail(reason):
            _send("step", step)


def note_trace(url: str | None) -> None:
    """This turn's trace in a local Langfuse, saved with the answer (``with_steps``) for the chat's «Mở trace»."""
    turn = _turn.get()
    if turn is not None and url:
        turn.trace_url = url


def detail(text: str) -> None:
    """What the running step found ("5 đoạn từ 2 văn bản", "3 lịch"): counts and names, never the student's data."""
    tracing.step_detail(text)
    turn = _turn.get()
    if turn is not None:
        for step in turn.describe(text):
            _send("step", step)


def quoted(text: str, limit: int = 60) -> str:
    """The student's words, short, for a step title: “điều kiện tốt nghiệp là gì”."""
    words = " ".join((text or "").split())
    return "“" + (words if len(words) <= limit else words[:limit].rsplit(" ", 1)[0] + "…") + "”"


def answer_text(snapshot: str) -> None:
    """Everything of the answer that may be shown so far (already cleaned); "" starts over (a fallback model)."""
    _send("answer", snapshot)


def listening() -> bool:
    return _sink.get() is not None


def checkpoint() -> None:
    """Stop here if the student pressed Dừng. Only call it where nothing of the turn has been written yet."""
    turn = _turn.get()
    if turn is not None and turn.stop.is_set():
        raise Stopped()


def keep_for_resume() -> None:
    """This turn stopped (Dừng, a failed model) but kept work that "tiếp tục" continues, such as an agent run's
    finished reads: its answer says so instead of "chưa lưu gì"."""
    turn = _turn.get()
    if turn is not None:
        turn.resumable = True


def resumable() -> bool:
    turn = _turn.get()
    return bool(turn is not None and turn.resumable)


STOP_POLL_SECONDS = 0.1


def interruptible(work: Callable[[], T]) -> T:
    """``work()``, but Dừng ends the wait at once instead of at the next checkpoint (a model call may take 30 s).

    Only for a slow step that writes nothing, placed where a checkpoint is allowed both before and after it (a model
    call, a regulations search, a read-only agent tool): Dừng there raises ``Stopped`` as a checkpoint would. The step
    runs in its own thread with this turn's context; once stopped it is left to finish and its result is dropped, so
    the turn (and the session's lock) ends while it runs. A streamed model answer also checks ``checkpoint`` between
    chunks, so a left read stops soon too. Outside a streamed turn this is a plain call."""
    turn = _turn.get()
    if turn is None:
        return work()
    checkpoint()
    done = threading.Event()
    outcome: dict[str, Any] = {}

    def run() -> None:
        try:
            outcome["value"] = work()
        except BaseException as error:  # noqa: BLE001 - handed to the waiting turn, or dropped once it stopped
            outcome["error"] = error
        finally:
            done.set()

    threading.Thread(target=contextvars.copy_context().run, args=(run,), name="chat-step", daemon=True).start()
    while not done.wait(STOP_POLL_SECONDS):
        if turn.stop.is_set():
            raise Stopped()
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]


def steps(actions: Iterable[dict] | None = None, final: str = "done") -> list[dict]:
    """The current turn's steps as saved with its answer; [] outside a streamed turn. ``final`` is the state of a step
    still running: "stopped" when the turn ended there (its model failed)."""
    turn = _turn.get()
    return turn.snapshot(actions, final=final) if turn is not None else []


def note_model(label: str) -> None:
    """The model router's last answering source for this turn ("Groq · llama-3.3-70b-versatile")."""
    turn = _turn.get()
    if turn is not None:
        turn.model = label[:120]


def with_steps(payload: dict, final: str = "done") -> dict:
    """An answer dict to save (receipt, history) with the turn's steps (and answering model) added when known."""
    found = steps(payload.get("actions"), final)
    turn = _turn.get()
    extra = {"steps": found} if found else {}
    if turn is not None and turn.model:
        extra["answered_by"] = turn.model
    if turn is not None and turn.trace_url:
        extra["trace_url"] = turn.trace_url
    return {**payload, **extra} if extra else payload


@contextmanager
def reporting_to(sink: Sink, turn: Turn | None = None) -> Iterator[None]:
    token = _sink.set(sink)
    turn_token = _turn.set(turn)
    try:
        yield
    finally:
        _turn.reset(turn_token)
        _sink.reset(token)
