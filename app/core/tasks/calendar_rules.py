"""Calendar requests read in code, without the intent model: a single explicit appointment, a reminder at a clock
time, follow-ups to an open draft, weekday words and whole-series deletes (app/core/tasks/intents.py calls them)."""
from __future__ import annotations

import re
from datetime import date, datetime

from app.core.routing_text import fold
from app.core.tasks.intent_schema import EventDraft


def calendar_command(text: str) -> str | None:
    """Explicit chat commands take priority over words inside an event title."""
    value = fold(text.strip())
    prefix = r'^(?:(?:hay|vui long|giup toi|giup minh|ho toi|cho toi)\s+)*'
    if re.search(prefix + r'(?:tao|them|dat|len)\s+(?:mot\s+)?lich\b', value):
        return 'calendar_add'
    if re.search(prefix + r'(?:doc|xem)\s+lich\b', value):
        return 'calendar_list'
    if re.search(prefix + r'xoa\s+lich\b', value):
        return 'calendar_delete'
    return None


def merge_event_change(previous: EventDraft, change: EventDraft | None) -> EventDraft:
    """Apply the fields a follow-up actually set; moving the start keeps the old duration."""
    if change is None:
        return previous.model_copy(deep=True)
    delta = change.model_dump(exclude_unset=True)
    combined = previous.model_dump()
    for key, value in delta.items():
        if value is not None:
            combined[key] = value
    if delta.get('start') and delta['start'] != previous.start and not delta.get('end'):
        if previous.start and previous.end and not delta.get('duration_minutes'):
            anchor = date(2000, 1, 1)
            combined['duration_minutes'] = int((datetime.combine(anchor, previous.end) - datetime.combine(anchor, previous.start)).total_seconds() // 60)
        combined['end'] = None
    return EventDraft.model_validate(combined)


def stored_event_draft(event: dict) -> EventDraft:
    """Rebuild the draft of a saved personal event so a numbered edit keeps every unchanged field."""
    from app.core.clock import LOCAL_TZ
    from app.core.timeutil import rrule_until, rrule_weekdays
    rule = (event.get('recurrence') or [''])[0]
    data = {key: event[key] for key in ('title', 'day', 'start', 'room', 'reminder_minutes', 'reminder_methods', 'notes', 'category',
                                        'status', 'event_kind', 'course_code', 'class_code', 'periods') if event.get(key) is not None}
    if not event.get('end_defaulted'):
        data['end'] = event.get('end')  # a defaulted end is recomputed (30 minutes) instead of frozen
    data['weekdays'] = rrule_weekdays(rule)
    until = rrule_until(rule)
    if until:
        data['repeat_until'] = until.astimezone(LOCAL_TZ).date()
    return EventDraft.model_validate(data)
