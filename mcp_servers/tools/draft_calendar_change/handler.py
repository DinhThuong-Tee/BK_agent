"""Tool ``draft_calendar_change`` (skill personal-calendar), ``runs: app``, ``approval: draft``. The app drafts the change (finds the events, checks clashes),
waits for «Cho phép một lần» on its MCP page and writes only then (core/forward.py ``draft_tool``); nothing is written
here. The arguments go as given (the app fills its own defaults).
"""
from __future__ import annotations

from mcp_servers.core import forward

UPSTREAM_TIMEOUT_S = 230  # the app's wait for the student (180 s) plus drafting and saving; under timeout_s (240)


def run(arguments: dict, context) -> dict:
    return forward.draft_tool(context, "personal_calendar", "draft_calendar_change", arguments, UPSTREAM_TIMEOUT_S)
