"""«/homnay», «/tkb hôm nay | mai | tuần này | tuần sau | tuần N | dd/mm»: các buổi học trong lịch đã lưu trên máy;
«/tkb xuất»: nút tải tệp .ics của các lớp đó (``mcp_servers.services.personal_calendar.ics``).

Chỉ đọc: TKB đã ghi nhận và lớp đã đưa vào lịch (qua ``wayfinding.next_class._events``, cùng nguồn với «lớp tiếp
theo»), tuần năm học và ngày lễ từ config/school_calendar.yaml (``app.core.school_calendar``), và cảnh báo hai lớp
liền nhau không kịp đi bộ (``wayfinding.transfers``). Không đọc file TKB của kỳ, không gọi cổng QLĐT hay Google.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.core import school_calendar
from app.core.clock import LOCAL_TZ, now_local
from app.core.routing_text import fold
from mcp_servers.services.personal_calendar import ics
from mcp_servers.services.personal_calendar.models import is_class_event
from mcp_servers.services.wayfinding import next_class, transfers

WEEKDAYS = next_class.WEEKDAYS
TODAY = re.compile(r"\b(?:hom nay|hnay|homnay)\b")
TOMORROW = re.compile(r"\b(?:ngay mai|mai)\b")
THIS_WEEK = re.compile(r"\btuan (?:nay|hien tai)\b")
NEXT_WEEK = re.compile(r"\btuan (?:sau|toi)\b")
WEEK_N = re.compile(r"\btuan (?:thu )?(\d{1,2})\b")
EXPORT = re.compile(r"\b(?:xuat|ics|export|tai ve|tai file|tai tep)\b")
DATE = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(20\d{2}))?(?![\d/])")
SAVE_HINT = ("Bạn lưu TKB bằng cách dán bảng lớp rồi nhắn «ghi nhận TKB này», hoặc «đưa các lớp vừa đăng ký vào lịch» "
             "sau khi đăng ký.")
USAGE = "«hôm nay học gì», «mai học gì», «lịch học tuần này», «tuần sau», «tuần 12» hoặc «24/11»"


def export_answer() -> tuple[str, str] | tuple[str, str, list[dict]]:
    """«/tkb xuất»: nút tải tệp .ics các lớp đã lưu (``ics``); chỉ tạo tệp trên máy, không gửi đi đâu."""
    ready = [event for event in ics.class_events() if event.get("day") and event.get("start") and event.get("end")]
    if not ready:
        return f"Mình chưa có lớp nào đã lưu đủ ngày và giờ để xuất. {SAVE_HINT}", "needs_information"
    text = (f"Tệp lịch học gồm {len(ready)} lớp, mỗi lớp một chuỗi hàng tuần đã bỏ tuần không học và ngày lễ. Bấm "
            "«Tải tệp lịch học (.ics)», chọn nơi lưu, rồi mở tệp trên điện thoại hoặc nhập vào Google Calendar, Outlook "
            "hay Apple Calendar. Tệp chỉ nằm trên máy bạn; app không gửi đi đâu. Lớp sửa hay hủy sau này không tự đổi "
            "trong tệp đã nhập: xuất lại rồi nhập lại.")
    return text, "done", [{"type": "file_download", "url": ics.URL, "filename": ics.FILENAME,
                           "label": "Tải tệp lịch học (.ics)"}]


def parse(args: str, today: date) -> tuple[str, date, int] | str | None:
    """(nhãn, ngày đầu, số ngày) của khoảng được hỏi (nhãn rỗng khi hỏi một ngày cụ thể); chuỗi là lời báo lỗi; None khi tham số không hỏi ngày/tuần."""
    value = fold(args or "")
    if WEEK_N.search(value):
        week = int(WEEK_N.search(value)[1])
        year = school_calendar.year_of(today) or next((item for item in school_calendar.years()
                                                       if item.week_one > today), None)
        if year is None:
            return "Mình chưa có kế hoạch năm học chứa hôm nay nên chưa biết tuần năm học."
        monday = year.monday(week)
        if monday is None:
            return f"Năm học {year.name} chỉ có tuần 1 đến tuần {year.weeks}."
        return f"Tuần {week}", monday, 7
    if THIS_WEEK.search(value):
        return "Tuần này", today - timedelta(days=today.weekday()), 7
    if NEXT_WEEK.search(value):
        return "Tuần sau", today - timedelta(days=today.weekday()) + timedelta(days=7), 7
    if TODAY.search(value):
        return "Hôm nay", today, 1
    if TOMORROW.search(value):
        return "Ngày mai", today + timedelta(days=1), 1
    found = DATE.search(value)
    if found:
        try:
            day = date(int(found[3] or today.year), int(found[2]), int(found[1]))
        except ValueError:
            return f"Ngày «{found[0]}» không hợp lệ."
        return "", day, 1  # the header already gives the date
    return None


def _week_text(day: date) -> str:
    year = school_calendar.year_of(day)
    week = year.week_of(day) if year else None
    return f"tuần {week} năm học {year.name}" if week else "ngoài các năm học đã có kế hoạch"


def _meetings(events: list[dict], first: date, days: int) -> dict[date, list[tuple[datetime, datetime, dict]]]:
    begin = datetime.combine(first, time.min, LOCAL_TZ)
    end = begin + timedelta(days=days)
    found: dict[date, list] = {}
    for event in events:
        if not is_class_event(event):
            continue
        for start, finish in next_class._occurrences(event, begin, end):
            found.setdefault(start.date(), []).append((start, finish, event))
    return {day: sorted(items, key=lambda item: (item[0], item[1])) for day, items in sorted(found.items())}


def _line(start: datetime, finish: datetime, event: dict) -> str:
    room = str(event.get("room") or "").strip() or "chưa ghi phòng"
    return f"- {start:%H:%M}–{finish:%H:%M} · {event.get('title') or 'Buổi học'} · {room}"


def _transfer_line(item: transfers.Transfer, with_day: bool) -> str:
    day = f"{WEEKDAYS[item.first.weekday()]} {item.first:%d/%m}: " if with_day else ""
    return (f"- ⚠️ {day}hết {item.before_end:%H:%M} ở {item.before_room}, {item.after_start:%H:%M} vào {item.after_room}: "
            f"nghỉ {item.gap} phút, đi bộ khoảng {item.walk} phút.")


@dataclass(frozen=True, slots=True)
class Words:
    """What the answer calls the timetable it read, why it may be empty, and its last line."""
    timetable: str
    missing: str
    footer: str


SAVED = Words("lịch đã lưu", "lớp chưa lưu",
              "Chỉ gồm lịch học đã lưu trên máy (TKB đã ghi nhận, lớp đã đưa vào lịch); lịch cá nhân khác xem bằng "
              "«lịch hôm nay» hoặc «lịch tuần này». Tải lịch học thành tệp .ics: nhắn «xuất lịch học».")
GIVEN = Words("lịch gửi kèm", "lớp không có trong events", "Chỉ gồm các buổi học gửi kèm lời gọi (events).")


def answer(args: str, today: date | None = None) -> tuple | None:
    """(chữ, trạng thái[, actions]) cho khoảng ngày/tuần được hỏi hay «xuất»; None khi tham số không hỏi ngày, tuần
    hay xuất tệp (khi đó /tkb tra file TKB)."""
    today = today or now_local().date()
    if EXPORT.search(fold(args or "")):
        return export_answer()
    span = parse(args, today)
    if span is None:
        return None
    if isinstance(span, str):
        return f"{span} Cú pháp: {USAGE}.", "needs_information"
    label, first, days = span
    events = next_class._events()
    if not any(is_class_event(event) for event in events):
        return f"Mình chưa thấy lịch học nào đã lưu trên máy. {SAVE_HINT}", "needs_information"
    return _text(label, first, days, events, SAVED), "done"


def answer_for(events: list[dict], when: str, today: date | None = None) -> tuple[str, str]:
    """``answer`` for the classes the caller sent (personal_calendar/given_events.py): an agent outside the app asking
    for its own user. Nothing saved on this computer is read."""
    span = parse(when, today or now_local().date())
    if span is None:
        return (f"Chưa hiểu khoảng ngày «{when}». Ghi «hôm nay», «mai», «tuần này», «tuần sau», «tuần 12» hoặc «24/11».",
                "needs_information")
    if isinstance(span, str):
        return span, "needs_information"
    return _text(*span, events, GIVEN), "done"


def _text(label: str, first: date, days: int, events: list[dict], words: Words) -> str:
    meetings = _meetings(events, first, days)
    last = first + timedelta(days=days - 1)
    year = school_calendar.year_of(first)
    holidays = [(day, year.holidays[day]) for day in (first + timedelta(days=n) for n in range(days))
                if year and day in year.holidays]
    begin = datetime.combine(first, time.min, LOCAL_TZ)
    tight, _ = transfers.find(events, begin, begin + timedelta(days=days))
    if days == 1:
        head = f"{label}, " if label else ""
        lines = [f"**{head}{WEEKDAYS[first.weekday()]} {first:%d/%m/%Y}** ({_week_text(first)})", ""]
        lines += [f"Nghỉ lễ: {name}." for _, name in holidays]
        lines += [_line(*item) for item in meetings.get(first, [])] or [f"Không có buổi học nào trong {words.timetable}."]
        lines += [_transfer_line(item, False) for item in tight]
    else:
        lines = [f"**{label} ({first:%d/%m}–{last:%d/%m/%Y}, {_week_text(first)})**"]
        lines += [f"Nghỉ lễ {WEEKDAYS[day.weekday()]} {day:%d/%m}: {name}." for day, name in holidays]
        for day, items in meetings.items():
            lines += ["", f"**{WEEKDAYS[day.weekday()]} {day:%d/%m}**", *[_line(*item) for item in items]]
        if not meetings:
            lines += ["", f"Không có buổi học nào trong {words.timetable} (tuần nghỉ, tuần thi hay {words.missing})."]
        if tight:
            lines += ["", *[_transfer_line(item, True) for item in tight]]
    if tight:
        lines += ["", transfers.NOTE]
    return "\n".join([*lines, "", words.footer])
