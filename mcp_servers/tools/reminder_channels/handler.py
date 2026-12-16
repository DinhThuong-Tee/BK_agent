"""Tool ``reminder_channels`` (skill personal-calendar), ``runs: app``: whether Google and Telegram are connected is
the app's to say (its sign-ins), so the app serves it at ``/v1/tools/personal-calendar/reminder_channels``
(app/skill_runtime/personal_calendar/agent_tools.py ``reminder_channels``).
"""
from __future__ import annotations

from mcp_servers.core import forward

UPSTREAM_TIMEOUT_S = 25  # under timeout_s (30)


def run(arguments: dict, context) -> dict:
    return forward.read_tool(context, "personal-calendar", "reminder_channels", {}, UPSTREAM_TIMEOUT_S)
