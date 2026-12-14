"""Calendar requests read in code, without the intent model: a single explicit appointment, a reminder at a clock
time, follow-ups to an open draft, weekday words and whole-series deletes (app/core/tasks/intents.py calls them)."""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, time, timedelta
from uuid import UUID

from app.core.routing_text import fold
from app.core.tasks.intent_schema import EventDraft, Intent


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


# "Nhắc tôi 2h đi ngủ", "báo mình 14h30 mai nộp bài": a reminder at a clock time. The local parser (used when the
# intent model is off or failing) reads it as "tạo lịch … nhắc đúng giờ": the student asked to be told at that
# time, not 15 minutes before. Matched with diacritics; folded only for a message typed without them.
_REMINDER = r'^(?:(?:hãy|vui lòng|giúp tôi|giúp mình)\s+)*(?:nhắc|báo|thông báo)\s+(?:giúp\s+|cho\s+)?(?:tôi|mình|em|tớ)\s+(?:là\s+)?'
_CLOCK = r'(?<![\d\w])(?:[01]?\d|2[0-3])(?:h|:)'


def next_occurrence(intent: 'Intent', now: datetime) -> None:
    """"Nhắc tôi 2h" with no day: the next 2h to come, today or tomorrow. Weekly events keep their weekdays."""
    for event in intent.events:
        if event.day is None and event.start is not None and not event.weekdays:
            today = now.date()
            event.day = today if datetime.combine(today, event.start, now.tzinfo) > now else today + timedelta(days=1)


def reminder_as_command(text: str) -> str | None:
    text = unicodedata.normalize('NFC', text.strip())
    unaccented = fold(text) == text.lower()
    match = re.match(fold(_REMINDER) if unaccented else _REMINDER, fold(text) if unaccented else text.lower())
    rest = text[match.end():] if match else ''
    if not rest or not re.search(_CLOCK, fold(rest)):
        return None
    exact = '' if re.search(r'\b(?:truoc|dung gio)\b', fold(rest)) else (' nhac dung gio' if unaccented else ' nhắc đúng giờ')
    return ('tao lich ' if unaccented else 'tạo lịch ') + rest.rstrip(' .!') + exact


