"""Thời khóa biểu của chính sinh viên trên QLĐT («/tkb qldt», tool ``read_portal_timetable``): đọc trang «Thời khoá
biểu» trong cửa sổ Chrome đã đăng nhập (``qldt_portal._my_timetable``, chỉ đọc), hiện bảng các lớp, và chỉ khi sinh
viên yêu cầu thì lập bản nháp đưa các lớp vào lịch («/tkb qldt vào lịch», tool ``draft_portal_timetable_calendar``).

Không tự ghi gì: bản nháp đi qua «Cho phép một lần» của TaskAgent như mọi lần ghi lịch, dựng bằng đúng đường «đưa lớp
vào lịch» (``task_registration.registered_class_events``); buổi QLĐT ghi «nghỉ» không có nhắc (EXDATE). Lần đọc gần nhất được giữ trong bộ nhớ của app
``FRESH_SECONDS`` để bước đưa vào lịch không phải mở lại cổng; không lưu xuống đĩa.

Ô của trang (mẫu chủ dự án gửi 2026-12-09): «Học phần» = tên rồi «767793 - IT4998 (DATN)»; «Lịch học» = mỗi buổi là
«Sáng T3, Tuần: 3-19», «Tiết 5 - 6 [10:15 - 11:45]», phòng, «Kỳ AB»; sau «Thay đổi:» là các thay đổi đánh số, sau
«Lịch thi:» là các buổi thi («1. Mã 205567: Kíp 1 ngày 14-01-2027 tại D6-306», số thứ tự có khi không có; 2026-12-25). Dòng
không đọc được được báo, không đoán. Tên giảng viên, số buổi vắng và mã lớp trực tuyến không được giữ.
"""
from __future__ import annotations

import contextvars
import re
import time
import unicodedata
from datetime import date

from app.core import progress as steps
from app.core import school_calendar
from app.core.clock import now_local
from app.core.routing_text import fold
from app.core.tasks.intent_schema import Intent
from app.skill_runtime.academic_registration import task_registration
from mcp_servers.services.academic_registration import timetable
from app.skill_runtime.academic_registration.qldt_portal import SIGN_IN_WAIT, portal as qldt
from app.skill_runtime.personal_calendar import calendar_store
from mcp_servers.services.personal_calendar.models import is_class_event
from mcp_servers.services.timetable_lookup import lookup

FRESH_SECONDS = 30 * 60
AGENT_SIGN_IN_WAIT = 60  # the agent loop has 120 s for a whole turn (AGENT_MAX_SECONDS)
COURSE = re.compile(r"^(\d{5,7})\s*-\s*([A-Za-z]{2,4}\d{3,4}[A-Za-z]?)\s*(?:\(([^)]{1,20})\))?$")
SLOT = re.compile(r"^(Sáng|Chiều|Tối)\s+(T\s*[2-7]|CN)\s*,\s*Tuần\s*:?\s*(.+)$", re.I)
PERIODS = re.compile(r"^Tiết\s*(\d{1,2})\s*-\s*(\d{1,2})\s*(?:\[\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*\])?$", re.I)
PART = re.compile(r"^Kỳ\s+\S{1,4}$")
CHANGES = re.compile(r"^Thay đổi\s*:?$", re.I)
EXAMS = re.compile(r"^Lịch thi\s*:?$", re.I)
EXAM = re.compile(r"^(?:\d{1,2}\.\s*)?Mã\s+(\w{1,12})\s*:\s*Kíp\s+(\w{1,4})\s+ngày\s+(\d{1,2})-(\d{1,2})-(20\d{2})"
                  r"(?:\s+tại\s+(\S.{0,59}))?$", re.I)
WEEKDAYS = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")
CHANGE_DAY = re.compile(r"\b(\d{1,2})-(\d{1,2})-(20\d{2})\b")
# A cancelled meeting, as the page writes it: "1. Buổi học ngày 15-10-2026, từ 10:15 đến 11:45 tại D5-202 nghỉ …".
CANCELLED = re.compile(r"Buổi học ngày (\d{1,2})-(\d{1,2})-(20\d{2}),\s*từ (\d{1,2}):(\d{2}) đến \d{1,2}:\d{2}"
                       r"(?:\s+tại\s+\S+)?\s+nghỉ\b", re.I)
