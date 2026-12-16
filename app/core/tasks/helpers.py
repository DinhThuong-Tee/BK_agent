"""Shared response and calendar-event helpers for conversational tasks."""
from __future__ import annotations

from datetime import date, datetime, timedelta, time
from uuid import UUID, uuid5

from pydantic import ValidationError, model_validator

from app.core.clock import LOCAL_TZ
from app.core import school_calendar
from app.core.timeutil import period_span, rrule_parts, rrule_until
from mcp_servers.services.personal_calendar.models import Lesson
from app.schemas import ChatResponse, RetrievalMode, RetrievalStatus


OVERNIGHT_LIMIT = timedelta(hours=12)  # an end before the start means "next day" only for an event this short


class ChatLesson(Lesson):
    """Chat events may end the next day, including an inferred duration."""
    end_day: date | None = None

    @model_validator(mode="after")
    def validate_times(self):
        if self.end_day is None or self.end_day == self.day:
            return super().validate_times()
        if self.end_day != self.day + timedelta(days=1):
            raise ValueError("Lịch chỉ được kéo dài sang ngày kế tiếp.")
        if not self.title.strip():
            raise ValueError("Tên sự kiện không được để trống.")
        self.title = self.title.strip()
        if any(value.tzinfo or value.second or value.microsecond for value in (self.start, self.end)):
            raise ValueError("Giờ phải có dạng HH:MM, theo giờ Việt Nam.")
        return self


def reply(text, status="done", actions=None, links=None):
    """A task reply. ``links``: None for text the app composed (its links stay clickable); the source addresses, or
    [], for text a model wrote, so an address it made up is shown as plain text (review F026, ChatResponse.links)."""
    return ChatResponse(answer=text, citations=[], generated_by="task-agent",
        retrieval=RetrievalStatus(linear=False, graph=False, selected_mode=RetrievalMode.AUTO,
                                  selection_reason="Thực hiện tác vụ theo yêu cầu hội thoại"),
        task_status=status, actions=actions or [], links=links)


def event_description(event):
    """One Google event as a line, in Vietnam time (Google may store UTC or another zone: "…T02:00:00Z")."""
    start = event.get("start", {})
    when = start.get("dateTime")
    if when:
        try:
            moment = datetime.fromisoformat(when.replace("Z", "+00:00"))
            if moment.tzinfo:
                when = moment.astimezone(LOCAL_TZ).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            pass
    else:
        when = start.get("date", "")
    return f"{event['title']} — {when}"


