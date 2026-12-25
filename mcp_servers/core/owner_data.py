"""The last lock on the student's data for calls of agents outside the app (owner, 2026-12-25; DECISIONS.md D32).

What an outside agent may call is decided by the ``data`` label of each tool and its ``outside`` handler
(core/registry.py). This module is for the day one of those handlers is wrong: while an outside agent's handler runs,
the student's stores are closed. The doors call ``check`` before they open a file: the study profile
(services/study_profile/private_graph.py ``connection``, ``transaction``) and the saved calendar
(app/skill_runtime/personal_calendar/calendar_store.py ``connection``); the way to the app is held by
``upstream.OutsideClient``. A closed door raises ``Closed``: the executor answers PERMISSION_DENIED and logs it as a bug.

``Closed`` is a BaseException, so an ``except Exception`` in a service (which turns a store that cannot be read into
«chưa đọc được hồ sơ») does not hide it. In the app's own process nothing sets the flag: the doors are open there.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

HINT = ("Không thử đường khác. BK-Agent không chia sẻ dữ liệu của người dùng của mình; dùng dữ liệu của chính người dùng "
        "của bạn: xem tools/list, tool nào cần dữ liệu thì nhận trong arguments hoặc mở cửa sổ để họ tự đăng nhập.")

_closed: ContextVar[bool] = ContextVar("mcp_owner_data_closed", default=False)


class Closed(BaseException):
    """An outside agent's call reached for the student's data; ``args[0]`` names the door."""


@contextmanager
def for_caller(trusted: bool):
    """The student's stores as this caller may use them: open for the app's own agent, closed for any other."""
    token = _closed.set(not trusted)
    try:
        yield
    finally:
        _closed.reset(token)


def check(door: str) -> None:
    if _closed.get():
        raise Closed(door)
