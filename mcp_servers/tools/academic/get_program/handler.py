"""Tool ``get_program`` (skill academic-progress), ``runs: app``: the read needs the app's one Chrome window and the student's
sign-in there. The app serves it at ``/v1/tools/academic-progress/get_program`` (app/skill_runtime/academic_progress/portal_program.command_answer).
The text is the portal's table as read: show it whole, do not retype its numbers.
"""
from __future__ import annotations

from mcp_servers.core import forward

UPSTREAM_TIMEOUT_S = 290  # the portal run stops after 180 s (qldt_portal.RUN_TIMEOUT); under timeout_s (300)


def run(arguments: dict, context) -> dict:
    return forward.read_tool(context, "academic-progress", "get_program", {}, UPSTREAM_TIMEOUT_S)