# Words of the other changes (a room or time moved, a make-up class): such a line is not read as a cancellation.
OTHER_CHANGE = re.compile(r"\b(?:doi|chuyen|bu|thay)\b")
ASKS = re.compile(r"\b(?:qldt|cong qldt|tren cong)\b")
UPDATE = re.compile(r"\b(?:cap nhat|sua theo|dong bo lai)\b")
READING = "Đọc thời khóa biểu của bạn trên cổng QLĐT"
_last: dict = {}


class PortalData(ValueError):
    """The page is not the timetable table this module knows: nothing from it is shown or drafted."""


def asks(args: str) -> bool:
    """«/tkb qldt …»: the student's own timetable on the portal, not the semester file."""
    return bool(ASKS.search(fold(args or "")))


def updates(args: str) -> bool:
    """«/tkb qldt cập nhật»: fix the classes already in the calendar from QLĐT (task_refresh.py)."""
    return bool(UPDATE.search(fold(args or "")))


def _exam(line: str) -> dict | None:
    """{code, slot, day, room} of one line under «Lịch thi:»; None when it is not the form this module knows. The hours of
    a «kíp» are not on the page, so they are not given."""
    found = EXAM.match(line)
    try:
        return found and {"code": found[1], "slot": found[2], "room": found[6],
                          "day": date(int(found[5]), int(found[4]), int(found[3]))}
    except ValueError:
        return None


def _schedule(lines: list[str]) -> dict:
    """{meetings, changes, exams, issues} of one «Lịch học» cell."""
    meetings, changes, exams, issues = [], [], [], []
    meeting, section = None, None
    for line in lines:
        if CHANGES.match(line) or EXAMS.match(line):
            section = "changes" if CHANGES.match(line) else "exams"
            continue
        if section == "changes":
            changes.append(line[:300])
            continue
        if section == "exams":
            exam = _exam(line)
            if exam:
                exams.append(exam)
            else:
                issues.append(f"lịch thi “{line[:120]}” không đọc được")
            continue
        slot = SLOT.match(line)
        if slot:
            meeting = {"weekday": timetable.weekday_of(slot[2]), "session": timetable.session_of(slot[1])}
            weeks = timetable.weeks_of(slot[3])
            if weeks:
                meeting["weeks"] = weeks
            else:
                meeting["weeks_unknown"] = True
                issues.append(f"tuần “{slot[3]}” không đọc được")
            if meeting["weekday"]:
                meetings.append(meeting)
            else:
                issues.append(f"thứ “{slot[2]}” không đọc được")
            continue
        periods = PERIODS.match(line)
        if meeting is not None and periods:
            meeting["periods"] = [int(periods[1]), int(periods[2])]
            if periods[3]:
                meeting["clock"] = [f"{int(periods[3]):02d}:{periods[4]}", f"{int(periods[5]):02d}:{periods[6]}"]
            continue
        if meeting is not None and PART.match(line):
            continue
        if meeting is not None and "room" not in meeting and "://" not in line and len(line) <= 60:
            meeting["room"] = line
            continue
        issues.append(f"dòng “{line[:80]}” không đọc được")
    return {"meetings": meetings, "changes": changes, "exams": exams, "issues": issues}


def parse(headers: list[str], rows: list[list[list[str]]]) -> list[dict]:
    """Classes from the table: the shape of ``timetable.rows_from_table`` (class_code, course_code, title, kind,
    meetings), plus ``changes``, ``exams`` and ``issues``. PortalData when the columns «Học phần» and «Lịch học» are missing."""
    columns = {timetable.key(title): index for index, title in enumerate(headers or [])}
    if "hocphan" not in columns or "lichhoc" not in columns:
        raise PortalData("thiếu cột Học phần hoặc Lịch học")
    get = lambda cells, name: [unicodedata.normalize("NFC", str(line)).strip() for line in
                               (cells[columns[name]] if columns[name] < len(cells) else []) if str(line).strip()]
    classes = []
    for cells in rows or []:
        if not isinstance(cells, list):
            raise PortalData("dòng không đúng dạng")
        course = get(cells, "hocphan")
        code = next((COURSE.match(line) for line in course if COURSE.match(line)), None)
        if code is None:
            if course:
                classes.append({"class_code": "", "title": course[0][:120], "meetings": [], "changes": [],
                                "exams": [], "issues": ["ô Học phần không có mã lớp và mã học phần"]})
            continue
        title = next((line for line in course if not COURSE.match(line)), "")
        classes.append({"class_code": code[1], "course_code": code[2].upper(), "title": title[:120] or None,
                        "kind": (code[3] or "").strip().upper() or None,
                        **_schedule(get(cells, "lichhoc"))})
    return classes


