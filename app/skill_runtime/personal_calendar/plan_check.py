"""What is wrong with the table of an exam or study plan before the student agrees to it (``Skill.answer_check`` of
exam-planning and study-plan). The steps say all of this (SKILL.md), but on 2026-12-28 a real model still put two
sessions at one time, a session outside the free slots, or the week's spare session before its study sessions in about
half of the runs; a table is easy to check, so the app does it and the answer model rewrites it once
(app/core/agent/answer.py).

Every sentence returned is read by the model that rewrites the plan and, when the rewrite is still wrong, by the student.
What the student asked for is never a mistake: an hour they named, a plan without a spare session they agreed to before.
"""
from __future__ import annotations

import re
from datetime import date, datetime

from app.core.memory import context as memory_context
from app.skill_runtime.personal_calendar import plan_rows
from app.skill_runtime.personal_calendar.plan_rows import PlanRow

WEEKDAYS = ('T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN')
MAX_PROBLEMS = 10
NAMED_HOUR = re.compile(r'\b(\d{1,2})\s*(?:h|:|giờ)', re.IGNORECASE)
NAMED_LENGTH = re.compile(r'(?:\d|\b(?:một|hai|ba|bốn))\s*(?:h\b|tiếng|giờ|phút|buổi)', re.IGNORECASE)
NAMED_SPARE = re.compile(r'dự phòng|buổi bù', re.IGNORECASE)
# A line that gives the plan's whole hours: only words of the total itself before the number, so «Tổng mỗi tuần 5 giờ»,
# «Tổng giờ trống 28 giờ» and «Tổng ôn: 1 giờ» are not it.
TOTAL = re.compile(r'^[ \t*_-]*tổng(?:[ \t:*_=×x,()\d–-]|giờ|học|số|cộng|buổi|thời|gian|lượng|chính|là|cả|có){0,40}?(?<!\d)'
                   r'\d+(?:[.,]\d+)?[ *_]{0,4}(?:giờ|tiếng)[^\n]*', re.IGNORECASE | re.MULTILINE)
HOURS = re.compile(r'(\d+(?:[.,]\d+)?)[ *_]{0,4}(?:giờ|tiếng)', re.IGNORECASE)
NO_SPARE = 'không còn buổi dự phòng'
NO_SPARE_SAID = re.compile(r'(?:không còn|không có|mất|hết)\s+(?:\w+\s+){0,2}dự phòng', re.IGNORECASE)


def exam_plan(text: str, goal: str, trace: list[dict], earlier: list[dict], now: datetime) -> list[str]:
    return _problems(text, goal, trace, earlier, now, spare_sessions=False)


def study_plan(text: str, goal: str, trace: list[dict], earlier: list[dict], now: datetime) -> list[str]:
    return _problems(text, goal, trace, earlier, now, spare_sessions=True)


def _problems(text, goal, trace, earlier, now, spare_sessions) -> list[str]:
    if not any(heading in text for heading in memory_context.PLAN_HEADINGS):
        return []
    rows, replaced = plan_rows.table(text, now)
    if not rows:
        return []  # a plan by weeks, or a question instead of a plan
    before = plan_rows.read(memory_context.latest_plan(), now)
    here, kept = _searches(trace), _searches(earlier)
    slots = [slot for search in kept + here for slot in (search.get('result') or {}).get('slots') or []]
    found = ['Câu trả lời có hai bảng cho cùng những ngày: chỉ giữ một bảng, bảng đúng.'] if replaced else []
    found += _wrong_dates(rows) + _wrong_order(rows)
    sessions = sorted((row for row in rows if not row.rest and not row.exam), key=lambda row: row.key)
    clashes = _overlaps(sessions)
    found += clashes.values()
    # The last search says how much a day holds, until the student names another length for a plan they were shown.
    named = NAMED_LENGTH.search(goal)
    limits = [] if named and before else here or ([] if named else kept)
    limit = (limits[-1].get('arguments') or {}).get('max_minutes_per_day') if limits else None
    if limit:
        found += _too_long_days(sessions, int(limit), skip=set(clashes))
    if slots:
        found += _outside(sessions, slots, {row.key for row in before}, _hours(goal))
    if spare_sessions:  # an exam plan gives its hours for each subject
        found += _wrong_total(text, sessions)
    if spare_sessions and not NAMED_SPARE.search(goal):
        found += _spare_sessions(sessions, before, slots, text)
    return found[:MAX_PROBLEMS]


def _searches(reads: list[dict]) -> list[dict]:
    """The plan searches (strategy spread) among a run's reads."""
    return [item for item in reads if str(item.get('tool') or '').endswith('find_free_slots') and item.get('result')
            and (item.get('arguments') or {}).get('strategy') == 'spread']


def _hours(goal: str) -> set[int]:
    named = {int(hour) for hour in NAMED_HOUR.findall(goal)}
    return named | {hour + 12 for hour in named if hour < 12}  # "7 giờ tối"


def _day(day: str) -> str:
    value = date.fromisoformat(day)
    return f'{WEEKDAYS[value.weekday()]} {value:%d/%m}'


def _minutes(clock: str) -> int:
    return int(clock[:2]) * 60 + int(clock[3:])


def _end(row: PlanRow) -> int:
    """Minutes of the day; a row without an end only holds its start."""
    end = _minutes(row.end) if row.end else 0
    return end if end > _minutes(row.start) else _minutes(row.start) + 1


