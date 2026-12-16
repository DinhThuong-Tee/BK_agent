"""Tool ``plan_classes`` (skill academic-registration). Same result as the app's ``plan_classes``
(app/skill_runtime/academic_registration/api_tools.py, deprecated): the clash-free choice a registration draft makes
(``class_table.plan_with_wishes``) from the term's timetable file. What the old tool refused (``ToolRetry``) is
INVALID_INPUT here, with the same words.
"""
from __future__ import annotations

from app.core.codes import SEMESTER, SEMESTER_HINT, normalize_code
from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.services.academic_registration import class_table, timetable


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


def run(arguments: dict, context) -> dict:
    semester = arguments.get("semester", "").strip() or None
    if semester and not SEMESTER.fullmatch(semester):
        raise ToolError(ErrorCode.INVALID_INPUT, f"Kỳ «{semester}» không hợp lệ. {SEMESTER_HINT}")
    try:
        courses = list(dict.fromkeys(normalize_code(code) for code in arguments["course_codes"]))
    except ValueError:
        raise ToolError(ErrorCode.INVALID_INPUT, "Mã học phần chỉ gồm chữ, số, dấu chấm hoặc gạch dưới.") from None
    table, _ = timetable.load(semester=semester)
    notes = [note for note in (timetable.missing_term_note(semester),) if note]
    if not any(row.get("course_code") in courses for row in table):
        unreadable = timetable.unreadable_note(semester)
        text = "\n".join([*notes, *([unreadable] if unreadable else []),
                          "Chưa có thời khóa biểu chứa " + ", ".join(courses) + ": cần file TKB của kỳ (.xlsx hoặc .csv) "
                          "trong thư mục data/tkb/ của BK-Agent."])
        return {"found": False, "options": [], "notes": notes, "text": text}
    plan, wish_notes = class_table.plan_with_wishes(courses, table, class_table.cohort_tokens(arguments.get("cohort", "")),
                                                    class_table.time_wishes(arguments.get("wishes", "")))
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
