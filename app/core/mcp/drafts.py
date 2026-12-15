"""Drafting tools as MCP write tools (docs/mcp_plan.md M3; ``Skill.draft_api_tools``).

``POST /v1/drafts/<skill id>/<tool>`` runs the tool (it only builds a TaskAgent intent) and hands the intent to the
TaskAgent in a hidden chat session of its own, exactly as a forced chat command does (``FORCED_INTENT``): the
TaskAgent checks it and drafts, nothing is written. The answer is the draft's preview (the chat card's text) and, when
a draft waits, its ``draft_id`` / ``draft_hash``.

The MCP request then waits on the MCP page (``protocol.call_tool``, ``approvals``). «Cho phép một lần» there calls
``confirm``: the TaskAgent's own confirmation with ``control="confirm"`` and the draft's hash, as the chat card's
button sends it, so the TaskAgent checks again, runs, and writes its receipt. «Từ chối» calls ``cancel``. A run that
stops for the student (a class registration: QLĐT sign-in, then reCAPTCHA) keeps its confirmed task: ``confirm`` says
``more``, and each «Tiếp tục» on the page is ``resume``, the "tiếp tục" the student would type in the chat.

The hidden turn's question is the tool's name and arguments: the TaskAgent keeps only the class codes that appear in
the request's words (code evidence), and here the caller's arguments are those words.

A hidden session records no chat message (``task_agent.RECORD_MESSAGES``), so it is never listed among the
conversations. Its state and receipts are deleted once the call ends (nothing to approve, run, declined) or, for a call
nobody answered, by ``sweep`` (the MCP page's polling) once the wait is over; after a restart a leftover only holds an
unconfirmed draft that nobody can reach.
"""
import json
import re
import threading
import time
from contextlib import contextmanager
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from starlette.concurrency import run_in_threadpool

from app import chat_store
from app.core.http_guard import require_local_json
from app.core.mcp import approvals
from app.core.skills.api import AgentTool, ToolRetry, ToolStop
from app.core.tasks import task_agent
from app.core.tasks.intent_schema import Intent
from app.schemas import ChatRequest
from skills import registry

PREFIX = "/v1/drafts"
# The chat card's last line names the chat card's buttons ("Bấm «Cho phép một lần» bên dưới để lưu …",
# confirmations.button_wording) or what to type; on the MCP page the student presses the page's own «Cho phép một
# lần» instead, so that line is left out of the preview.
CHAT_HINT = re.compile(r"\n+(?:Nhắn ['‘“]|Bấm «)[^\n]*$")
router = APIRouter(tags=["skill drafts"])
_hidden: dict[str, float] = {}  # hidden session → when its draft was made (monotonic)
_busy: set[str] = set()  # hidden sessions whose draft runs now (confirm)
_lock = threading.Lock()


@contextmanager
def _hidden_turn(intent=None):
    forced = task_agent.FORCED_INTENT.set(intent)
    quiet = task_agent.RECORD_MESSAGES.set(False)
    try:
        yield
    finally:
        task_agent.RECORD_MESSAGES.reset(quiet)
        task_agent.FORCED_INTENT.reset(forced)


def forget(session: str) -> None:
    with _lock:
        _hidden.pop(session, None)
    chat_store.delete_conversation(session)


def sweep() -> None:
    """Delete the hidden sessions of calls whose wait is over (the MCP request returned «không duyệt kịp»)."""
    limit = time.monotonic() - approvals.WAIT_SECONDS - 60
    open_calls = approvals.sessions_in_use()
    with _lock:
        stale = [session for session, made in _hidden.items()
                 if made < limit and session not in _busy and session not in open_calls]
    for session in stale:
        forget(session)


def path_of(skill, tool: AgentTool) -> str:
    return f"{PREFIX}/{skill.id}/{tool.name}"


def _actions(response) -> list[dict]:
    return [action if isinstance(action, dict) else action.model_dump(mode="json") for action in response.actions]


