"""The study profile's checks as API / MCP tools (``Skill.api_tools``; tools of mcp_servers in mcp_servers/tools/, docs/mcp_plan.md M1).

Read only: ``course_checks.academic_check`` (prerequisites, grades, the credit limit, the same check a registration
draft makes) and the deadlines due in the next three days (``profile_query``'s rule). The private graph is only read.

Deprecated (docs/mcp_server_plan.md, bước 4b): the MCP server ``mcp_servers`` serves both as tools
``check_registration`` and ``upcoming_deadlines`` (mcp_servers/tools/); this file goes once the agent loop calls them (4h).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from pydantic import Field

from app.core.skills.api import AgentTool, ToolArguments
from app.core.clock import LOCAL_TZ
from mcp_servers.services.study_profile import course_checks, private_graph
from mcp_servers.services.study_profile.schedule_times import readable_occurrences

DEADLINE_DAYS = 3


class Registration(ToolArguments):
    course_codes: list[str] = Field(min_length=1, max_length=30, description='Mã học phần, ví dụ ["IT3080", "MI1114"]')
    semester: str = Field("", max_length=10, description='Kỳ đăng ký, ví dụ "20261"')


class NoArguments(ToolArguments):
    pass


def check_registration(args: Registration) -> dict:
    report = course_checks.academic_check([{"course_code": code} for code in args.course_codes], args.semester or None)
    lines = [f"Kết quả: {report.get('status')} (độ chắc: {report.get('certainty')})."]
    lines += ["- " + failure for failure in report.get("failures", [])]
    lines += ["- Thiếu dữ kiện: " + item for item in report.get("missing", [])]
    if report.get("credit_limit_note"):
        lines.append("- " + report["credit_limit_note"])
    return {**report, "text": "\n".join(lines)}


def upcoming_deadlines(args: NoArguments) -> dict:
    now = datetime.now(LOCAL_TZ)
    found = []
    for event in private_graph.schedule():
        if event.get("event_kind") != "deadline":
            continue
        for start, _ in readable_occurrences(event, now, now + timedelta(days=DEADLINE_DAYS)):
            found.append({"title": event.get("title", ""), "due": start.isoformat(timespec="minutes")})
    found.sort(key=lambda item: item["due"])
    text = "\n".join(f"- {item['due']}: {item['title']}" for item in found) or f"Không có hạn nào trong {DEADLINE_DAYS} ngày tới."
    return {"deadlines": found, "text": text}


CHECK_REGISTRATION = AgentTool(
    name="check_registration",
    description=("Kiểm một danh sách học phần định đăng ký với hồ sơ học tập đã lưu: điều kiện tiên quyết, môn đã "
                 "trượt, trần tín chỉ (cùng phép kiểm của bản nháp đăng ký). Chỉ là gợi ý; cổng QLĐT mới quyết định."),
    arguments=Registration, run=check_registration, title=lambda _: "Kiểm điều kiện đăng ký",
    render=lambda result: result.get("text", ""))
UPCOMING_DEADLINES = AgentTool(
    name="upcoming_deadlines",
    description=f"Các hạn (deadline) đã lưu trong hồ sơ học tập rơi vào {DEADLINE_DAYS} ngày tới.",
    arguments=NoArguments, run=upcoming_deadlines, title=lambda _: "Đọc hạn sắp tới",
    render=lambda result: result.get("text", ""))
