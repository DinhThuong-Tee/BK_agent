"""The clash-free options as the chat's timetable card draws them (web/src/cards/TimetableOptionsCard.tsx).

One weekly grid per option, turned with ‹ ›. ``card`` is the ``timetable_options`` action of app/schemas.py: every class
once, and each option as the class codes it uses. A BT class carries its lecture's meetings too (Mã_lớp_kèm): the
planner has always counted them for clashes, but the table left them out, so a student did not see that MI2020 also
meets on T3 tiết 3-4 (2026-12-24).
"""
from __future__ import annotations

from app.core.timeutil import period_span
from mcp_servers.services.academic_registration import class_table

DAYS = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")


def _clock(meeting: dict) -> tuple[str, str] | None:
    """The meeting's times of day: as printed, else from its periods (QLĐT numbers them within the session)."""
    if meeting.get("clock"):
        start, end = meeting["clock"]
        return start, end
    if not meeting.get("periods") or not meeting.get("session"):
        return None
    first, last = meeting["periods"]
    shift = 6 if meeting["session"] == "C" and last <= 6 else 12 if meeting["session"] == "T" and last <= 2 else 0
    return period_span(f"{first + shift}-{last + shift}")


def lecture_of(row: dict, by_code: dict) -> dict | None:
    """The other class ``row`` goes with (the LT of a BT), when the table has it."""
    lecture = by_code.get(row.get("companion") or "")
    return lecture if lecture and lecture["class_code"] != row["class_code"] else None


def schedule_text(row: dict, by_code: dict) -> str | None:
    """The class's meetings, then those of the lecture it goes with."""
    parts = [class_table.meeting_text(meeting) for meeting in row.get("meetings") or []]
    lecture = lecture_of(row, by_code)
    if lecture and row.get("kind") != "TN" and lecture.get("meetings"):
        parts.append(f"kèm {lecture.get('kind') or 'lớp'} {lecture['class_code']}: "
                     + "; ".join(class_table.meeting_text(meeting) for meeting in lecture["meetings"]))
    return "; ".join(parts) or None


def _meetings(row: dict, by_code: dict) -> list[dict]:
    own = [(row, meeting) for meeting in row.get("meetings") or []]
    lecture = lecture_of(row, by_code)
    if lecture and row.get("kind") != "TN":  # a TN names its main class, which is in the option already
        own += [(lecture, meeting) for meeting in lecture.get("meetings") or []]
    shown = []
    for source, meeting in own:
        day, clock = str(meeting.get("weekday") or "").upper(), _clock(meeting)
        if day not in DAYS or clock is None:
            continue
        shown.append({"day": day, "start": clock[0], "end": clock[1], "session": meeting.get("session"),
                      "periods": "-".join(str(period) for period in meeting.get("periods") or []),
                      "weeks": class_table.compact_weeks(meeting.get("weeks") or []),
                      "room": str(meeting.get("room") or "")[:40],
                      "kind": source.get("kind") or "", "class_code": source["class_code"]})
    return shown


def _summary(meetings: list[dict]) -> str:
    """«4 ngày/tuần: T2, T3, T5, T6 · 2 buổi chiều»."""
    days = [day for day in DAYS if any(meeting["day"] == day for meeting in meetings)]
    parts = [f"{len(days)} ngày: {', '.join(days)}"] if days else []
    for session, name in (("C", "chiều"), ("T", "tối")):
        count = sum(meeting["session"] == session for meeting in meetings)
        if count:
            parts.append(f"{count} buổi {name}")
    if days and len(parts) == 1:
        parts.append("chỉ học sáng")
    return " · ".join(parts)


def card(options: list[list[dict]], table: list[dict], semester: str | None = None, *, courses=(), wishes: str = "",
         cohort: str = "", fixed=(), notes=()) -> dict:
    """The ``timetable_options`` action for the planned options (none: the card says so and still lets the student choose
    classes). ``courses``, ``wishes``, ``cohort`` and ``fixed`` are what was asked, for the card to plan again with."""
    by_code = {row["class_code"]: row for row in table}
    classes: dict[str, dict] = {}
    listed = []
    for option in options:
        drawn: list[dict] = []
        for entry in option:
            row = by_code.get(entry["class_code"], entry)
            if row["class_code"] not in classes:
                classes[row["class_code"]] = {
                    "class_code": row["class_code"], "course_code": row.get("course_code") or "",
                    "title": str(row.get("title") or "")[:120], "kind": row.get("kind") or "",
                    "seats": f"{row.get('registered') or 0}/{row['capacity']}" if row.get("capacity") else "",
                    "note": str(row.get("note") or "")[:120], "schedule": schedule_text(row, by_code) or "",
                    "meetings": _meetings(row, by_code)}
            drawn += classes[row["class_code"]]["meetings"]
        if option:
            listed.append({"class_codes": [entry["class_code"] for entry in option], "summary": _summary(drawn)})
    return {"type": "timetable_options", "semester": semester or "", "classes": list(classes.values()), "options": listed,
            "course_codes": list(courses), "wishes": wishes[:300], "cohort": cohort[:40], "fixed_classes": list(fixed),
            "notes": list(notes)}


def brief(options: list[list[dict]], shown: dict) -> str:
    """The options in a few lines, for a text beside the card: the codes to register, not the whole table again."""
    return "\n".join(f"Phương án {number}: {option['summary']}. Mã lớp: "
                     + ", ".join(f"{row['class_code']} ({row.get('course_code') or '?'} {row.get('kind') or ''})".replace(" )", ")")
                                 for row in rows)
                     for number, (rows, option) in enumerate(zip(options, shown["options"]), 1))
