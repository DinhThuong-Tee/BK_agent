"""Tool ``check_registration`` (skill study-profile). Same result as the app's ``check_registration``
(app/skill_runtime/study_profile/api_tools.py, deprecated): course_checks.academic_check, the check a registration draft
makes, with its findings as text.
"""
from __future__ import annotations

from mcp_servers.services.study_profile import course_checks


def run(arguments: dict, context) -> dict:
    report = course_checks.academic_check([{"course_code": code} for code in arguments["course_codes"]],
                                          arguments.get("semester") or None)
    lines = [f"Kết quả: {report.get('status')} (độ chắc: {report.get('certainty')})."]
    lines += ["- " + failure for failure in report.get("failures", [])]
    lines += ["- Thiếu dữ kiện: " + item for item in report.get("missing", [])]
    if report.get("credit_limit_note"):
        lines.append("- " + report["credit_limit_note"])
    return {**report, "text": "\n".join(lines)}