def make(tool: AgentTool, arguments) -> dict:
    """``{"text", "data"}``: the TaskAgent's preview, and ``data.draft`` when a draft waits for «Cho phép một lần»."""
    try:
        drafted = tool.run(arguments)
    except (ToolRetry, ToolStop) as refused:
        raise HTTPException(409, str(refused)) from None
    if drafted.intent is None:
        raise HTTPException(409, "Tool này chỉ mở thẻ trong chat, không lập bản nháp qua MCP.")
    sweep()
    session = str(uuid4())
    words = json.dumps(arguments.model_dump(mode="json", exclude_none=True), ensure_ascii=False)
    request = ChatRequest(question=f"[MCP] {tool.name} {words}"[:3900], session_id=session, request_id=uuid4())
    with _hidden_turn(drafted.intent):
        response = task_agent.agent.handle(request)
    if response is None:
        forget(session)
        raise HTTPException(409, "Ý định này không phải một tác vụ lập nháp được.")
    confirm = next((action for action in _actions(response) if action.get("type") == "confirm_draft"), None)
    draft = None
    if confirm:
        draft = {"session_id": session, "draft_id": confirm["draft_id"], "draft_hash": confirm.get("draft_hash"),
                 "expires_at": confirm.get("expires_at"), "confirm_label": confirm.get("confirm_label") or "Xác nhận",
                 "danger": bool(confirm.get("danger"))}
    if draft:
        with _lock:
            _hidden[session] = time.monotonic()
    else:
        forget(session)  # a question back, or a connection to make first: nothing waits
    text = CHAT_HINT.sub("", response.answer) if draft else response.answer
    return {"text": text, "data": {"status": response.task_status, "draft": draft, "record": drafted.record}}


def _control(draft: dict, control: str):
    request = ChatRequest(question="Cho phép một lần" if control == "confirm" else "Hủy", session_id=draft["session_id"],
                          request_id=uuid4(), draft_id=draft["draft_id"], control=control,
                          draft_hash=draft.get("draft_hash"))
    with _hidden_turn():
        return task_agent.agent.handle(request)


def _continue(draft: dict):
    request = ChatRequest(question="tiếp tục", session_id=draft["session_id"], request_id=uuid4())
    with _hidden_turn(Intent(action="resume")):
        return task_agent.agent.handle(request)


def waits(session: str) -> bool:
    """A confirmed task still held: the run stopped for the student (QLĐT sign-in, reCAPTCHA, a busy portal)."""
    pending = chat_store.get_state(session).get("pending") or {}
    return bool(pending.get("confirmed"))


def _step(draft: dict, run) -> dict:
    """One step of a confirmed draft: ``{"text", "status", "more"}``; the hidden session goes once nothing waits."""
    session = draft["session_id"]
    with _lock:
        _busy.add(session)
    more = False
    try:
        response = run(draft)
        more = response is not None and waits(session)
    finally:
        with _lock:
            _busy.discard(session)
            _hidden[session] = time.monotonic()
        if not more:
            forget(session)
    if response is None:
        return {"text": "Không còn bản nháp này; chưa thực hiện gì.", "status": "needs_information", "more": False}
    return {"text": response.answer, "status": response.task_status, "more": more}


def confirm(draft: dict) -> dict:
    """«Cho phép một lần» on the MCP page: the TaskAgent checks the draft again, runs it and keeps the receipt."""
    return _step(draft, lambda item: _control(item, "confirm"))


def resume(draft: dict) -> dict:
    """«Tiếp tục» on the MCP page after the student signed in or ticked reCAPTCHA: "tiếp tục", as typed in the chat."""
    return _step(draft, _continue)


def cancel(draft: dict) -> None:
    """«Từ chối»: the draft is dropped as by the chat card's Hủy (best effort: nothing was done either way)."""
    try:
        _control(draft, "cancel")
    except Exception:  # noqa: BLE001 - declining must not fail because the hidden draft is already gone
        pass
    forget(draft["session_id"])


def _endpoint(tool: AgentTool):
    async def endpoint(arguments: tool.arguments) -> dict:  # type: ignore[valid-type]
        return jsonable_encoder(await run_in_threadpool(make, tool, arguments))

    endpoint.__name__ = f"draft_{tool.name}"
    endpoint.__doc__ = tool.description
    return endpoint


for _skill, _tool in registry.draft_api_tools():
    router.add_api_route(
        path_of(_skill, _tool), _endpoint(_tool), methods=["POST"], dependencies=[Depends(require_local_json)],
        summary=f"{_skill.name}: {_tool.name} (bản nháp)", operation_id=f"draft_{_skill.id.replace('-', '_')}_{_tool.name}",
        openapi_extra={"x-draft": True})
