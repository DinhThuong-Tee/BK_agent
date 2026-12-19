"""Tool ``estimate_progress`` (skill academic-progress). Same result as the app's ``estimate_progress``
(app/skill_runtime/academic_progress/agent_tools.py ``run``): progress.answer, the CPA computed from the saved grades with
the current regulation's grade table, read from the corpus. It never opens the portal (that is ``get_gpa``).
"""
from __future__ import annotations

from mcp_servers.services.academic_progress import progress


def run(arguments: dict, context) -> dict:
    text, status = progress.answer()
    return {"found": status == "done", "text": text}
