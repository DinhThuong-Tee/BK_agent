"""Tool ``estimate_progress`` (skill academic-progress). Same result as the app's ``estimate_progress``
(app/skill_runtime/academic_progress/agent_tools.py ``run``): progress.answer, the CPA computed from the saved grades with
the current regulation's grade table, read from the corpus. It never opens the portal (that is ``get_gpa``).
"""
from __future__ import annotations

from app.core.codes import normalize_code
from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.services.academic_progress import progress


def run(arguments: dict, context) -> dict:
    text, status = progress.answer()
    return {"found": status == "done", "text": text}


def run_outside(arguments: dict, context) -> dict:
    """For an agent outside the app: the CPA of the courses it sent, nothing saved here (DECISIONS.md D32)."""
    courses = []
    for index, item in enumerate(arguments["courses"]):
        if item.get("grade") is None and item.get("score") is None:
            raise ToolError(ErrorCode.INVALID_INPUT, f"courses[{index}] «{item['code']}» cần grade hoặc score; môn chưa có "
                            "kết quả thì bỏ khỏi courses.")
        try:
            courses.append({**item, "code": normalize_code(item["code"]),
                            "equivalents": [normalize_code(code) for code in item.get("equivalents", [])]})
        except ValueError as failure:
            raise ToolError(ErrorCode.INVALID_INPUT, f"courses[{index}] «{item['code']}»: {failure}") from None
    text, status = progress.answer_for(courses)
    return {"found": status == "done", "text": text}
