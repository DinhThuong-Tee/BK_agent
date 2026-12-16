"""When a saved event takes place: its occurrences in a window, read safely, and the note naming broken events.

Pure functions of the event; nothing here reads the graph.
"""
from datetime import datetime, timedelta

from app.core.clock import LOCAL_TZ

class ScheduleDataMissing(ValueError):
    """A schedule cannot be safely compared without valid local times."""


def occurrences(event, begin, finish):
    try:
        start = datetime.fromisoformat(event["day"] + "T" + event["start"]).replace(tzinfo=LOCAL_TZ)
        end = datetime.fromisoformat(event.get("end_day", event["day"]) + "T" + event["end"]).replace(tzinfo=LOCAL_TZ)
    except (KeyError, TypeError, ValueError) as exc:
        raise ScheduleDataMissing('Lịch thiếu ngày hoặc giờ bắt đầu/kết thúc hợp lệ.') from exc
    if end <= start:
        raise ScheduleDataMissing('Giờ kết thúc lịch phải sau giờ bắt đầu.')
    rule = (event.get("recurrence") or [""])[0]
    week_start = datetime.fromisoformat(event['week_start']).date() if event.get('week_start') else None
    week_end = datetime.fromisoformat(event['week_end']).date() if event.get('week_end') else None
    if not rule:
        in_weeks = (week_start is None or start.date() >= week_start) and (week_end is None or start.date() <= week_end)
        return [(start, end)] if in_weeks and start < finish and end > begin and start.isoformat() not in event.get('excluded_starts', []) else []
    from app.core.timeutil import rrule_until, rrule_weekdays
    weekdays = set(rrule_weekdays(rule))
    until = rrule_until(rule) or finish
    duration = end - start
    current = max(start.date(), (begin - duration).date())
    result = []
    while current <= finish.date():
        candidate = datetime.combine(current, start.time(), LOCAL_TZ)
        in_weeks = (week_start is None or current >= week_start) and (week_end is None or current <= week_end)
        if in_weeks and current.weekday() in weekdays and start <= candidate <= until and candidate < finish and candidate + duration > begin and candidate.isoformat() not in event.get('excluded_starts', []):
            result.append((candidate, candidate + duration))
        current += timedelta(days=1)
    return result


def readable_occurrences(event, begin, finish, unreadable=None):
    """``occurrences`` of a saved event, or none when its stored day/time is broken; the event's title is added to
    ``unreadable`` so the caller can name it. One broken event no longer blocks every list, check and agent read
    (skills review #26)."""
    try:
        return occurrences(event, begin, finish)
    except ScheduleDataMissing:
        if unreadable is not None:
            unreadable.append(str(event.get("title") or event.get("id") or "một lịch"))
        return []


def takes_no_time(item):
    """A Google entry that does not occupy the student's time: all-day markers, "free", birthdays, working location.
    Shared by the conflict check and the agent's free-time search (review F017, skills review #70)."""
    start = item.get("start", {})
    return (item.get("transparency") == "transparent" or item.get("eventType") in {"workingLocation", "birthday"}
            or bool(start.get("date") and not start.get("dateTime")))


def unreadable_note(check):
    """The sentence naming saved events the conflict check had to skip."""
    names = check.get('unreadable') or []
    return ("\nLưu ý: chưa đọc được ngày/giờ của lịch đã lưu " + ", ".join(f"“{name}”" for name in names)
            + " nên chưa kiểm tra trùng với lịch đó; hãy xóa rồi tạo lại lịch ấy.") if names else ""
