"""Tool ``export_ics`` (skill personal-calendar), ``runs: app``: the app's ``GET /v1/calendar/classes.ics``
(app/skill_runtime/personal_calendar/ics_export.py), the same file the calendar page downloads. A read, so the GET may
be retried (core/upstream.py).
"""
from __future__ import annotations

from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.services.personal_calendar import given_events, ics

UPSTREAM_TIMEOUT_S = 25  # under timeout_s (30)


def run(arguments: dict, context) -> dict:
    text = context.upstream.call("GET", "/v1/calendar/classes.ics", timeout_s=UPSTREAM_TIMEOUT_S)
    if not isinstance(text, str) or not text.startswith("BEGIN:VCALENDAR"):
        raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent trả lời không đúng dạng tệp .ics.")
    return {"text": text, "events": text.count("BEGIN:VEVENT")}


def run_outside(arguments: dict, context) -> dict:
    """For an agent outside the app: a file of the classes it sent, nothing saved here (DECISIONS.md D32)."""
    text = ics.calendar_text(given_events.events(arguments["events"]))
    return {"text": text, "events": text.count("BEGIN:VEVENT")}
