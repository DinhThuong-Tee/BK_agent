"""Turn events the BK-Agent desktop shell listens to, so it can show a Windows notification when a long answer is ready
or a draft waits for approval while the window is hidden or in the background (docs/desktop_agent_plan.md, bước 2).

Nothing on the server depends on a listener: in a browser, in tests and in scripts none is registered and ``turn_done``
does nothing. Listeners get no message text, only the duration and whether approval is needed, so a notification on
the lock screen never shows what the student asked. The other kind of event closes
the app and opens it again.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Callable, Iterable

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TurnDone:
    seconds: float
    needs_approval: bool


Listener = Callable[[TurnDone], None]
_listeners: list[Listener] = []
_lock = threading.Lock()


def subscribe(listener: Listener) -> None:
    with _lock:
        if listener not in _listeners:
            _listeners.append(listener)


def unsubscribe(listener: Listener) -> None:
    with _lock:
        if listener in _listeners:
            _listeners.remove(listener)


_ASKS = {"confirm_draft", "mcp_call", "file_changes"}


def needs_approval(actions: Iterable[dict] | None) -> bool:
    """A final answer that carries a draft the student must confirm (Xác nhận / Hủy), or a call or changes to files that wait
    for «Cho phép một lần» (ten minutes)."""
    return any(isinstance(action, dict) and action.get("type") in _ASKS for action in actions or ())


def turn_done(seconds: float, actions: Iterable[dict] | None = None) -> None:
    """Tell the listeners a chat turn finished; a failing listener is logged and never breaks the answer."""
    event = TurnDone(seconds=max(0.0, seconds), needs_approval=needs_approval(actions))
    with _lock:
        listeners = list(_listeners)
    for listener in listeners:
        try:
            listener(event)
        except Exception:  # noqa: BLE001 - a notification must never cost the student the answer
            logger.exception("desktop turn listener failed")


MAX_PATH = 2000


def safe_page_path(path: object) -> str | None:
    """``path`` when the window may load it: a path of this app ("/…", with its query), never another site ("//host",
    "/\\host"), a scheme, a backslash or a control character. None otherwise."""
    if not isinstance(path, str) or not path.startswith("/") or len(path) > MAX_PATH:
        return None
    if path.startswith("//") or "\\" in path or any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
        return None
    return path


# --- «Mở lại» on the page «Ứng dụng» (app/core/app_page.py) ----------------------------------------------------------
# Only the desktop shell can close the app and open it again.
_opener: Callable[[], None] | None = None


def set_opener(opener: Callable[[], None] | None) -> None:
    global _opener
    _opener = opener


def can_reopen() -> bool:
    return _opener is not None


def reopen() -> None:
    if _opener:
        _opener()
