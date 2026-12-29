"""Whether this turn's answer may hold something read from the student's Google Calendar (docs/google_calendar.md, «Model
nào được nhận lịch Google»).

Google forbids passing Calendar data to whoever trains AI on it, so an answer that may hold it is marked when it is
saved (``chat_store.record_exchange``, ``PAYLOAD_KEY``) and is kept from the models of ``models/google_rule.py`` in later
turns. ``read``: this turn read event titles or times from Google. ``earlier``: its model saw an answer or a read marked
before, so it may repeat them. What the app itself wrote to Google (its own events) is not Google's data.
"""
from __future__ import annotations

from contextvars import ContextVar

PAYLOAD_KEY = "google_calendar_data"
RESULT_KEY = "from_google"  # a tool's result that holds Google events, or free time worked out from them
# A set shared by the turn's worker threads, which run in copies of its context; None outside a chat turn.
_turn: ContextVar[set[str] | None] = ContextVar("google_data_turn", default=None)


def begin():
    """Start a turn's record; returns the token for ``end``."""
    return _turn.set(set())


def end(token) -> None:
    _turn.reset(token)


def mark(how: str = "read") -> None:
    found = _turn.get()
    if found is not None:
        found.add(how)


def kind() -> str | None:
    """``read``, ``earlier`` or None for the turn that is running."""
    found = _turn.get() or set()
    return "read" if "read" in found else "earlier" if found else None
