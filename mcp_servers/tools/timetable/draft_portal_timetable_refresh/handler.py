"""Tool ``draft_portal_timetable_refresh`` (skill timetable-lookup), ``runs: app``, ``approval: draft``. The app
drafts the fixes, waits for «Cho phép một lần» on its MCP page and changes the calendar only then
(core/forward.py ``draft_tool``); nothing is written here.
"""
from __future__ import annotations

from mcp_servers.core import forward

UPSTREAM_TIMEOUT_S = 230  # the app's wait for the student (180 s) plus drafting and saving; under timeout_s (240)


def run(arguments: dict, context) -> dict:
    return forward.draft_tool(context, "timetable_lookup", "draft_portal_timetable_refresh", {}, UPSTREAM_TIMEOUT_S)
