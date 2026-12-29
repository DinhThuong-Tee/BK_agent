"""``plan_classes`` as a tool: the arguments an agent, or the timetable card in the chat, sends and the answer it gets.
Shared by the MCP server's handler (mcp_servers/tools/timetable/plan_classes/) and the app's route
``POST /v1/tools/academic-registration/plan_classes`` (app/skill_runtime/academic_registration/api_tools.py), so both
always answer the same. ``Refused`` carries the words each of them returns in its own way.
"""
from __future__ import annotations

from app.core.codes import SEMESTER, SEMESTER_HINT, normalize_code
from mcp_servers.services.academic_registration import class_table, fixed_classes, timetable, timetable_card


class Refused(ValueError):
    """Arguments the tool cannot plan with; the message is for the student."""


def _row(row: dict, by_code: dict) -> dict:
    full = by_code.get(row["class_code"], row)
    seats = f"{full['registered']}/{full['capacity']}" if full.get("capacity") else None
    return {"class_code": row["class_code"], "course_code": row.get("course_code"), "kind": row.get("kind"),
            "schedule": timetable_card.schedule_text(full, by_code), "seats": seats, "note": full.get("note") or None}


def _table(rows: list[dict]) -> list[str]:
    lines = ["| Mã lớp | Mã học phần | Loại lớp | Lịch học | Số lượng ĐK |", "|---|---|---|---|---|"]
    for row in rows:
        lines.append("| " + " | ".join(str(row[key] or "—").replace("|", "/") for key in
                                       ("class_code", "course_code", "kind", "schedule", "seats")) + " |")
    return lines


def run(arguments: dict) -> dict:
    semester = (arguments.get("semester") or "").strip() or None
    if semester and not SEMESTER.fullmatch(semester):
        raise Refused(f"Kỳ «{semester}» không hợp lệ. {SEMESTER_HINT}")
    try:
        courses = list(dict.fromkeys(normalize_code(code) for code in arguments["course_codes"]))
        fixed = tuple(dict.fromkeys(normalize_code(code) for code in arguments.get("fixed_classes") or ()))
    except ValueError:
        raise Refused("Mã học phần chỉ gồm chữ, số, dấu chấm hoặc gạch dưới.") from None
    table, _ = timetable.load(semester=semester)
    notes = [note for note in (timetable.missing_term_note(semester),) if note]
    if not any(row.get("course_code") in courses for row in table):
        unreadable = timetable.unreadable_note(semester)
        text = "\n".join([*notes, *([unreadable] if unreadable else []),
                          "Chưa có thời khóa biểu chứa " + ", ".join(courses) + ". " + timetable.SEND_FILE])
        return {"found": False, "options": [], "notes": notes, "text": text}
    courses = fixed_classes.courses_with(courses, table, fixed)
    said = " ".join((arguments.get("wishes") or "").split())
    cohort = arguments.get("cohort") or ""
    wishes = class_table.time_wishes(said)
    plan, wish_notes = class_table.plan_with_wishes(courses, table, class_table.cohort_tokens(cohort), wishes, fixed)
    notes.extend(wish_notes)
    if said and not any(wishes[key] for key in ("avoid", "less", "prefer", "compact", "own_program")):
        # Never planned as if the wish held: "nghỉ thứ 4" was dropped without a word (2026-12-24).
        notes.append(f"Chưa hiểu nguyện vọng «{said}» nên CHƯA áp dụng vào các phương án này. App hiểu: nghỉ/không học/hạn chế "
                     "một thứ hay buổi, chỉ học các thứ, ưu tiên một buổi, dồn lịch ít ngày.")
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
    if not options and not fixed and not fixed_classes.any_left(courses, table):
        # Every class is closed or cancelled: a card would only offer «Chọn lớp cố định» with nothing to choose.
        return {"found": False, "options": [], "notes": notes, "alternatives": 0, "text": "\n".join([
            "Chưa chọn được lớp nào: mọi lớp của các học phần này đã kết thúc đăng ký hoặc bị hủy.", *("• " + note for note in notes),
            "Muốn xếp cho kỳ khác thì cần file thời khóa biểu của kỳ đó. " + timetable.SEND_FILE])}
    # The chat draws the options as weekly grids (app/core/agent/answer.py); outside agents read ``text``.
    card = timetable_card.card(plan["options"], table, semester, courses=courses, wishes=said, cohort=cohort, fixed=fixed, notes=notes)
    answer = {"found": bool(options), "options": options, "notes": notes, "alternatives": plan["alternatives"],
              "text": "\n".join(parts).strip(), "card": card,
              "card_text": "\n".join([timetable_card.brief(plan["options"], card) or "Chưa chọn được lớp không trùng lịch.",
                                      *("• " + note for note in notes)])}
    if arguments.get("list_classes"):
        answer["choices"] = fixed_classes.choices(courses, table)
    return answer
