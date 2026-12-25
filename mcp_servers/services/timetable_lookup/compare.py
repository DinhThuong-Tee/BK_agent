"""«/tkb đối chiếu [kỳ]»: so các lớp đã lưu trên máy với file TKB của kỳ (data/tkb), báo lớp nào lệch.

File TKB được Trường cập nhật giữa kỳ (đổi phòng, đổi giờ, đổi tuần, hủy lớp) mà lịch đã lưu không tự đổi. Ở đây chỉ
đọc: buổi của file dựng bằng đúng ``task_registration.registered_class_events`` như khi đưa lớp vào lịch (giờ tiết CTT,
«Tuần học»), rồi so từng buổi theo thứ trong tuần với lịch đã lưu (cùng nguồn với «lớp tiếp theo»). Không sửa gì: muốn
sửa thì qua tác vụ lịch (bản nháp → «Cho phép một lần»). Chỉ xét lớp đã lưu còn buổi từ hôm nay trở đi, để lớp của kỳ
trước không bị báo «không còn trong file».
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from app.core import school_calendar
from app.core.clock import now_local
from app.core.routing_text import fold
from app.core.timeutil import period_span, rrule_weekdays
from app.skill_runtime.academic_registration import task_registration
from mcp_servers.services.academic_registration import timetable
from mcp_servers.services.personal_calendar.models import is_class_event
from mcp_servers.services.wayfinding import next_class

WORDS = ("doi chieu", "so sanh", "kiem tra thay doi", "cap nhat")
DAY_NAMES = next_class.WEEKDAYS


@dataclass(frozen=True, slots=True)
class Meeting:
    weekday: int
    start: str          # "HH:MM", "" when not known
    end: str
    room: str
    weeks: tuple[int, ...]

    def when(self) -> str:
        hours = f" {self.start}–{self.end}" if self.start else ""
        return f"{DAY_NAMES[self.weekday]}{hours}" + (f" ở {self.room}" if self.room else "")


def asks(args: str) -> bool:
    value = fold(args or "")
    return any(word in value for word in WORDS)


def _room(text: object) -> str:
    return " ".join(str(text or "").split())


def _same_room(a: str, b: str) -> bool:
    return a.replace(" ", "").upper() == b.replace(" ", "").upper()


def _weeks_text(weeks: tuple[int, ...]) -> str:
    return task_registration.class_table.compact_weeks(list(weeks)) if weeks else "?"


def saved_meeting(event: dict) -> Meeting | None:
    rule = next((rule for rule in event.get("recurrence") or [] if str(rule).startswith("RRULE:")), "")
    days = rrule_weekdays(rule) if rule else []
    if not days and event.get("day"):
        try:
            days = [date.fromisoformat(str(event["day"])).weekday()]
        except ValueError:
            days = []
    if not days:
        return None
    return Meeting(days[0], str(event.get("start") or "")[:5], str(event.get("end") or "")[:5], _room(event.get("room")),
                   tuple(school_calendar.weeks_in_notes(str(event.get("notes") or ""))))


def file_meetings(row: dict, term: str | None) -> list[Meeting]:
    found = []
    for draft in task_registration.registered_class_events([{**row, "term": row.get("term") or term}]):
        start, end = draft.start or "", draft.end or ""
        if not start and getattr(draft, "periods", None):
            start, end = period_span(draft.periods) or ("", "")
        found.append(Meeting(draft.weekdays[0], str(start)[:5], str(end)[:5], _room(draft.room),
                             tuple(school_calendar.weeks_in_notes(draft.notes or ""))))
    return found


def _current(event: dict, today) -> bool:
    """The class still meets from today on (a class of an earlier term is not compared)."""
    return bool(next_class._occurrences(event, today, today + timedelta(days=366)))


def differences(saved: list[Meeting], expected: list[Meeting]) -> list[str]:
    notes, left = [], list(expected)
    for meeting in saved:
        twin = next((item for item in left if item.weekday == meeting.weekday), None)
        if twin is None:
            notes.append(f"file không còn buổi {meeting.when()}")
            continue
        left.remove(twin)
        if twin.start and (meeting.start, meeting.end) != (twin.start, twin.end):
            notes.append(f"{DAY_NAMES[meeting.weekday]} đổi giờ {meeting.start}–{meeting.end} → {twin.start}–{twin.end}")
        if twin.room and not _same_room(meeting.room, twin.room):
            notes.append(f"{DAY_NAMES[meeting.weekday]} đổi phòng {meeting.room or 'chưa ghi'} → {twin.room}")
        if twin.weeks and meeting.weeks and meeting.weeks != twin.weeks:
            notes.append(f"{DAY_NAMES[meeting.weekday]} đổi tuần học {_weeks_text(meeting.weeks)} → {_weeks_text(twin.weeks)}")
    notes += [f"file có thêm buổi {item.when()} mà lịch đã lưu chưa có" for item in left]
    return notes


@dataclass(frozen=True, slots=True)
class Report:
    term: str | None
    name: str
    compared: int
    changed: tuple[str, ...]      # one Markdown line per class that differs from the file
    no_code: int


NOTHING_SAVED = ("Mình chưa thấy lớp nào đã lưu (còn buổi từ hôm nay) có mã lớp để đối chiếu{extra}. Bạn ghi nhận TKB "
                 "hoặc «đưa các lớp vừa đăng ký vào lịch» trước nhé.")
NOTHING_GIVEN = "Không lớp nào trong events vừa có class_code vừa còn buổi từ hôm nay để đối chiếu{extra}."


def check(semester: str | None, folder=None) -> Report | tuple[str, str]:
    """``compare`` on the classes saved on this computer."""
    return compare(next_class._events, semester, folder, NOTHING_SAVED)


def compare(read_events, semester: str | None, folder, nothing: str) -> Report | tuple[str, str]:
    """The classes ``read_events()`` gives against the term's file, or (text, "needs_information") when there is no
    file, no class in it or nothing to compare (``nothing``)."""
    today = now_local()
    rows, name = timetable.load(folder, semester)
    if not name:
        note = timetable.missing_term_note(semester, folder)
        return f"{note or 'Mình chưa có file thời khóa biểu để đối chiếu.'} {timetable.SEND_FILE}", "needs_information"
    if not rows:
        return (timetable.unreadable_note(semester, folder) or f"File thời khóa biểu {name} không đọc được lớp nào."), \
            "needs_information"
    term = semester or timetable.file_term((folder or timetable.FOLDER) / name)
    year = school_calendar.year_of_term(term)
    by_code: dict[str, list[dict]] = {}
    no_code = 0
    for event in read_events():
        if not is_class_event(event) or not _current(event, today):
            continue
        if year and event.get("school_year") and event["school_year"] != year.name:
            continue
        if event.get("class_code"):
            by_code.setdefault(str(event["class_code"]), []).append(event)
        else:
            no_code += 1
    if not by_code:
        extra = f" ({no_code} lịch học không có mã lớp nên không đối chiếu được)" if no_code else ""
        return nothing.format(extra=extra), "needs_information"
    rows_by_code = {row["class_code"]: row for row in rows}
    lines = []
    for code, events in sorted(by_code.items()):
        title = str(events[0].get("title") or f"lớp {code}")
        row = rows_by_code.get(code)
        if row is None:
            lines.append(f"- **{title}**: không còn trong file (có thể đã hủy hoặc đổi mã lớp).")
            continue
        notes = differences([meeting for meeting in map(saved_meeting, events) if meeting], file_meetings(row, term))
        status = str(row.get("status") or "")
        if "huy" in fold(status):
            notes.insert(0, f"file ghi trạng thái «{status}»")
        if notes:
            lines.append(f"- **{title}**: " + "; ".join(notes) + ".")
    return Report(term, name, len(by_code), tuple(lines), no_code)


FIX_HINT = ("Lịch đã lưu không tự đổi. Nhắn «sửa lịch học theo file TKB» để lập bản nháp sửa phòng, giờ và tuần học "
            "của các lịch nhắc theo file (lưu sau khi bạn bấm «Cho phép một lần»); lớp đã hủy hay không còn trong file "
            "thì xóa lịch đó.")


def answer(args: str, semester: str | None, folder=None) -> tuple[str, str]:
    return _text(check(semester, folder), "đã lưu", ["", FIX_HINT])


def answer_for(events: list[dict], semester: str | None, folder=None) -> tuple[str, str]:
    """``answer`` for the classes the caller sent (personal_calendar/given_events.py): an agent outside the app asking
    for its own user. Nothing saved on this computer is read, only the university's timetable file."""
    return _text(compare(lambda: events, semester, folder, NOTHING_GIVEN), "gửi kèm", [])


def _text(report: Report | tuple[str, str], which: str, hint: list[str]) -> tuple[str, str]:
    if isinstance(report, tuple):
        return report
    head = f"**Đối chiếu {report.compared} lớp {which} với file TKB kỳ {report.term or '?'}** (file {report.name})"
    if not report.changed:
        body = [f"Lịch {which} khớp với file: không lớp nào đổi giờ, phòng, tuần học hay bị hủy."]
    else:
        body = [f"{len(report.changed)} lớp lệch với file:", *report.changed, *hint]
    if report.no_code:
        body.append(f"{report.no_code} lịch học không có mã lớp nên không đối chiếu được.")
    body += ["", "File TKB là bản Trường công bố lúc tải về; trạng thái trực tiếp xem trên cổng QLĐT."]
    return "\n".join([head, "", *body]), "done"
