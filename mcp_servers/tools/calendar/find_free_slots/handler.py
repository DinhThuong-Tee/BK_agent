"""Tool ``find_free_slots`` (skill personal-calendar), ``runs: app``: the free time is computed from the same calendars
as ``read_schedule``, Google included, by the app (``/v1/tools/personal-calendar/find_free_slots``,
app/skill_runtime/personal_calendar/agent_tools.py ``find_free_slots``). Each call has its own scratch there, so a
slot_id means nothing outside the app's chat: a draft takes the slot's day and times (``draft_calendar_change``).

For an agent outside the app (``run_outside``) the same arithmetic (services/personal_calendar/free_time.py) runs here, on
the busy intervals and the weekly classes it sent; no calendar is read (DECISIONS.md D32).
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from types import SimpleNamespace

from app.core.clock import LOCAL_TZ, now_local
from mcp_servers.core import forward
from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.services.personal_calendar import free_time, given_events
from mcp_servers.services.study_profile import schedule_times
from mcp_servers.tools.calendar.read_schedule.handler import check_range

UPSTREAM_TIMEOUT_S = 55  # under timeout_s (60)
COVERAGE = "Tính từ các khoảng bận gửi kèm; lịch nào không gửi thì chưa được tính."
COVERAGE_EMPTY = "Lời gọi không gửi khoảng bận nào trong những ngày này, nên mọi giờ trong khung đều coi là trống."


def run(arguments: dict, context) -> dict:
    _check(arguments)
    return forward.read_tool(context, "personal-calendar", "find_free_slots", arguments, UPSTREAM_TIMEOUT_S)


def run_outside(arguments: dict, context) -> dict:
    _check(arguments)
    args = SimpleNamespace(
        from_day=date.fromisoformat(arguments["from_day"]), to_day=date.fromisoformat(arguments["to_day"]),
        window_start=time.fromisoformat(arguments.get("window_start", "08:00")),
        window_end=time.fromisoformat(arguments.get("window_end", "22:00")), weekdays=arguments.get("weekdays", []),
        duration_minutes=arguments["duration_minutes"], max_minutes_per_day=arguments.get("max_minutes_per_day"))
    busy = [_interval(item, index) for index, item in enumerate(arguments["busy"])]
    begin = datetime.combine(args.from_day, time.min, LOCAL_TZ)
    finish = datetime.combine(args.to_day, time.min, LOCAL_TZ) + timedelta(days=1)
    for event in given_events.events(arguments.get("events", [])):
        busy += [{"start": start.isoformat(), "end": end.isoformat()}
                 for start, end in schedule_times.occurrences(event, begin, finish)]
    if arguments.get("strategy", "earliest") == "spread":
        slots, minutes = free_time.spread_slots(args, busy, now_local())
        found = {"slots": slots, "usable_minutes": minutes}
    else:
        found = {"slots": free_time.free_slots(args, busy, now_local())}
    # A slot_id is only for the app's chat, where a draft names the slot of the latest search.
    found["slots"] = [{key: value for key, value in slot.items() if key != "slot_id"} for slot in found["slots"]]
    found["coverage"] = COVERAGE if busy else COVERAGE_EMPTY
    return {**found, "text": free_time.render_slots(found)}


def _interval(item: dict, index: int) -> dict:
    """The interval with its offset; a time without one is Vietnam time."""
    try:
        start, end = (value if value.tzinfo else value.replace(tzinfo=LOCAL_TZ)
                      for value in (datetime.fromisoformat(item["start"]), datetime.fromisoformat(item["end"])))
    except ValueError:
        raise ToolError(ErrorCode.INVALID_INPUT, f"busy[{index}]: start và end phải là giờ ISO 8601, ví dụ 2026-12-28T08:00.") \
            from None
    if end <= start:
        raise ToolError(ErrorCode.INVALID_INPUT, f"busy[{index}]: end phải sau start.")
    return {"start": start.isoformat(), "end": end.isoformat()}


def _check(arguments: dict) -> None:
    check_range(arguments)
    if arguments.get("window_start", "08:00") >= arguments.get("window_end", "22:00"):
        raise ToolError(ErrorCode.INVALID_INPUT, "Khung tìm giờ trống phải kết thúc trong cùng ngày.")
    daily = arguments.get("max_minutes_per_day")
    if daily is not None and arguments.get("strategy", "earliest") != "spread":
        raise ToolError(ErrorCode.INVALID_INPUT, "max_minutes_per_day chỉ dùng với strategy=spread.")
    if daily is not None and daily < arguments["duration_minutes"]:
        raise ToolError(ErrorCode.INVALID_INPUT, "max_minutes_per_day phải từ duration_minutes trở lên.")
