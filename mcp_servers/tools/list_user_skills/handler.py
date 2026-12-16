"""Tool ``list_user_skills`` (skill custom-skills), ``runs: app``: reading the enabled user skills also registers
the bundled ones in the app's skills database (``skills.sync_folders``), so it stays one process's write; the app
serves it at ``/v1/tools/custom-skills/list_user_skills``.
"""
from __future__ import annotations

from mcp_servers.core import forward

UPSTREAM_TIMEOUT_S = 25  # under timeout_s (30)


def run(arguments: dict, context) -> dict:
    return forward.read_tool(context, "custom-skills", "list_user_skills", {}, UPSTREAM_TIMEOUT_S)