def simple_calendar(text: str, now: datetime) -> Intent | None:
    """Parse a complete, single, explicit appointment locally; defer complex input."""
    if calendar_command(text) != 'calendar_add':
        return None
    text = unicodedata.normalize('NFC', text.strip())
    value = fold(text)
    # Only normalize "hour minus minutes" when the requested part of day is explicit.
    less = re.search(r'(?<![\d\w])([1-9]|1[0-2])h\s+kem\s+(\d{1,2})\s+(sang|chieu|toi)\b', value)
    if less and len(value) == len(text):
        hour, minutes, period = int(less[1]), int(less[2]), less[3]
        original_period = text[less.end() - len(period):less.end()].casefold()
        if period == 'toi' and original_period != 'tối':
            return None
        if not 1 <= minutes <= 59 or hour == 12:
            return None
        if period == 'sang':
            pass
        elif period == 'chieu' and 1 <= hour <= 6:
            hour += 12
        elif period == 'toi' and 6 <= hour <= 11:
            hour += 12
        else:
            return None
        resolved = datetime(2000, 1, 1, hour) - timedelta(minutes=minutes)
        # Keep the period when it also forms a relative date such as "sáng mai".
        relative_day = re.match(r'\s+mai\b', value[less.end():])
        period_text = ' ' + text[less.end() - len(period):less.end()] if relative_day else ''
        normalized = text[:less.start()] + resolved.strftime('%Hh%M') + period_text + text[less.end():]
        return simple_calendar(normalized, now)
    if len(value) != len(text) or re.search(
        r'[;\n]|\b(hang|lap|tuan|thu hai|thu ba|thu tu|thu nam|thu sau|thu bay|chu nhat|google|outlook)\b'
        r'|\bkem\s+\d+\b|\bthu\s*[2-7]\b|\bngay\s+nao\s+cung\b'
        r'|\bmoi\s+(?:ngay|sang|chieu|toi|buoi)\b',
        value,
    ):
        return None
    consumed = []
    header = re.match(r'^(?:(?:hay|vui long|giup toi|giup minh|ho toi|cho toi)\s+)*(?:tao|them|dat|len)\s+(?:mot\s+)?lich(?:\s+ca nhan)?\s*:?\s*', value)
    consumed.append(header.span())
    reminder = re.search(r'(?:,?\s*)(?:va\s+)?(?:nhac|bao|thong bao)\s+truoc\s*(\d{1,4})\s*(?:phut|p)\s*[.!]?$', value)
    exact = re.search(r'(?:,?\s*)(?:va\s+)?(?:khong nhac truoc|nhac dung gio|thong bao dung gio)\s*[.!]?$', value)
    if reminder and exact: return None
    minutes = int(reminder[1]) if reminder else (0 if exact else 15)
    if minutes > 1440:
        return None
    if reminder: consumed.append(reminder.span())
    if exact: consumed.append(exact.span())
    dates = list(re.finditer(r'\b(?:ngay mai|ngay kia|hom nay|sang mai|chieu mai|toi mai|sang nay|chieu nay|toi nay|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})\b', value))
    if len(dates) > 1:
        return None
    raw_day = dates[0][0] if dates else None
    try:
        if raw_day is None: day = None
        elif raw_day in {'ngay mai', 'sang mai', 'chieu mai', 'toi mai'}: day = now.date() + timedelta(days=1)
        elif raw_day == 'ngay kia': day = now.date() + timedelta(days=2)
        elif raw_day in {'hom nay', 'sang nay', 'chieu nay', 'toi nay'}: day = now.date()
        elif '/' in raw_day: day = datetime.strptime(raw_day, '%d/%m/%Y').date()
        else: day = date.fromisoformat(raw_day)
    except ValueError:
        return None
    if dates: consumed.append(dates[0].span())
    clocks = list(re.finditer(r'(?<![\d\w])([01]?\d|2[0-3])(?:h|:)([0-5]?\d)?(?:p)?(?![\d\w])', value))
    if len(clocks) not in (1, 2) or any(match[0].rstrip('p').endswith(':') for match in clocks):
        return None
    if len(clocks) == 2 and not re.fullmatch(r'\s*(?:den|toi|[-–])\s*', value[clocks[0].end():clocks[1].start()]):
        return None
    consumed.extend(match.span() for match in clocks)
    if len(clocks) == 2:
        consumed.append((clocks[0].start(), clocks[1].end()))
    period = raw_day.split()[0] if raw_day in {'sang mai', 'chieu mai', 'toi mai', 'sang nay', 'chieu nay', 'toi nay'} else None
    suffix = re.match(r'\s+(sang|chieu|toi)\b', value[clocks[-1].end():])
    if suffix:
        suffix_span = (clocks[-1].end(), clocks[-1].end() + suffix.end())
        if not dates or suffix_span[1] <= dates[0].start() or suffix_span[0] >= dates[0].end():
            original_suffix = text[suffix_span[0]:suffix_span[1]].strip().casefold()
            if suffix[1] == 'toi' and original_suffix == 'tôi':
                suffix = None  # The pronoun is part of the event, not "tối".
            elif suffix[1] == 'toi' and original_suffix != 'tối':
                return None  # Without accents, "toi" can mean either word.
        if suffix and (not dates or suffix_span[1] <= dates[0].start() or suffix_span[0] >= dates[0].end()):
            if period and period != suffix[1]:
                return None
            period = suffix[1]
            consumed.append(suffix_span)
    remainder = list(text)
    for left, right in consumed:
        remainder[left:right] = ' ' * (right - left)
    title = ' '.join(''.join(remainder).split()).strip(' ,:.-–')
    if re.search(r'\b\d{1,2}\s*[/.-]\s*\d{1,2}\b|\bmai\b|\b(?:ngay|mung|thang)\s+\d{1,2}\b', fold(title)):
        return None  # a date form this parser does not read ("24/12", "mai"); leave it to the model, not the title
    title = re.sub(r'^(?:(?:từ|tu|lúc|luc|vào|vao|ngày|ngay|đúng|dung)\s+)+', '', title, flags=re.I)
    title = re.sub(r'(?:\s+(?:từ|tu|lúc|luc|vào|vao|ngày|ngay))+$', '', title, flags=re.I).strip(' ,:.-–')
    title = re.sub(r'^(?:thông báo|thong bao|nhắc|nhac)\s+(?:cho\s+)?(?:tôi|toi|mình|minh)\s+', '', title, flags=re.I)
    if not title or fold(title) in {'tu', 'luc', 'vao', 'ngay', 'dung'} or len(title) > 200 or re.search(r'\b(?:\d+\s*(?:phut|gio|tieng)|keo dai|thoi luong|ket thuc|nhac truoc)\b', fold(title)):
        return None
    hours = [int(clock[1]) for clock in clocks]
    if period:
        converted = []
        for hour in hours:
            if period == 'sang' and 0 <= hour <= 11:
                converted.append(hour)
            elif period == 'chieu' and 1 <= hour <= 6:
                converted.append(hour + 12)
            elif period == 'chieu' and 12 <= hour <= 18:
                converted.append(hour)
            elif period == 'toi' and 6 <= hour <= 11:
                converted.append(hour + 12)
            elif period == 'toi' and 18 <= hour <= 23:
                converted.append(hour)
            else:
                return None
        hours = converted
    elif any(1 <= hour <= 9 and len(clock[1]) == 1 for hour, clock in zip(hours, clocks)):
        clarification = Intent(action='clarify', calendar_provider='telegram',
            clarification='Bạn muốn giờ đó vào buổi sáng hay buổi chiều hoặc tối?',
            events=[EventDraft(title=title, day=day, reminder_minutes=minutes)])
        if len(clocks) == 1:
            clarification._ambiguous_time = (hours[0], int(clocks[0][2] or 0))
        elif all(1 <= hour <= 9 and len(clock[1]) == 1 for hour, clock in zip(hours, clocks)):
            first = (hours[0], int(clocks[0][2] or 0))
            last = (hours[1], int(clocks[1][2] or 0))
            if last > first:
                clarification._ambiguous_time = (*first, *last)
            else:
                clarification.clarification = 'Khoảng giờ chưa rõ; bạn muốn bắt đầu và kết thúc lúc mấy giờ?'
        else:
            clarification.clarification = 'Khoảng giờ chưa rõ; bạn muốn bắt đầu và kết thúc lúc mấy giờ?'
        return clarification
    start = time(hours[0], int(clocks[0][2] or 0))
    end = time(hours[1], int(clocks[1][2] or 0)) if len(clocks) == 2 else None
    if end is not None and end <= start:
        return None
    return Intent(action='calendar_add', calendar_provider='telegram', events=[EventDraft(title=title, day=day, start=start, end=end, reminder_minutes=minutes)])