def _stop_pressed() -> bool:
    try:
        steps.checkpoint()
    except steps.Stopped:
        return True
    return False


def read(wait: int = SIGN_IN_WAIT, own_steps: bool = True) -> tuple[list[dict] | None, str]:
    """(classes, status) read from the portal now; status "finished", "authentication_required", "busy", "timeout",
    "data", "mismatch" or "unavailable". A finished read is kept for ``FRESH_SECONDS`` (``last``).

    ``own_steps=False`` in the agent loop, whose tool step already names the read: only the wait for the sign-in
    gets a line of its own there."""
    if own_steps:
        steps.report(READING)
    result = qldt.run("my_timetable")
    if result.get("status") == "authentication_required" and wait:
        # Wait in the window for the sign-in and go on by itself; Dừng is checked from the portal's thread.
        steps.report("Chờ bạn đăng nhập QLĐT trong cửa sổ trình duyệt")
        turn = contextvars.copy_context()
        result = qldt.run("my_timetable", wait, lambda: turn.run(_stop_pressed))
        if result.get("status") == "stopped":
            steps.checkpoint()  # raises Stopped: nothing was read
        else:
            steps.report(READING)
    status = result.get("status") or "unavailable"
    if status != "finished":
        return None, status
    try:
        classes = parse(result.get("headers") or [], result.get("rows") or [])
    except PortalData:
        return None, "data"
    _last.clear()
    _last.update(at=time.monotonic(), classes=classes, paged=bool(result.get("paged")), when=now_local())
    steps.detail(f"{len(classes)} lớp")
    return classes, "finished"


def last() -> list[dict] | None:
    """The classes of the latest read, while it is fresh."""
    if _last and time.monotonic() - _last["at"] <= FRESH_SECONDS:
        return _last["classes"]
    return None


NOTES = {
    "authentication_required": "Mình đã mở cổng QLĐT trong cửa sổ trình duyệt nhưng chưa thấy bạn đăng nhập. Bạn đăng nhập "
                               "trong cửa sổ đó (không gửi mật khẩu vào chat) rồi hỏi lại nhé.",
    "busy": "Cổng QLĐT đang làm một việc khác trong cửa sổ trình duyệt. Bạn hỏi lại sau ít phút nhé.",
    "timeout": "Cổng QLĐT không phản hồi nên mình chưa đọc được thời khóa biểu.",
    "data": "Trang Thời khoá biểu trên QLĐT không đúng dạng bảng mình biết (thiếu cột Học phần hoặc Lịch học), nên "
            "mình không dùng.",
}
UNREADABLE = "Mình chưa đọc được thời khóa biểu trên cổng QLĐT lúc này."


def note(status: str) -> str:
    return NOTES.get(status, UNREADABLE)


def _upcoming(changes: list[str], today: date) -> tuple[list[str], int]:
    """The changes dated today or later (or with no date), and how many earlier ones were left out."""
    kept, past = [], 0
    for line in changes:
        found = CHANGE_DAY.search(line)
        try:
            day = date(int(found[3]), int(found[2]), int(found[1])) if found else None
        except ValueError:
            day = None
        if day is not None and day < today:
            past += 1
        else:
            kept.append(line)
    return kept, past


def _year():
    """The school year of today: the portal shows the current timetable, and its weeks count from that year's week 1."""
    return school_calendar.year_of(now_local().date())


