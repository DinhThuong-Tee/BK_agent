"""Class planning as an API / MCP tool (``Skill.api_tools``; tools of mcp_servers in mcp_servers/tools/, docs/mcp_plan.md M2).

``plan_classes``: the clash-free choice the registration draft makes (``class_table.plan_with_wishes``, the same code),
from the semester's timetable file in data/tkb/. Read only: nothing is drafted, the portal is never opened; to
register, the student asks in chat and confirms the draft there.

Deprecated (docs/mcp_server_plan.md, bước 4c): the MCP server ``mcp_servers`` serves it as the tool ``plan_classes``
(mcp_servers/tools/timetable/plan_classes/); this file goes once the agent loop calls it (4h).
"""
from __future__ import annotations

from pydantic import Field

from app.core.codes import SEMESTER, SEMESTER_HINT, normalize_code
from app.core.skills.api import AgentTool, ToolRetry, ToolArguments
from mcp_servers.services.academic_registration import class_table, timetable


class Courses(ToolArguments):
    course_codes: list[str] = Field(min_length=1, max_length=12, description="Mã học phần, ví dụ IT3080, MI1114")
    semester: str = Field("", max_length=10, description='Kỳ, ví dụ "20261"; rỗng = kỳ của file TKB mới nhất')
    cohort: str = Field("", max_length=40, description='Khóa của sinh viên để ưu tiên lớp ghi khóa đó, ví dụ "K68"')
    wishes: str = Field("", max_length=300,
                        description='Nguyện vọng giờ học bằng lời, ví dụ "tránh sáng thứ 7, học buổi chiều"')


def _row(row: dict, by_code: dict) -> dict:
    full = by_code.get(row["class_code"], row)
    seats = f"{full['registered']}/{full['capacity']}" if full.get("capacity") else None
    return {"class_code": row["class_code"], "course_code": row.get("course_code"), "kind": row.get("kind"),
            "schedule": "; ".join(class_table.meeting_text(meeting) for meeting in full.get("meetings", [])) or None,
            "seats": seats, "note": full.get("note") or None}


def _table(rows: list[dict]) -> list[str]:
    lines = ["| Mã lớp | Mã học phần | Loại lớp | Lịch học | Số lượng ĐK |", "|---|---|---|---|---|"]
    for row in rows:
        lines.append("| " + " | ".join(str(row[key] or "—").replace("|", "/") for key in
                                       ("class_code", "course_code", "kind", "schedule", "seats")) + " |")
    return lines


def plan_classes(args: Courses) -> dict:
    semester = args.semester.strip() or None
    if semester and not SEMESTER.fullmatch(semester):
        raise ToolRetry(f"Kỳ «{semester}» không hợp lệ. {SEMESTER_HINT}")
    try:
        courses = list(dict.fromkeys(normalize_code(code) for code in args.course_codes))
    except ValueError:
        raise ToolRetry("Mã học phần chỉ gồm chữ, số, dấu chấm hoặc gạch dưới.") from None
    table, _ = timetable.load(semester=semester)
    notes = [note for note in (timetable.missing_term_note(semester),) if note]
    if not any(row.get("course_code") in courses for row in table):
        unreadable = timetable.unreadable_note(semester)
        text = "\n".join([*notes, *([unreadable] if unreadable else []),
                          "Chưa có thời khóa biểu chứa " + ", ".join(courses) + ": cần file TKB của kỳ (.xlsx hoặc .csv) "
                          "trong thư mục data/tkb/ của BK-Agent."])
        return {"found": False, "options": [], "notes": notes, "text": text}
    plan, wish_notes = class_table.plan_with_wishes(courses, table, class_table.cohort_tokens(args.cohort),
                                                    class_table.time_wishes(args.wishes))
    notes.extend(wish_notes)
    by_code = {row["class_code"]: row for row in table}
    options = [[_row(row, by_code) for row in option] for option in plan["options"]]
    parts = []
    for number, option in enumerate(options, 1):
        parts += [f"Phương án {number}:", *_table(option), ""]
    others = plan["alternatives"] + 1 - len(options)
    if options and others > 0:
        parts.append(f"Còn {others}{'+' if plan['alternatives'] >= 50 or plan.get('truncated') else ''} tổ hợp khác.")
    if notes:
        parts.append("Lưu ý:\n" + "\n".join("• " + note for note in notes))
    if not options:
        parts.insert(0, "Chưa chọn được lớp không trùng lịch.")
    parts.append("Chỉ là phương án (lớp TN trước); chưa đăng ký gì. Muốn đăng ký thì sinh viên nhờ BK-Agent trong chat "
                 "và chốt bản nháp ở đó.")
    return {"found": bool(options), "options": options, "notes": notes, "alternatives": plan["alternatives"],
            "text": "\n".join(parts).strip()}


PLAN_CLASSES = AgentTool(
    name="plan_classes",
    description=("Xếp lớp không trùng lịch cho một danh sách học phần từ file thời khóa biểu của kỳ (data/tkb/): tối đa "
                 "3 phương án khác nhau, bỏ lớp đã đủ chỗ, ưu tiên lớp ghi đúng khóa, theo nguyện vọng giờ học. Chỉ "
                 "đọc: không tạo bản nháp, không mở cổng QLĐT."),
    arguments=Courses, run=plan_classes, title=lambda _: "Xếp lớp không trùng lịch",
    render=lambda result: result.get("text", ""))