def explicit_calendar_dates(text: str, now: datetime) -> Intent | None:
    """Resolve a small set of explicit Vietnamese weekday and recurrence phrases."""
    if calendar_command(text) != 'calendar_add':
        return None
    text = unicodedata.normalize('NFC', text.strip())
    value = fold(text)
    if len(value) != len(text):
        return None
    if re.search(r'\b(?:khong|chua|dung)\s+(?:phai\s+)?(?:moi|hang|thu)\b', value):
        return None
    next_week = re.search(r'\bthu\s*([2-7])\s+tuan\s+sau\b', value)
    if next_week:
        monday = now.date() - timedelta(days=now.weekday()) + timedelta(days=7)
        target = monday + timedelta(days=int(next_week[1]) - 2)
        rewritten = text[:next_week.start()] + target.isoformat() + text[next_week.end():]
        return simple_calendar(rewritten, now)
    weekdays = None
    recurring = re.search(r'\bmoi\s+thu\s*([2-7])(?:\s+va\s+thu\s*([2-7]))?\b', value)
    if recurring:
        weekdays = sorted({int(number) - 2 for number in recurring.groups() if number})
    else:
        recurring = re.search(r'\bthu\s*([2-7])\s+hang\s+tuan\b', value)
        if recurring:
            weekdays = [int(recurring[1]) - 2]
        else:
            recurring = re.search(r'\bmoi\s+ngay\s+trong\s+tuan\b', value)
            if recurring:
                weekdays = list(range(5))
            else:
                recurring = re.search(r'\b(?:ngay\s+nao\s+cung\s+nhac|hang\s+ngay)\b', value)
                if recurring:
                    weekdays = list(range(7))
    if recurring is None:
        return None
    rewritten = text[:recurring.start()] + 'hôm nay' + text[recurring.end():]
    parsed = simple_calendar(rewritten, now)
    if parsed is None or parsed.action != 'calendar_add' or len(parsed.events) != 1:
        return parsed
    draft = parsed.events[0]
    if draft.start is None:
        return parsed
    for offset in range(8):
        candidate = now.date() + timedelta(days=offset)
        if candidate.weekday() in weekdays and datetime.combine(candidate, draft.start, now.tzinfo) > now:
            draft.day = candidate
            draft.weekdays = weekdays
            return parsed
    return None


