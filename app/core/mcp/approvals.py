"""Calls of a write tool waiting for the student (owner, 2026-12-09: each one is approved on the MCP page).

The MCP request that made the call waits (``wait``) while the page shows it with its tool, endpoint and arguments;
«Cho phép một lần» lets that one call through and nothing else, «Từ chối» refuses it. A call nobody answers within
``WAIT_SECONDS`` expires and is never sent later: the agent is told nothing was done. Process memory only: a restart
drops every waiting call, and none of them was sent.

A drafting tool's call (``draft``, docs/mcp_plan.md M3) carries the draft's ``preview``; approving it runs the draft
(``start`` → the TaskAgent's confirmation → ``finish`` with its ``outcome``) while the MCP request keeps waiting, so
the agent gets the receipt. A run that stops for the student (sign in to QLĐT, tick reCAPTCHA) leaves the call in
``CONTINUE``: the page shows the app's words and «Tiếp tục» (``resume`` → the next step → ``finish`` again) or «Dừng»;
nobody pressing either within ``CONTINUE_SECONDS`` expires it, with the last words kept for the agent.

The wait polls a shared record instead of an asyncio.Event, so the approval may arrive on another event loop or thread.
"""
from __future__ import annotations

import asyncio
import secrets
import threading
import time
from dataclasses import dataclass, field

WAIT_SECONDS = 180.0
CONTINUE_SECONDS = 900.0  # the portal keeps a confirmed registration's step for 15 minutes (task_registration)
POLL_SECONDS = 0.2
MAX_WAITING = 5

PENDING, RUNNING, CONTINUE = "pending", "running", "continue"  # waiting on the page, running, waiting for «Tiếp tục»
APPROVED, DECLINED, EXPIRED = "approved", "declined", "expired"  # ended
OPEN = (PENDING, RUNNING, CONTINUE)


class TooMany(Exception):
    """More calls wait than the page can sensibly show; the new one is refused, not queued."""


@dataclass
class Call:
    id: str
    server: str
    tool: str
    method: str
    path: str
    arguments: dict
    preview: str = ""
    draft: dict | None = None  # a drafting tool's draft (drafts.make): session_id, draft_id, draft_hash, danger…
    created: float = field(default_factory=time.time)
    status: str = PENDING
    outcome: dict | None = None  # the confirmed draft's receipt (drafts.confirm), or its last step's words
    continue_until: float = 0.0  # monotonic deadline of a CONTINUE

    def as_dict(self) -> dict:
        return {"id": self.id, "server": self.server, "tool": self.tool, "full_name": f"mcp__{self.server}__{self.tool}",
                "method": self.method, "path": self.path, "arguments": self.arguments, "created": self.created,
                "expires": self.created + WAIT_SECONDS, "preview": self.preview, "drafts": self.draft is not None,
                "danger": bool(self.draft and self.draft.get("danger")), "outcome": self.outcome,
                "status": self.status,
                "continue_expires": (time.time() + self.continue_until - time.monotonic()) if self.status == CONTINUE else None}


_calls: dict[str, Call] = {}
_lock = threading.Lock()


def ask(server: str, tool: str, method: str, path: str, arguments: dict, preview: str = "",
        draft: dict | None = None) -> Call:
    with _lock:
        if sum(call.status == PENDING for call in _calls.values()) >= MAX_WAITING:
            raise TooMany
        call = Call(secrets.token_hex(8), server, tool, method, path, dict(arguments), preview, draft)
        _calls[call.id] = call
    return call


def waiting() -> list[dict]:
    """Calls the page shows: waiting for the student, or running after «Cho phép một lần»."""
    with _lock:
        return [call.as_dict() for call in sorted(_calls.values(), key=lambda item: item.created) if call.status in OPEN]


def sessions_in_use() -> set[str]:
    """The hidden sessions of the drafts whose call is still open (drafts.sweep leaves them)."""
    with _lock:
        return {call.draft["session_id"] for call in _calls.values() if call.draft and call.status in OPEN}


def decide(call_id: str, approve: bool) -> dict:
    """The student's answer; KeyError when the call is unknown, already answered or expired."""
    with _lock:
        call = _calls.get(call_id)
        if call is None or call.status != PENDING or (approve and call.draft is not None):
            raise KeyError(call_id)  # a draft is approved through start/finish, which run it
        call.status = APPROVED if approve else DECLINED
        return call.as_dict()


def draft_of(call_id: str) -> dict | None:
    """The waiting call's draft, or None for a plain write call; KeyError when nothing waits under that id."""
    with _lock:
        call = _calls.get(call_id)
        if call is None or call.status != PENDING:
            raise KeyError(call_id)
        return call.draft


def start(call_id: str) -> Call:
    """«Cho phép một lần» on a draft: the call runs once (no second click, no expiry while it runs)."""
    with _lock:
        call = _calls.get(call_id)
        if call is None or call.status != PENDING or call.draft is None:
            raise KeyError(call_id)
        call.status = RUNNING
        return call


def finish(call: Call, outcome: dict, more: bool = False) -> dict:
    """The run's answer. ``more``: it waits for the student (QLĐT sign-in, reCAPTCHA): the call waits for «Tiếp tục»."""
    with _lock:
        call.outcome = outcome
        call.status = CONTINUE if more else APPROVED
        call.continue_until = time.monotonic() + CONTINUE_SECONDS if more else 0.0
        return call.as_dict()


def resume(call_id: str) -> Call:
    """«Tiếp tục» or «Dừng» on a call that waits for the student: it runs once more (KeyError otherwise)."""
    with _lock:
        call = _calls.get(call_id)
        if call is None or call.status != CONTINUE:
            raise KeyError(call_id)
        call.status = RUNNING
        return call


async def wait(call: Call, seconds: float | None = None) -> str:
    """APPROVED, DECLINED or EXPIRED; the record is dropped once the answer is known."""
    deadline = time.monotonic() + (WAIT_SECONDS if seconds is None else seconds)
    try:
        while True:
            with _lock:
                if call.status not in OPEN:
                    return call.status
                if ((call.status == PENDING and time.monotonic() >= deadline)
                        or (call.status == CONTINUE and time.monotonic() >= call.continue_until)):
                    call.status = EXPIRED
                    return EXPIRED
            await asyncio.sleep(POLL_SECONDS)
    finally:
        with _lock:
            if call.status in (PENDING, CONTINUE):  # the MCP request was cancelled: nothing more can run for it
                call.status = EXPIRED
            _calls.pop(call.id, None)


def clear() -> None:
    """Tests: forget every call."""
    with _lock:
        _calls.clear()