def prepare_events(intent, task_id, now, reject_past=False, require_repeat_until=False):
    """``reject_past``: a reminder set for a time already gone would never fire, yet the chat said it was
    scheduled (review F108). The personal calendar passes True; a timetable read into the study profile may
    rightly hold dates that have passed, so the default keeps them.

    ``require_repeat_until``: a new weekly reminder without an end date became a series without end
    (``RRULE`` without ``UNTIL``) and kept firing forever. The personal calendar passes True when it creates
    events, so the student is asked until when (skill_specs CAL-03)."""
    events, missing = [], []
    for index, draft in enumerate(intent.events):
        row = draft.model_dump(mode="json")
        label = draft.title or f"Sự kiện {index + 1}"
        if any(day not in range(7) for day in draft.weekdays):
            missing.append(f"{label}: thứ lặp phải từ thứ Hai đến Chủ nhật")
            continue
        day = draft.day
        start_time = draft.start
        end_time = draft.end
        if draft.periods:
            block = period_span(draft.periods)
            if not block:
                missing.append(f"{label}: chưa có quy đổi tiết {draft.periods} (tiết 1–14)")
                continue
            converted_start, converted_end = (time.fromisoformat(value) for value in block)
            if (start_time and start_time != converted_start) or (end_time and end_time != converted_end):
                missing.append(f"{label}: giờ và tiết không khớp bảng quy đổi")
                continue
            start_time, end_time = converted_start, converted_end
        series = class_weeks(draft, day, now)
        repeat_until = draft.repeat_until
        if series and start_time:
            upcoming = [one for one in series.dates
                        if not reject_past or datetime.combine(one, start_time, LOCAL_TZ) > now]
            if not upcoming:
                missing.append(f"{label}: các buổi học của lớp này (đến {series.last:%d/%m/%Y}) đã qua hết.")
                continue
            if day is None or day <= series.first:
                day = upcoming[0] if upcoming else series.first
            repeat_until = repeat_until or series.last
        if day is None and draft.weekdays and start_time:
            candidates = []
            for weekday in set(draft.weekdays):
                offset = (weekday - now.weekday()) % 7
                candidate = now.date() + timedelta(days=offset)
                if datetime.combine(candidate, start_time, LOCAL_TZ) <= now:
                    candidate += timedelta(days=7)
                candidates.append(candidate)
            day = min(candidates)
        if reject_past and draft.weekdays and day is not None and start_time and datetime.combine(day, start_time, LOCAL_TZ) <= now:
            # A weekly event whose first day has passed starts at its next session: before, the passed sessions
            # were listed as missed reminders right after saving (skills review #76).
            day = now.date()
            while day.weekday() not in draft.weekdays or datetime.combine(day, start_time, LOCAL_TZ) <= now:
                day += timedelta(days=1)
        end = end_time
        defaulted = bool(start_time and end is None and draft.duration_minutes is None)
        end_day = None
        # One rule past midnight (skills review #25): an end at or before the start, or a duration that crosses
        # midnight, ends the next day; before, "23h–1h" failed with a raw validation error and a duration was refused.
        if defaulted or (start_time and draft.duration_minutes and end is None):
            minutes = 30 if defaulted else draft.duration_minutes
            calculated = datetime.combine(day or now.date(), start_time) + timedelta(minutes=minutes)
            end = calculated.time()
            if calculated.date() != (day or now.date()):
                end_day = calculated.date()
        elif start_time and end is not None and end < start_time and day is not None and \
                datetime.combine(day + timedelta(days=1), end) - datetime.combine(day, start_time) <= OVERNIGHT_LIMIT:
            end_day = day + timedelta(days=1)  # "23h–1h"; "14h–12h" stays an error, not a 22-hour event
        absent = [name for name, value in [("nội dung công việc", draft.title), ("ngày cụ thể hoặc thứ lặp hàng tuần", day), ("giờ bắt đầu", start_time)] if not value]
        if absent:
            missing.append(f"{label}: cần {', '.join(absent)}")
            continue
        if require_repeat_until and draft.weekdays and not repeat_until:
            missing.append(f"{label}: lặp hằng tuần đến ngày nào? Cho mình ngày dừng lặp (ví dụ đến hết 31/12).")
            continue
        try:
            valid = ChatLesson(title=draft.title, day=day, start=start_time, end=end, end_day=end_day, room=draft.room,
                           reminder_minutes=draft.reminder_minutes, category=draft.category, status=draft.status)
            if repeat_until and repeat_until < day:
                raise ValueError("Ngày dừng lặp phải từ ngày bắt đầu trở đi.")
            if draft.weekdays and day.weekday() not in draft.weekdays:
                raise ValueError("Ngày đầu tiên không khớp thứ yêu cầu lặp.")
            if reject_past and not draft.weekdays and datetime.combine(day, start_time, LOCAL_TZ) <= now:
                raise ValueError("Thời điểm này đã qua; hãy chọn ngày giờ trong tương lai.")
            if reject_past and draft.weekdays and repeat_until and repeat_until < now.date():
                raise ValueError("Ngày dừng lặp đã qua; lịch lặp sẽ không còn buổi nào.")
        except ValidationError as exc:
            # The rule's own sentence, without pydantic's type names and documentation link (skills review #25).
            missing.append(f"{label}: " + "; ".join(str(error["msg"]).removeprefix("Value error, ") for error in exc.errors()))
            continue
        except ValueError as exc:
            missing.append(f"{label}: {exc}")
            continue
        event = valid.model_dump(mode="json", exclude={"weekly_until"}, exclude_none=True)
        if defaulted:
            event["end_defaulted"] = True
        event["id"] = str(uuid5(UUID(task_id), str(index)))
        for key in ("course_code", "class_code", "periods", "event_kind", "reminder_methods", "notes"):
            if row.get(key):
                event[key] = row[key].upper() if key.endswith("_code") else row[key]
        if draft.weekdays:
            from app.core.timeutil import weekly_rrule
            event["recurrence"] = [weekly_rrule(draft.weekdays, repeat_until)]
        if series and draft.weekdays:
            # The weeks the class does not meet (midterm week, Tết), public holidays and the meetings QLĐT marks
            # cancelled ("Nghỉ theo QLĐT", only days the class meets) stay off every reminder, Telegram and Google
            # alike (EXDATE); the series says which school year it was read in.
            cancelled = [one for one in school_calendar.cancelled_in_notes(draft.notes) if one in series.dates]
            off = sorted({one for one in (*series.skipped, *(holiday for holiday, _ in series.holidays), *cancelled)
                          if one >= day})
            if off:
                event["excluded_starts"] = sorted(datetime.combine(one, start_time, LOCAL_TZ).isoformat() for one in off)
            event["school_year"] = series.year.name
        events.append(event)
    if not intent.events:
        missing.append("Cần nội dung công việc, ngày hoặc thứ lặp và giờ bắt đầu.")
    return events, missing


