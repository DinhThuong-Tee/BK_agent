"""What a calendar draft shows besides its table: saved events on the same days, each weekly series' meetings, and
the changes of an edit. Pure functions of the events; nothing here saves anything."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from app.core import school_calendar
from app.core.clock import LOCAL_TZ
from app.core.tasks.helpers import hours_text, recurrence_text
from app.core.timeutil import rrule_until
from mcp_servers.services.study_profile import schedule_times

PREVIEW_DAYS = 14
UNREADABLE = (schedule_times.ScheduleDataMissing, KeyError, TypeError, ValueError, OverflowError)


def preview_rows(existing, events):
    """New events plus saved events on the same days (first two weeks of a recurring draft), by day and time.

    Rows carry ``preview`` (the table names the weekday) and saved ones ``saved`` (marked "(đã lưu)"), so the
    student tells the new rows from the ones already there (T-CAL-12/13); the stored events are not changed."""
    new_ids = {event["id"] for event in events}
    others = [event for event in existing if event.get("id") not in new_ids]

    def ordered(saved, new):
        rows = [{**event, "preview": True, "saved": True} for event in saved] + [{**event, "preview": True} for event in new]
        return sorted(rows, key=lambda event: (str(event.get("day") or ""), str(event.get("start") or "")))
    try:
        first = min(date.fromisoformat(event["day"]) for event in events)
    except UNREADABLE:
        return ordered(others, events), 0
    begin = datetime.combine(first, time.min, LOCAL_TZ)
    finish = begin + timedelta(days=PREVIEW_DAYS)

    def days(event):
        try:
            return {start.date() for start, _ in schedule_times.occurrences(event, begin, finish)}
        except UNREADABLE:
            return set()

    wanted = set().union(*(days(event) for event in events))
    shown = [event for event in others if days(event) & wanted]
    return ordered(shown, events), len(others) - len(shown)


def series_counts(events):
    """'Chuỗi “X”: N buổi, đến DD/MM/YYYY' for each weekly series (skill_specs 7.3 step 8); '' when none repeats."""
    lines = []
    for event in events:
        if not event.get('recurrence'):
            continue
        try:
            until = rrule_until(event['recurrence'][0])
            first = datetime.fromisoformat(event['day'] + 'T00:00:00').replace(tzinfo=LOCAL_TZ)
        except (KeyError, TypeError, ValueError):
            continue
        if until is None:
            continue
        count = len(schedule_times.readable_occurrences(event, first, until + timedelta(seconds=1)))
        if event.get('school_year'):
            lines.append(school_series_line(event, count, until.astimezone(LOCAL_TZ).date()))
        else:
            lines.append(f"Chuỗi “{event['title']}”: {count} buổi, đến {until.astimezone(LOCAL_TZ):%d/%m/%Y}.")
    return ('\n' + '\n'.join(lines)) if lines else ''


def school_series_line(event, count, last):
    """A class read in its school weeks (``helpers.class_weeks``): the weeks, the first and last meeting with their
    week numbers, and the days left out, so the student checks them against the timetable before allowing it."""
    first = date.fromisoformat(event['day'])
    weeks = school_calendar.weeks_in_notes(event.get('notes', ''))
    shown = ", ".join(f"{low}–{high}" if low != high else str(low) for low, high in _runs(weeks))
    text = (f"Chuỗi “{event['title']}”: {count} buổi, tuần học {shown} (năm học {event['school_year']}), "
            f"từ {first:%d/%m/%Y} ({school_calendar.week_label(first)}) đến {last:%d/%m/%Y} "
            f"({school_calendar.week_label(last)}).")
    year = school_calendar.year_of(first)
    cancelled = set(school_calendar.cancelled_in_notes(event.get('notes', '')))
    off = []
    for value in event.get('excluded_starts', []):
        day = datetime.fromisoformat(value).date()
        reason = "nghỉ theo QLĐT" if day in cancelled else year.holidays.get(day) if year else None
        off.append(f"{day:%d/%m} ({reason or school_calendar.week_label(day) + ' không học'})")
    if off:
        text += " Không nhắc: " + "; ".join(off) + "."
    return text


def _runs(weeks):
    runs = []
    for week in weeks:
        if runs and week == runs[-1][1] + 1:
            runs[-1][1] = week
        else:
            runs.append([week, week])
    return runs


def change_lines(old, new, one_occurrence=None, listed=False):
    """'Giá trị cũ → mới' for an edit preview, plus its scope (skill_specs 7.3: sửa)."""
    def facts(event, day=None):
        minutes = event.get('reminder_minutes')
        return {'Tên': event.get('title') or '—', 'Ngày': day or event.get('day') or '—',
                'Giờ': event['start'][:5] if event.get('end_defaulted') else hours_text(event),
                'Địa điểm': event.get('room') or '—',
                'Nhắc trước': '—' if minutes is None else 'đúng giờ' if minutes == 0 else f'{minutes} phút',
                'Lặp': recurrence_text(event['recurrence'][0]) if event.get('recurrence') else 'không lặp',
                'Ghi chú': event.get('notes') or '—'}
    before = facts(old, one_occurrence[:10] if one_occurrence else None)
    after = facts(new)
    if one_occurrence:
        before.pop('Lặp'), after.pop('Lặp')
    lines = [f'• {key}: {before[key]} → {after[key]}' for key in before if before[key] != after[key]]
    text = 'Thay đổi:\n' + '\n'.join(lines) if lines else 'Không có thay đổi nào so với lịch đã lưu.'
    if one_occurrence:
        day = datetime.fromisoformat(one_occurrence)
        text += f'\nPhạm vi: chỉ buổi {day:%d/%m/%Y}; các buổi khác của chuỗi giữ nguyên.'
    elif old.get('recurrence') and listed:
        text += '\nPhạm vi: cả chuỗi lặp (mọi buổi). Muốn chỉ sửa buổi đã chọn trong danh sách, nhắn “chỉ buổi này”.'
    elif old.get('recurrence'):
        text += ('\nPhạm vi: cả chuỗi lặp (mọi buổi). Muốn sửa riêng một buổi: đọc lịch rồi gửi '
                 '“sửa lịch số N …, chỉ buổi này”.')
    return text
