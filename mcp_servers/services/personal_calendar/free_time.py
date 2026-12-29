"""Free time in a range of days, from the busy intervals: pure arithmetic, nothing is read here. Moved from
app/skill_runtime/personal_calendar/agent_tools.py on 2026-12-25, so that the app (the student's own calendars) and an
agent outside it (the busy intervals it sends) run the same code.

``args`` has ``from_day``, ``to_day`` (dates), ``window_start``, ``window_end`` (times), ``weekdays`` (0–6, empty: every
day), ``duration_minutes`` and ``max_minutes_per_day`` (or None); ``busy_intervals`` are ``{"start", "end"}`` in ISO 8601 with
their offset.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

from app.core.clock import LOCAL_TZ

MAX_SLOTS = 24
MAX_SPREAD_SLOTS = 62  # strategy=spread: two a day over the longest range, four a day over two weeks


def day_slots(args, busy_intervals, now) -> list[tuple[list[datetime], list[datetime]]]:
    """For each day of the range (of ``weekdays``): its back-to-back free starts, and the other free starts on the
    30-minute grid (those overlap a back-to-back one)."""
    duration = timedelta(minutes=args.duration_minutes)
    intervals = [(datetime.fromisoformat(item['start']), datetime.fromisoformat(item['end'])) for item in busy_intervals]
    days = [args.from_day + timedelta(days=offset) for offset in range((args.to_day - args.from_day).days + 1)]
    per_day = []
    for current in (day for day in days if not args.weekdays or day.weekday() in args.weekdays):
        candidates = []
        candidate = datetime.combine(current, args.window_start, LOCAL_TZ)
        limit = datetime.combine(current, args.window_end, LOCAL_TZ)
        while candidate + duration <= limit:
            if candidate > now and not any(candidate < right and candidate + duration > left for left, right in intervals):
                candidates.append(candidate)
            candidate += timedelta(minutes=30)
        separate, last_end = [], None
        for start in candidates:
            if last_end is None or start >= last_end:
                separate.append(start)
                last_end = start + duration
        per_day.append((separate, [start for start in candidates if start not in separate]))
    return per_day


def evenly(items: list, count: int) -> list:
    """``count`` of the items, evenly spaced, the first and the last among them."""
    if count >= len(items):
        return list(items)
    if count <= 1:
        return items[:count]
    return [items[round(index * (len(items) - 1) / (count - 1))] for index in range(count)]


def spread_slots(args, busy_intervals, now) -> tuple[list[dict], int]:
    """(slots, usable minutes) for a plan over the whole range (strategy=spread). No two slots overlap; a day offers at
    most ``max_minutes_per_day`` of them, spaced over its free time, and every day has the same share of the places.
    The minutes count every session that fits, also those beyond the places shown, so the plan's feasibility check
    does not depend on MAX_SPREAD_SLOTS. A slot's id is its own time: the same search in a later turn gives the same
    ids, which an agreed plan still names."""
    duration = timedelta(minutes=args.duration_minutes)
    per_day = [separate for separate, _ in day_slots(args, busy_intervals, now)]
    share = max(1, MAX_SPREAD_SLOTS // max(1, len(per_day)))
    chosen, sessions = [], 0
    for starts in per_day:
        allowed = len(starts)
        if args.max_minutes_per_day is not None:
            allowed = min(allowed, args.max_minutes_per_day // args.duration_minutes)
        sessions += allowed
        chosen += evenly(starts, min(allowed, share))
    return ([{'slot_id': start.strftime('%Y-%m-%dT%H:%M'), 'day': start.date().isoformat(), 'start': start.strftime('%H:%M'),
              'end': (start + duration).strftime('%H:%M')} for start in chosen], sessions * args.duration_minutes)


def free_slots(args, busy_intervals, now):
    """Free slots spread over every day of the range: back-to-back slots first, then the 30-minute offsets, taken
    in rounds (each day's first, then each day's second…, at most MAX_SLOTS // days rounds, and at least 2). A round
    that does not fit takes evenly spaced days, so a month's search reaches its last week too. Before, the first
    day filled all 12 places (T-WF-08), and later a 31-day range stopped after 12 days (skills review 2026-12-08)."""
    duration = timedelta(minutes=args.duration_minutes)
    per_day = [separate + others for separate, others in day_slots(args, busy_intervals, now)]
    share = max(2, MAX_SLOTS // max(1, len(per_day)))
    chosen = []
    for round_index in range(share):
        offered = [starts[round_index] for starts in per_day if len(starts) > round_index]
        room = MAX_SLOTS - len(chosen)
        if len(offered) > room:
            offered = [offered[int(k * len(offered) / room)] for k in range(room)]
        chosen += offered
        if len(chosen) >= MAX_SLOTS:
            break
    return [{'slot_id': str(uuid4()), 'day': start.date().isoformat(), 'start': start.strftime('%H:%M'),
             'end': (start + duration).strftime('%H:%M')} for start in sorted(chosen)]


def render_slots(result: dict) -> str:
    """Each day with its weekday: a model that had only the date wrote a whole exam plan one weekday off (2026-12-29)."""
    weekday = lambda day: ('T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN')[datetime.fromisoformat(day).weekday()]
    lines = ['| Ngày | Bắt đầu | Kết thúc |', '|---|---|---|']
    lines += [f"| {weekday(slot['day'])} {slot['day']} | {slot['start']} | {slot['end']} |" for slot in result.get('slots', [])]
    return (('Các khoảng trống dự kiến:\n' + '\n'.join(lines) if result.get('slots')
             else 'Không tìm thấy khoảng trống phù hợp.')
            + (f"\nTổng giờ trống dùng được: {result['usable_minutes'] / 60:g} giờ ({result['usable_minutes']} phút)."
               if 'usable_minutes' in result else '') + '\n' + result['coverage'])