def class_weeks(draft, day, now):
    """The school weeks of a weekly class whose notes name them ("Tuần học: 2-9,11-18", written by
    academic_registration), in the school year of its first day or of today; None for any other event, or when the
    year has no plan in config/school_calendar.yaml (the student is then asked for the end date as before)."""
    if not draft.weekdays or draft.event_kind != "class":
        return None
    weeks = school_calendar.weeks_in_notes(draft.notes)
    year = school_calendar.year_of(day or now.date()) if weeks else None
    return school_calendar.class_series(year, weeks, draft.weekdays) if year else None


def now_local():
    # Keep existing chat_tasks.now_local patches effective across extracted mixins.
    from app.core.tasks.task_agent import now_local as task_now_local
    return task_now_local()


# The schedule table every preview shows; used by the calendar and the study profile (skills review #46).
WEEKDAY_LABELS = {"MO": "T2", "TU": "T3", "WE": "T4", "TH": "T5", "FR": "T6", "SA": "T7", "SU": "CN"}
DAY_NAMES = tuple(WEEKDAY_LABELS.values())  # index = date.weekday()


def recurrence_text(rule: str) -> str:
    days = ", ".join(WEEKDAY_LABELS[day] for day in rrule_parts(rule).get("BYDAY", "").split(",") if day in WEEKDAY_LABELS)
    text = "hàng tuần" + (" " + days if days else "")
    try:
        until = rrule_until(rule)
    except ValueError:
        until = None
    if until:
        text += f" đến {until.astimezone(LOCAL_TZ):%d/%m/%Y}"
    return text


def hours_text(event) -> str:
    """HH:MM–HH:MM, flagging an end on the following day."""
    text = event["start"][:5] + "–" + event["end"][:5]
    if event.get("end_day") and event["end_day"] != event["day"]:
        text += " (hôm sau)"
    return text


def schedule_table(events):
    """Every field that leaves the app with a saved event is shown here: the note goes into the Telegram
    reminder and the Google description, and email reminders are sent by Google (skills review #23)."""
    clean = lambda value: str(value).replace("|", "\\|").replace("\n", " ")
    with_notes = any(event.get("notes") for event in events)
    rows = ["| Nội dung | Ngày/Thứ lặp | Giờ | Địa điểm | Nhắc trước |" + (" Ghi chú |" if with_notes else ""),
            "|---|---|---|---|---|" + ("---|" if with_notes else "")]
    for event in events:
        when = event["day"]
        if event.get("preview"):  # a calendar preview names the weekday next to the date (T-CAL-12/13)
            try:
                when += f" ({DAY_NAMES[date.fromisoformat(event['day']).weekday()]})"
            except (TypeError, ValueError):
                pass
        if event.get("recurrence"):
            when += " · " + recurrence_text(event["recurrence"][0])
        hours = event["start"][:5] if event.get("end_defaulted") else hours_text(event)
        minutes = event.get("reminder_minutes")
        reminder = "—" if minutes is None else "Đúng giờ" if minutes == 0 else f"{minutes} phút"
        if minutes is not None and "email" in (event.get("reminder_methods") or ()):
            reminder += " (kèm email)"
        title = event["title"] + (" (đã lưu)" if event.get("saved") else "")
        cells = [title, when, hours, event.get("room") or "—", reminder]
        if with_notes:
            cells.append(event.get("notes") or "—")
        rows.append("| " + " | ".join(clean(value) for value in cells) + " |")
    if any(event.get("end_defaulted") for event in events):
        rows.append("\nLịch chỉ có giờ bắt đầu dùng thời lượng mặc định 30 phút; bạn có thể yêu cầu đổi thời lượng trước khi chốt.")
    return "\n".join(rows)
