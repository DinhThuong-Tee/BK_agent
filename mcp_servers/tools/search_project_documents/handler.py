"""Tool ``search_project_documents`` (skill study-projects), ``runs: app``: the documents live in the chat database
(PostgreSQL or SQLite), whose schema the app sets up on connecting, so the app reads them
(``/v1/tools/study-projects/search_project_documents``, app/skill_runtime/study_projects/api_tools.py). An unknown
project is the app's 409: INVALID_INPUT with its words.
"""
from __future__ import annotations

from mcp_servers.core import forward

UPSTREAM_TIMEOUT_S = 25  # under timeout_s (30)


def run(arguments: dict, context) -> dict:
    return forward.read_tool(context, "study-projects", "search_project_documents", arguments, UPSTREAM_TIMEOUT_S)
