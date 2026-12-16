"""The timetable code as API / MCP tools (``Skill.api_tools``; tools of mcp_servers in mcp_servers/tools/, docs/mcp_plan.md M1).

Read only: the saved classes of a day or a week (``saved_days``) and the saved classes against the term's file
(``compare``). Nothing is saved; the saved calendar and the semester's timetable file are only read.

Deprecated (docs/mcp_server_plan.md, bước 4b): the MCP server ``mcp_servers`` serves both as tools
``classes_on`` and ``compare_timetable`` (mcp_servers/tools/); this file goes once the agent loop calls them (4h).
"""
from __future__ import annotations

from pydantic import Field

from app.core.skills.api import AgentTool, ToolArguments
from mcp_servers.services.timetable_lookup import compare, saved_days


class Days(ToolArguments):
    when: str = Field("hôm nay", min_length=1, max_length=60,
                      description='"hôm nay", "mai", "tuần này", "tuần sau", "tuần 12" hoặc "dd/mm"')


class Semester(ToolArguments):
    semester: str = Field("", max_length=10, description='Kỳ, ví dụ "20261"; rỗng = kỳ của file TKB mới nhất')


def classes_on(args: Days) -> dict:
    answer = saved_days.answer(args.when)
    if answer is None:
        return {"found": False, "text": f"Chưa hiểu khoảng ngày «{args.when}». Cú pháp: {saved_days.USAGE}."}
    text, status, *_ = answer
    return {"found": status == "done", "text": text}


def compare_timetable(args: Semester) -> dict:
    text, status = compare.answer("", args.semester.strip() or None)
    return {"found": status == "done", "text": text}


CLASSES_ON = AgentTool(
    name="classes_on",
    description=("Các buổi học trong một ngày hay một tuần từ lịch đã lưu trên máy: giờ, "
                 "phòng, ngày nghỉ, chỗ chuyển lớp không kịp đi bộ. Không mở cổng QLĐT."),
    arguments=Days, run=classes_on, title=lambda _: "Đọc lịch học đã lưu", render=lambda result: result.get("text", ""))
COMPARE_TIMETABLE = AgentTool(
    name="compare_timetable",
    description=("So các lớp đã lưu trên máy với file TKB của kỳ: lớp nào đổi giờ, phòng, tuần "
                 "học hay bị hủy. Chỉ đọc, không sửa lịch."),
    arguments=Semester, run=compare_timetable, title=lambda _: "Đối chiếu TKB",
    render=lambda result: result.get("text", ""))
