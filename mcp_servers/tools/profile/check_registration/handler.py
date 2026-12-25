"""Tool ``check_registration`` (skill study-profile). Same result as the app's ``check_registration``
(app/skill_runtime/study_profile/api_tools.py, deprecated): course_checks.academic_check, the check a registration draft
makes, with its findings as text.
"""
from __future__ import annotations

from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.services.study_profile import course_checks


def run(arguments: dict, context) -> dict:
    return _result(course_checks.academic_check([{"course_code": code} for code in arguments["course_codes"]],
                                                arguments.get("semester") or None))


def run_outside(arguments: dict, context) -> dict:
    """For an agent outside the app: the same check on the facts it sent, nothing saved here (DECISIONS.md D32)."""
    semester = arguments.get("semester", "").strip() or None
    credits = {key: arguments.get(key) for key in ("used_credits", "credit_limit")}
    if semester is None and any(value is not None for value in credits.values()):
        raise ToolError(ErrorCode.INVALID_INPUT, "used_credits và credit_limit cần semester (kỳ đăng ký), ví dụ \"20261\".")
    try:
        records = course_checks.given_records(arguments["courses"], semester, **credits)
        return _result(course_checks.check([{"course_code": code} for code in arguments["course_codes"]], semester, records))
    except ValueError as failure:
        raise ToolError(ErrorCode.INVALID_INPUT, str(failure)) from None


def _result(report: dict) -> dict:
    lines = [f"Kết quả: {report.get('status')} (độ chắc: {report.get('certainty')})."]
    lines += ["- " + failure for failure in report.get("failures", [])]
    lines += ["- Thiếu dữ kiện: " + item for item in report.get("missing", [])]
    if report.get("credit_limit_note"):
        lines.append("- " + report["credit_limit_note"])
    return {**report, "text": "\n".join(lines)}