def _wrong_dates(rows: list[PlanRow]) -> list[str]:
    wrong = [f'«{row.label} {date.fromisoformat(row.day):%d/%m}» phải là {_day(row.day)}'
             for row in rows if row.label and row.label != WEEKDAYS[date.fromisoformat(row.day).weekday()]]
    return [f"Cột Ngày sai thứ: {'; '.join(wrong)}."] if wrong else []  # often every row: one sentence


def _wrong_order(rows: list[PlanRow]) -> list[str]:
    for left, right in zip(rows, rows[1:]):
        if right.key < left.key:
            return [f'Dòng {_day(right.day)} {right.start} đứng sau dòng {_day(left.day)} {left.start}: xếp bảng theo thứ tự ngày giờ.']
    return []


def _overlaps(sessions: list[PlanRow]) -> dict[str, str]:
    """day → the clash of two of its sessions."""
    return {left.day: f'{_day(left.day)} có hai buổi trùng giờ: {left.start} «{left.title}» và {right.start} «{right.title}».'
            for left, right in zip(sessions, sessions[1:]) if left.day == right.day and _minutes(right.start) < _end(left)}


def _too_long_days(sessions: list[PlanRow], limit: int, skip: set[str]) -> list[str]:
    days: dict[str, int] = {}
    for row in sessions:
        days[row.day] = days.get(row.day, 0) + _end(row) - _minutes(row.start)
    return [f'{_day(day)} xếp {minutes} phút, quá mức {limit} phút một ngày.' for day, minutes in days.items()
            if minutes > limit and day not in skip]


def _outside(sessions: list[PlanRow], slots: list[dict], before: set, hours: set[int]) -> list[str]:
    free: dict[str, list[list[int]]] = {}
    for slot in sorted(slots, key=lambda slot: (slot['day'], slot['start'])):
        start, end = _minutes(slot['start']), _minutes(slot['end'])
        parts = free.setdefault(slot['day'], [])
        if parts and start <= parts[-1][1]:  # sessions back to back are one stretch
            parts[-1][1] = max(parts[-1][1], end)
        else:
            parts.append([start, end])
    clock = lambda minutes: f'{minutes // 60:02d}:{minutes % 60:02d}'
    problems = []
    for row in sessions:
        if row.key in before or _minutes(row.start) // 60 in hours:
            continue
        parts = free.get(row.day, [])
        if not any(start <= _minutes(row.start) and _end(row) <= end for start, end in parts):
            there = ', '.join(f'{clock(start)}–{clock(end)}' for start, end in parts)
            problems.append(f'{_day(row.day)} {row.start} không nằm trong khoảng trống đã tìm ('
                            + (f'ngày đó có {there}' if there else 'ngày đó không có khoảng nào') + ').')
    return problems


def _wrong_total(text: str, sessions: list[PlanRow]) -> list[str]:
    """The total under the table against its rows: «Tổng 20 giờ» stood under 18 one-hour sessions (2026-12-29)."""
    line = TOTAL.search(text)
    if line is None or not all(row.end for row in sessions):
        return []
    hours = lambda rows: sum(_end(row) - _minutes(row.start) for row in rows) / 60
    study = hours([row for row in sessions if not row.spare])
    # «10 buổi × 1,5 giờ = 15 giờ»: one of the line's numbers is the total.
    if any(min(abs(stated - study), abs(stated - hours(sessions))) < 0.1
           for stated in (float(number.replace(',', '.')) for number in HOURS.findall(line[0]))):
        return []
    return [f'Tổng giờ ghi dưới bảng không khớp: bảng có {study:g} giờ học (không tính dự phòng).']


def _weeks(rows: list[PlanRow]) -> dict[tuple, list[PlanRow]]:
    weeks: dict[tuple, list[PlanRow]] = {}
    for row in rows:
        weeks.setdefault(tuple(date.fromisoformat(row.day).isocalendar())[:2], []).append(row)
    return weeks


def _spare_sessions(sessions: list[PlanRow], before: list[PlanRow], slots: list[dict], text: str) -> list[str]:
    """One spare session a week, after the week's study sessions. A week the student already saw otherwise, in the plan
    shown before, stays as it was."""
    earlier, taken, problems = _weeks(before), {row.key for row in sessions}, []
    for week, rows in _weeks(sessions).items():
        spare, study = [row for row in rows if row.spare], [row for row in rows if not row.spare]
        old = [row.key for row in earlier.get(week, []) if row.spare]
        if len(rows) < 2 or not study or (week in earlier and [row.key for row in spare] == old):
            continue
        name = f'Tuần có {_day(rows[0].day)}'
        last = study[-1]
        if not spare:
            if week in earlier and not old:
                continue
            free = sorted({(slot['day'], slot['start']) for slot in slots
                           if tuple(date.fromisoformat(slot['day']).isocalendar())[:2] == week
                           and (slot['day'], slot['start']) > last.key} - taken)
            if free:
                problems.append(f'{name} không có buổi dự phòng, trong khi còn trống {_day(free[0][0])} {free[0][1]}.')
            elif len(rows) >= 3 and not NO_SPARE_SAID.search(text):
                problems.append(f'{name} không có buổi dự phòng: để khoảng cuối tuần làm dự phòng, hoặc viết thẳng '
                                f'«{NO_SPARE}».')
        elif len(spare) > 1:
            problems.append(f'{name} có {len(spare)} buổi dự phòng, chỉ cần một.')
        elif spare[0].key < last.key:
            problems.append(f'{name}: buổi dự phòng {_day(spare[0].day)} đứng trước buổi học {_day(last.day)}; đổi chỗ để '
                            'buổi dự phòng là buổi cuối của tuần.')
    return problems