def semester() -> str | None:
    """A term code for the rows, only to find the school year (school_calendar.year_of_term reads the first four
    digits; the half is not used): the page names no term."""
    year = _year()
    return f"{year.week_one.year}1" if year else None


OFFER = ("Mình chưa đưa lớp nào vào lịch của bạn. Muốn có lịch nhắc cho các lớp này thì nhắn «đưa thời khóa biểu vào "
         "lịch»: app lập bản nháp để bạn xem rồi bấm «Cho phép một lần». Lớp đã đưa vào lịch từ trước mà QLĐT đổi "
         "phòng, giờ hay báo nghỉ: nhắn «cập nhật lịch học theo QLĐT».")


def _exam_table(classes: list[dict], today: date) -> list[str]:
    """The exams from today on, soonest first, as a table of their own; the earlier ones are counted."""
    exams = [(exam["day"], str(exam["slot"]), row, exam) for row in classes for exam in row.get("exams") or []]
    coming = sorted((entry for entry in exams if entry[0] >= today), key=lambda entry: entry[:2])
    lines = []
    if coming:
        lines += ["", "**Lịch thi trên QLĐT**", "", "| Môn | Lớp | Ngày thi | Kíp | Phòng | Mã thi |", "|---|---|---|---|---|---|"]
        for day, slot, row, exam in coming:
            name = " ".join(filter(None, (row.get("course_code"), row.get("title"))))
            lines.append("| " + " | ".join(lookup._cell(value) for value in [
                name, row.get("class_code"), f"{WEEKDAYS[day.weekday()]} {day:%d/%m/%Y}", slot, exam["room"], exam["code"]]) + " |")
    if len(exams) > len(coming):
        lines += ["", f"({len(exams) - len(coming)} buổi thi đã qua không hiện.)"]
    return lines


def render(classes: list[dict], paged: bool | None = None, offer: str = OFFER) -> str:
    """The classes as a table; ``paged`` None: as the student's latest read says."""
    paged = bool(_last.get("paged")) if paged is None else paged
    today = now_local().date()
    year = _year()
    lines = ["**Thời khóa biểu của bạn trên QLĐT**"]
    if year and year.week_of(today):
        lines.append(f"Hôm nay {today:%d/%m/%Y} là tuần {year.week_of(today)} của năm học {year.name}; cột Tuần là tuần "
                     "năm học, trong ngoặc là ngày buổi đầu và buổi cuối.")
    if not classes:
        return "\n".join(lines + ["", "Trang Thời khoá biểu trên QLĐT chưa có lớp nào của bạn."])
    lines += ["", "| Mã lớp | Mã HP | Tên HP | Loại | Thứ | Giờ | Tuần | Phòng |", "|---|---|---|---|---|---|---|---|"]
    for row in classes:
        head = [row.get("class_code"), row.get("course_code"), row.get("title"), row.get("kind")]
        if not row.get("meetings"):
            lines.append("| " + " | ".join(lookup._cell(value) for value in [*head, "—", "không có lịch cố định", "", ""]) + " |")
        for index, meeting in enumerate(row.get("meetings") or []):
            cells = head if index == 0 else ["", "", "", ""]
            lines.append("| " + " | ".join(lookup._cell(value) for value in [
                *cells, meeting.get("weekday"), lookup._time(meeting), lookup._weeks(meeting) + lookup._dates(meeting, year),
                meeting.get("room")]) + " |")
    lines += _exam_table(classes, today)
    changes, past = [], 0
    for row in classes:
        kept, gone = _upcoming(row.get("changes") or [], today)
        past += gone
        changes += [f"- {row.get('course_code') or row.get('title')} (lớp {row.get('class_code')}): {line}" for line in kept]
    if changes:
        lines += ["", "**Thay đổi QLĐT ghi cho các buổi sắp tới**", *changes]
    if past:
        lines += ["", f"({past} thay đổi của các buổi đã qua không hiện.)"]
    issues = [f"{row.get('class_code') or row.get('title')}: {issue}" for row in classes for issue in row.get("issues") or []]
    if issues:
        lines += ["", "Ô không đọc được trên trang: " + "; ".join(issues) + "."]
    if paged:
        lines += ["", "Bảng trên cổng có nhiều trang; mình chỉ đọc được trang đang hiện."]
    lines += ["", offer] if offer else []
    return "\n".join(lines)


