"""Tool ``read_schedule`` (skill personal-calendar), ``runs: app``: Google Calendar is read with the app's own sign-in
(its token never leaves the app), so the app serves it at ``/v1/tools/personal-calendar/read_schedule``
(app/skill_runtime/personal_calendar/agent_tools.py ``read_schedule``). A Google read that fails with scope=all is the
app's 409 (``ToolRetry``): INVALID_INPUT with its words.
"""
from __future__ import annotations

from datetime import date

from mcp_servers.core import forward
from mcp_servers.core.errors import ErrorCode, ToolError

UPSTREAM_TIMEOUT_S = 55  # the calendars on this computer plus one Google read; under timeout_s (60)


def check_range(arguments: dict) -> None:
    """The app's own checks (agent_tools.DateRange), here so the words come back plain, before the app is called."""
    try:
        first, last = date.fromisoformat(arguments["from_day"]), date.fromisoformat(arguments["to_day"])
    except ValueError:
        raise ToolError(ErrorCode.INVALID_INPUT, "Ngày phải là YYYY-MM-DD có thật.") from None
    if not 0 <= (last - first).days <= 30:
        raise ToolError(ErrorCode.INVALID_INPUT, "Khoảng tìm lịch phải từ 1 đến 31 ngày.")


def run(arguments: dict, context) -> dict:
    check_range(arguments)
    return forward.read_tool(context, "personal-calendar", "read_schedule", arguments, UPSTREAM_TIMEOUT_S)