def calendar_followup(text, state, now):
    value = fold(text.strip()).rstrip('.!')
    pending = state.get('pending') or {}
    ambiguous = pending.get('ambiguous_time')
    period = {'sang': 'sang', 'buoi sang': 'sang', 'chieu': 'chieu', 'buoi chieu': 'chieu',
              'buoi toi': 'toi'}.get(value)
    if value == 'toi' and text.strip().rstrip('.!').casefold() == 'tối':
        period = 'toi'
    if period and ambiguous and pending.get('intent', {}).get('action') == 'calendar_add':
        if len(ambiguous) not in (2, 4):
            return Intent(action='clarify', clarification='Khoảng giờ chưa rõ; bạn muốn bắt đầu và kết thúc lúc mấy giờ?')
        hours = ambiguous[::2]
        if ((period == 'chieu' and any(hour > 6 for hour in hours)) or
                (period == 'toi' and any(hour < 6 for hour in hours))):
            return Intent(action='clarify', clarification='Giờ và buổi chưa khớp; bạn muốn hẹn chính xác lúc mấy giờ?')
        intent = Intent.model_validate(pending['intent'])
        offset = 12 if period in {'chieu', 'toi'} else 0
        intent.events[0].start = time(ambiguous[0] + offset, ambiguous[1])
        if len(ambiguous) == 4:
            intent.events[0].end = time(ambiguous[2] + offset, ambiguous[3])
        if pending.get('next_occurrence'):
            next_occurrence(intent, now)
        intent.continuation = True
        return intent
    exact = value in {'nhac dung gio', 'khong nhac truoc', 'thong bao dung gio'}
    reminder = re.fullmatch(r'nhac truoc\s*(\d{1,4})\s*(?:phut|p)', value)
    move = re.fullmatch(r'(?:doi|doi gio|chuyen)(?:\s+(?:den|sang|luc))?\s+([01]?\d|2[0-3])(?:h|:)([0-5]?\d)?p?', value)
    day_reply = value in {'hom nay', 'ngay mai'}
    if ambiguous and (exact or reminder or move or day_reply):
        return Intent(action='clarify', clarification='Trước tiên, bạn muốn giờ đó vào buổi sáng hay buổi chiều hoặc tối?')
    if not (exact or reminder or move or day_reply): return None
    if pending.get('intent') and pending['intent']['action'] not in {'calendar_add', 'calendar_update'}:
        return Intent(action='clarify', clarification='Hiện có tác vụ khác đang chờ. Hãy nêu rõ lịch muốn sửa hoặc hoàn tất tác vụ đang chờ trước.')
    base = pending.get('intent') if pending.get('intent', {}).get('action') in {'calendar_add', 'calendar_update'} else state.get('last_calendar_intent')
    if not base or len(base.get('events', [])) != 1 or base.get('calendar_provider') == 'google' or any(event.get('event_kind') == 'class' for event in base.get('events', [])):
        return Intent(action='clarify', clarification='Bạn muốn sửa lịch nào? Hãy gửi tên lịch kèm ngày và giờ; mình chưa có một lịch cụ thể để áp dụng thay đổi này.')
    intent = Intent.model_validate(base)
    if not pending.get('intent') or pending.get('saved'):
        if not state.get('last_calendar_event_id'):
            return Intent(action='clarify', clarification='Chưa xác định được lịch đã lưu để sửa. Hãy đọc lại lịch và nêu rõ lịch cần thay đổi.')
        intent.action = 'calendar_update'
        intent.target_event_id = UUID(state['last_calendar_event_id'])
    event = intent.events[0]
    if exact: event.reminder_minutes = 0
    if reminder:
        if int(reminder[1]) > 1440: return Intent(action='clarify', clarification='Thời gian nhắc trước phải từ 0 đến 1440 phút.')
        event.reminder_minutes = int(reminder[1])
    if move:
        if event.end and event.start:
            duration = datetime.combine(now.date(), event.end) - datetime.combine(now.date(), event.start)
            event.duration_minutes = int(duration.total_seconds() // 60)
        event.start = time(int(move[1]), int(move[2] or 0))
        event.end = None
    if day_reply: event.day = now.date() + timedelta(days=value == 'ngay mai')
    intent.continuation = True
    return intent


def partial_calendar(text, now):
    """Keep known fields for simple requests that omit one required detail."""
    value = fold(unicodedata.normalize('NFC', text.strip()))
    if calendar_command(text) != 'calendar_add':
        return None
    if not re.search(r'(?<!\w)\d+\s*(?:h|:)\s*\d*', value):
        candidate = simple_calendar(text + ' 14h', now)
        if candidate and candidate.action == 'calendar_add' and candidate.events[0].day:
            candidate.events[0].start = None
            return candidate
    missing_title = re.fullmatch(
        r'(?:tao|them|dat|len)\s+(?:mot\s+)?lich(?:\s+ca nhan)?\s*:?\s*'
        r'(ngay mai|hom nay)\s+(?:luc\s+|vao\s+)?([01]?\d|2[0-3])(?:h|:)([0-5]?\d)?p?[.!]?',
        value,
    )
    if missing_title:
        hour = int(missing_title[2])
        day = now.date() + timedelta(days=missing_title[1] == 'ngay mai')
        if 1 <= hour <= 9 and len(missing_title[2]) == 1:
            clarification = Intent(action='clarify', calendar_provider='telegram',
                clarification='Bạn muốn giờ đó vào buổi sáng hay buổi chiều hoặc tối?',
                events=[EventDraft(day=day)])
            clarification._ambiguous_time = (hour, int(missing_title[3] or 0))
            return clarification
        return Intent(action='calendar_add', calendar_provider='telegram', events=[
            EventDraft(day=day, start=time(hour, int(missing_title[3] or 0)))
        ])
    return None


# "10r", "7hr": the texting shorthand for "rưỡi" (half past). Unexpanded, the model read "nhắc tôi 10r nghe nhạc" as
# 10:00 and refused it as already past at 10:16. Only a clock hour written right before the "r" counts.
HALF_HOUR_SHORTHAND = re.compile(r'(?<![\w:.,/])([01]?\d|2[0-3])h?r(?!\w)', re.IGNORECASE)


def expand_half_hours(text: str) -> str:
    return HALF_HOUR_SHORTHAND.sub(r'\1 rưỡi', text)


# Whole-series wording on folded text. "Tất cả các buổi" stays a range request (all_matches).
SERIES_WORDS = re.compile(r'\b(?:ca|toan bo|het|nguyen|luon ca) chuoi\b|\b(?:ca|toan bo|het) lich lap\b')
SERIES_REPLY = re.compile(r'(?:xoa\s+)?(?:ca|toan bo|het|nguyen)\s+chuoi(?:\s+lich)?(?:\s+lap)?(?:\s+(?:nay|do|luon))?[.!]*')


def mark_series(intent, value):
    if intent.action == 'calendar_delete' and SERIES_WORDS.search(value):
        intent.delete_series = True
    return intent


# Vietnamese weekday names on folded text: "thứ 3" is Tuesday, which is 1 here (0 = Monday). The intent model
# turned "Thứ 3 hằng tuần" into weekdays=[2] (Wednesday). "theo thứ tự" (in order) folds to "thu tu" too.
_WEEKDAY_NAMES = {'2': 0, 'hai': 0, '3': 1, 'ba': 1, '4': 2, 'tu': 2, '5': 3, 'nam': 3, '6': 4, 'sau': 4, '7': 5, 'bay': 5}
_WEEKDAY = re.compile(r'(?<!theo )\b(?:thu\s*(2|3|4|5|6|7|hai|ba|tu|nam|sau|bay)(?!\s+uu tien)|t([2-7])|(chu nhat|cn))\b')
_WEEKLY = re.compile(r'\b(?:hang|moi)\s+tuan\b|\bmoi\s+(?:thu|t[2-7]|chu nhat)\b|\blap\s+lai\b')


def explicit_weekdays(value: str) -> list[int] | None:
    """Weekdays a weekly request names ("thứ 3 hằng tuần", "mỗi thứ 2 và thứ 6", "T3, T5 hàng tuần"), or None."""
    if not _WEEKLY.search(value):
        return None
    days = set()
    for number, short, sunday in _WEEKDAY.findall(value):
        days.add(6 if sunday else _WEEKDAY_NAMES[number or short])
    return sorted(days) or None


def fix_weekdays(intent, value, state):
    """The weekdays of a single weekly event follow the student's words, not the model's count.

    A message that names weekdays sets them; a follow-up that names none ("đến hết 31/12") keeps the weekdays of
    the draft it continues, so the model cannot shift them on the second turn. A first day that no longer falls
    on those weekdays is dropped and recomputed from them (prepare_events)."""
    if intent.action not in {'calendar_add', 'calendar_update'} or len(intent.events) != 1:
        return intent
    event = intent.events[0]
    days = explicit_weekdays(value)
    if days is None and intent.continuation and event.weekdays and not _WEEKDAY.search(value):
        previous = ((state.get('pending') or {}).get('intent') or {}).get('events') or []
        if len(previous) == 1 and previous[0].get('weekdays'):
            days = sorted(previous[0]['weekdays'])
    if days is None or not event.weekdays or sorted(event.weekdays) == days:
        return intent
    event.weekdays = days
    if event.day is not None and event.day.weekday() not in days:
        event.day = None
    return intent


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
