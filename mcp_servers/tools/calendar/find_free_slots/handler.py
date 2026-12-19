"""Tool ``find_free_slots`` (skill personal-calendar), ``runs: app``: the free time is computed from the same calendars
as ``read_schedule``, Google included, by the app (``/v1/tools/personal-calendar/find_free_slots``,
app/skill_runtime/personal_calendar/agent_tools.py ``find_free_slots``). Each call has its own scratch there, so a
slot_id means nothing outside the app's chat: a draft takes the slot's day and times (``draft_calendar_change``).
"""
from __future__ import annotations

from mcp_servers.core import forward
from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.tools.calendar.read_schedule.handler import check_range

UPSTREAM_TIMEOUT_S = 55  # under timeout_s (60)


def run(arguments: dict, context) -> dict:
    check_range(arguments)
    if arguments.get("window_start", "08:00") >= arguments.get("window_end", "22:00"):
        raise ToolError(ErrorCode.INVALID_INPUT, "Khung tìm giờ trống phải kết thúc trong cùng ngày.")
    daily = arguments.get("max_minutes_per_day")
    if daily is not None and arguments.get("strategy", "earliest") != "spread":
        raise ToolError(ErrorCode.INVALID_INPUT, "max_minutes_per_day chỉ dùng với strategy=spread.")
    if daily is not None and daily < arguments["duration_minutes"]:
        raise ToolError(ErrorCode.INVALID_INPUT, "max_minutes_per_day phải từ duration_minutes trở lên.")
    return forward.read_tool(context, "personal-calendar", "find_free_slots", arguments, UPSTREAM_TIMEOUT_S)
