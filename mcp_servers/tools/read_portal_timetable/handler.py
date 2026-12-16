"""Tool ``read_portal_timetable`` (skill timetable-lookup), ``runs: app``: the read needs the app's one Chrome window
and its QLĐT sign-in, and the 30-minute reading the drafting tools use lives in the app's memory. The app serves it at
``/v1/tools/timetable-lookup/read_portal_timetable`` (app/skill_runtime/timetable_lookup/agent_tools.py ``read_portal``).
"""
from __future__ import annotations

from mcp_servers.core import forward

UPSTREAM_TIMEOUT_S = 110  # the app waits up to 60 s for the sign-in, then reads; under timeout_s (120)


def run(arguments: dict, context) -> dict:
    return forward.read_tool(context, "timetable-lookup", "read_portal_timetable", {}, UPSTREAM_TIMEOUT_S)
