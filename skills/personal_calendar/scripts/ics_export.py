"""Tệp lịch học (.ics, RFC 5545) để nhập vào ứng dụng lịch của điện thoại mà không cần Google: ``GET
/v1/calendar/classes.ics``.

Chỉ đọc các buổi học đã lưu trên máy (TKB đã ghi nhận ở hồ sơ học tập và lớp đã đưa vào lịch nhắc), mỗi lớp một
VEVENT lặp hàng tuần với RRULE và EXDATE như bản sao Google (``google_calendar.event_body``): tuần không học và ngày lễ
đã bị bỏ khỏi chuỗi. Tải về chỉ ghi một tệp trên máy của sinh viên (trang hỏi nơi lưu); không gửi đi đâu, không ghi
lên Google. Chỉ trang của app trên máy này được tải (``require_loopback_origin``).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Request, Response

from app.core.clock import LOCAL_TZ, LOCAL_TZ_NAME, LOCAL_UTC_OFFSET, now_local
from app.core.http_guard import require_loopback_origin
from skills.personal_calendar.scripts import telegram_calendar
from skills.personal_calendar.scripts.models import is_class_event
from mcp_servers.services.study_profile import private_graph

router = APIRouter(prefix="/v1/calendar", tags=["calendar"])
URL = "/v1/calendar/classes.ics"
FILENAME = "lich-hoc.ics"
TZID = LOCAL_TZ_NAME
OFFSET = LOCAL_UTC_OFFSET.replace(":", "")  # one fixed offset all year (no daylight saving here)
RRULE = re.compile(r"^RRULE:[A-Z0-9=;,+-]+$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CLOCK = re.compile(r"^\d{2}:\d{2}(?::\d{2})?$")


def class_events() -> list[dict]:
    """Buổi học đã lưu trên máy (hồ sơ học tập và lịch nhắc), bỏ bản trùng; điểm vá cho test."""
    events = {event["id"]: event for event in [*private_graph.schedule(), *telegram_calendar.all_events()]
              if event.get("id")}
    return sorted((event for event in events.values() if is_class_event(event)),
                  key=lambda event: (str(event.get("day")), str(event.get("start")), str(event.get("title"))))


def _text(value: object) -> str:
    """TEXT của RFC 5545: thoát \\ ; , và xuống dòng."""
    return (str(value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", ""))


def _fold(line: str) -> list[str]:
    """Gấp dòng dài quá 75 octet (UTF-8) thành các dòng tiếp bắt đầu bằng một dấu cách, không cắt giữa ký tự."""
    parts, current, size, limit = [], "", 0, 75
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > limit:
            parts.append(current)
            current, size, limit = "", 0, 74  # a continuation line starts with one space
        current += char
        size += width
    parts.append(current)
    return [parts[0], *(" " + part for part in parts[1:])]


def _local(day: str, clock: str) -> str:
    return day.replace("-", "") + "T" + (clock + ":00")[:8].replace(":", "")


def _event_lines(event: dict, stamp: str) -> list[str]:
    day, start, end = str(event.get("day") or ""), str(event.get("start") or ""), str(event.get("end") or "")
    end_day = str(event.get("end_day") or day)
    if not (DAY.match(day) and DAY.match(end_day) and CLOCK.match(start) and CLOCK.match(end)):
        return []  # a class still without its day or time is not a calendar entry yet
    lines = ["BEGIN:VEVENT", f"UID:{_text(event['id'])}@bk-agent.local", f"DTSTAMP:{stamp}",
             f"DTSTART;TZID={TZID}:{_local(day, start)}", f"DTEND;TZID={TZID}:{_local(end_day, end)}"]
    rules = [rule for rule in event.get("recurrence") or [] if isinstance(rule, str) and RRULE.match(rule)]
    if rules:
        lines.append(rules[0])
        skipped = sorted({datetime.fromisoformat(value).astimezone(LOCAL_TZ).strftime("%Y%m%dT%H%M%S")
                          for value in event.get("excluded_starts") or []})
        if skipped:
            lines.append(f"EXDATE;TZID={TZID}:" + ",".join(skipped))
    lines.append("SUMMARY:" + _text(event.get("title") or "Buổi học"))
    if event.get("room"):
        lines.append("LOCATION:" + _text(event["room"]))
    if event.get("notes"):
        lines.append("DESCRIPTION:" + _text(event["notes"]))
    minutes = event.get("reminder_minutes")
    if isinstance(minutes, int) and 0 <= minutes <= 40320:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + _text(event.get("title") or "Buổi học"),
                  f"TRIGGER:-PT{minutes}M", "END:VALARM"]
    return lines + ["END:VEVENT"]


def calendar_text(events: list[dict], now: datetime | None = None) -> str:
    stamp = (now or now_local()).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//BK-Agent//Lich hoc//VI", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "X-WR-CALNAME:Lịch học", f"X-WR-TIMEZONE:{TZID}",
             "BEGIN:VTIMEZONE", f"TZID:{TZID}", "BEGIN:STANDARD", "DTSTART:19700101T000000", f"TZOFFSETFROM:{OFFSET}",
             f"TZOFFSETTO:{OFFSET}", f"TZNAME:{OFFSET[:3]}", "END:STANDARD", "END:VTIMEZONE"]
    for event in events:
        lines += _event_lines(event, stamp)
    lines.append("END:VCALENDAR")
    return "".join(part + "\r\n" for line in lines for part in _fold(line))


@router.get("/classes.ics")
def classes_ics(request: Request) -> Response:
    require_loopback_origin(request)
    return Response(calendar_text(class_events()), media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{FILENAME}"', "Cache-Control": "no-store"})
