"""Class planning as an API / MCP tool (``Skill.api_tools``; tools of mcp_servers in mcp_servers/tools/, docs/mcp_plan.md M2).

``plan_classes``: the clash-free choice the registration draft makes (``class_table.plan_with_wishes``, the same code),
from the semester's timetable file in data/tkb/. Read only: nothing is drafted, the portal is never opened; to
register, the student asks in chat and confirms the draft there.

The timetable card in the chat calls this route to plan again around the classes the student ticks (``fixed_classes``,
``list_classes``; web/src/cards/TimetableOptionsCard.tsx). The work is in services/academic_registration/plan_tool.py,
which the MCP server's tool runs too.

Deprecated for agents (docs/mcp_server_plan.md, bước 4c): the MCP server ``mcp_servers`` serves it as the tool ``plan_classes``
(mcp_servers/tools/timetable/plan_classes/); this file goes once the agent loop calls it (4h).
"""
from __future__ import annotations

from pydantic import Field

from app.core.skills.api import AgentTool, ToolRetry, ToolArguments
from mcp_servers.services.academic_registration import class_table, plan_tool, timetable  # noqa: F401  (class_table, timetable: patched by tests)


class Courses(ToolArguments):
    course_codes: list[str] = Field(min_length=1, max_length=12, description="Mã học phần, ví dụ IT3080, MI1114")
    semester: str = Field("", max_length=10, description='Kỳ, ví dụ "20261"; rỗng = kỳ của file TKB mới nhất')
    cohort: str = Field("", max_length=40, description='Khóa của sinh viên để ưu tiên lớp ghi khóa đó, ví dụ "K68"')
    wishes: str = Field("", max_length=300,
                        description='Nguyện vọng giờ học bằng lời, ví dụ "tránh sáng thứ 7, học buổi chiều"')
    fixed_classes: list[str] = Field([], max_length=40, description="Mã lớp sinh viên muốn giữ cố định; app chỉ xếp phần còn lại. Nhiều mã cùng học phần và cùng loại = chọn một trong số đó")
    list_classes: bool = Field(False, description="true = kèm choices: mọi lớp của các học phần để sinh viên tự chọn")


def plan_classes(args: Courses) -> dict:
    try:
        return plan_tool.run(args.model_dump())
    except plan_tool.Refused as refused:
        raise ToolRetry(str(refused)) from None


PLAN_CLASSES = AgentTool(
    name="plan_classes",
    description=("Xếp lớp không trùng lịch cho một danh sách học phần từ file thời khóa biểu của kỳ: tối đa "
                 "3 phương án khác nhau, bỏ lớp đã đủ chỗ, ưu tiên lớp ghi đúng khóa, theo nguyện vọng giờ học. Chỉ "
                 "đọc: không tạo bản nháp, không mở cổng QLĐT."),
    arguments=Courses, run=plan_classes, title=lambda _: "Xếp lớp không trùng lịch",
    render=lambda result: result.get("text", ""))