def command_answer() -> tuple[str, str]:
    """(text, status) of «/tkb qldt»."""
    classes, status = read()
    if classes is None:
        return note(status), "needs_information"
    return render(classes), "done"


def cancelled(row: dict) -> list[tuple[date, str]]:
    """(day, "HH:MM" start) of each meeting the «Thay đổi» lines mark cancelled («… nghỉ»), once each. A line that also
    moves or makes up a meeting is not read here (its form is not known yet): it stays only in the answer."""
    found = set()
    for line in row.get("changes") or []:
        head = line.split("(", 1)[0]  # "(Lí do: …)" may hold any word
        match = CANCELLED.search(head)
        if not match or OTHER_CHANGE.search(fold(head[match.end():])):
            continue
        try:
            day = date(int(match[3]), int(match[2]), int(match[1]))
        except ValueError:
            continue
        found.add((day, f"{int(match[4]):02d}:{match[5]}"))
    return sorted(found)


def mark_cancelled(events: list, classes: list[dict]) -> None:
    """«Nghỉ theo QLĐT: dd/mm/yyyy, …» in the notes of the weekly event a cancelled meeting belongs to (same weekday,
    and the same start when both are known); helpers.prepare_events keeps those days off the series (EXDATE)."""
    by_code = {row.get("class_code"): row for row in classes}
    for event in events:
        start = event.start.strftime("%H:%M") if event.start else None
        days = [day for day, at in cancelled(by_code.get(event.class_code) or {})
                if event.weekdays and day.weekday() == event.weekdays[0] and (start is None or start == at)]
        if days:
            event.notes = ((event.notes or "") + "\nNghỉ theo QLĐT: " + ", ".join(f"{day:%d/%m/%Y}" for day in days)).strip()


def calendar_events(classes: list[dict], codes: list[str] | None = None) -> tuple[list, list[str]]:
    """(EventDraft list, notes): the weekly class events of the classes (all, or those of ``codes``), as «đưa lớp vào
    lịch» builds them; a class with no readable meeting, or already in the calendar, is left out with a note."""
    wanted = {str(code).strip().upper() for code in codes or [] if str(code).strip()}
    saved = {str(event.get("class_code")) for event in calendar_store.all_events()
             if is_class_event(event) and event.get("class_code")}
    term = semester()
    picked, notes = [], []
    for row in classes:
        code = row.get("class_code") or ""
        if wanted and code not in wanted and str(row.get("course_code") or "").upper() not in wanted:
            continue
        name = f"{row.get('course_code') or row.get('title')} (lớp {code or '?'})"
        if not code:
            notes.append(f"{name}: không có mã lớp")
        elif code in saved:
            notes.append(f"{name}: đã có trong lịch (sửa theo QLĐT: nhắn «cập nhật lịch học theo QLĐT»)")
        elif not row.get("meetings"):
            notes.append(f"{name}: không có lịch học cố định trên cổng")
        elif any(meeting.get("weeks_unknown") for meeting in row["meetings"]):
            notes.append(f"{name}: tuần học không đọc được")
        else:
            picked.append({**row, "term": term})
    if wanted and not picked and not notes:
        notes.append("không thấy " + ", ".join(sorted(wanted)) + " trong thời khóa biểu vừa đọc")
    events = task_registration.registered_class_events(picked)
    mark_cancelled(events, picked)
    return events, notes


def calendar_intent(classes: list[dict], codes: list[str] | None = None) -> tuple[Intent | None, str]:
    """(calendar_add intent, '') to draft, or (None, why nothing is drafted)."""
    events, notes = calendar_events(classes, codes)
    if not events:
        return None, ("Không có lớp nào để đưa vào lịch" + (": " + "; ".join(notes) if notes else "") + ".")[:900]
    intent = Intent(action="calendar_add", continuation=False, events=events)
    return intent, ("Không đưa vào bản nháp: " + "; ".join(notes) + ".") if notes else ""
