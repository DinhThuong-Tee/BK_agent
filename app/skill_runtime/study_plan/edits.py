"""The one line by which the answer model changes the plan the chat shows (frame.py): «Sửa: T6 → T7; 4 → CN 03/01 20:00;
dự phòng → CN; 5 → bỏ». The model says what the student asked for; the app moves the sessions, so none is lost, doubled
or put on a wrong date.

Each part is «what → where». What: a weekday (every session on it), session numbers, a date, «dự phòng», «tất cả», with
«tuần 2» for that week only. Where: a weekday of the same week, a date, an hour, or «bỏ». The parts apply at once to the
plan as it was, so «3 → T6; 4 → T5» changes two sessions over. Words without either («Sửa: nội dung») move nothing.
Sessions of days gone by move only when named by their number or date.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta

from app.skill_runtime.personal_calendar.plan_rows import DAY, LABEL, TIME, WEEKDAYS, PlanRow, day_in, day_label, minutes, week_of
from app.skill_runtime.study_plan.layout import weekday

LINE = re.compile(r'\W*sửa\W*:\W*(.*)', re.IGNORECASE)
ARROW = re.compile(r'→|->|=>|⇒|➜|\bsang\b', re.IGNORECASE)
NAMES = [(re.compile(rf'thứ\s*(?:{words})\b', re.IGNORECASE), label) for words, label in (
    ('hai|2', 'T2'), ('ba|3', 'T3'), ('tư|4', 'T4'), ('năm|5', 'T5'), ('sáu|6', 'T6'), ('bảy|bẩy|7', 'T7'))]
NAMES.append((re.compile(r'chủ\s*nhật', re.IGNORECASE), 'CN'))
WEEK = re.compile(r'tuần\s*(\d+)', re.IGNORECASE)
SPARE = re.compile(r'dự\s*phòng', re.IGNORECASE)
WHAT = re.compile(r'(?P<all>tất\s*cả|mọi\s*buổi)|(?P<day>\d{1,2}/\d{1,2}(?:/\d{4})?)|\b(?P<label>T[2-7]|CN)\b(?!\s*\d{1,2}/)'
                  r'|\b(?P<first>\d+)(?:\s*[-–]\s*(?P<last>\d+))?\b', re.IGNORECASE)
DROP = re.compile(r'\W*(?:bỏ|xoá|xóa|huỷ|hủy|không học)\b', re.IGNORECASE)
DAY_END = 24 * 60


@dataclass(slots=True)
class Edited:
    study: dict[int, PlanRow]                   # number → where the session is now; a dropped one is not here
    spares: list[PlanRow]
    placed: set = field(default_factory=set)    # the keys of the spare sessions this line moved
    dropped: set = field(default_factory=set)   # the weeks whose spare session it dropped
    problems: list[str] = field(default_factory=list)


def apply(body: str, study: dict[int, PlanRow], spares: list[PlanRow], weeks: list[tuple], now: datetime,
          free: set[str] = frozenset()) -> Edited:
    """The plan after the line's words ``body``; ``weeks``: its weeks in order, «tuần 1» first; ``free``: the days with a
    free slot, when known: a spare session does not follow «dự phòng → CN» to a Sunday without one."""
    for name, label in NAMES:
        body = name.sub(label, body)
    body = ARROW.sub('→', re.sub(r'[*`_]', '', body))
    sessions = {**study, **{-index: row for index, row in enumerate(spares, 1)}}
    moves, problems = {}, []
    for clause in body.split(';'):
        waiting = ''  # words before the arrow's own part: «4, 9 → T7», «bỏ T6, dồn → T7»
        for part in re.split(r',(?=[^,→]*→)', clause):
            what, arrow, where = part.partition('→')
            if not arrow:
                waiting += ' ' + what
                continue
            if DROP.match(waiting) and _chosen(what, sessions, weeks, now):  # «bỏ 5, T6 → T7»
                moves.update(dict.fromkeys(_chosen(waiting, sessions, weeks, now)))
                waiting = ''
            chosen, (target, wrong) = _chosen(f'{waiting} {what}', sessions, weeks, now), _where(where, now)
            waiting = ''
            if chosen and not wrong:
                moves.update(dict.fromkeys(chosen, target))
            elif chosen or not wrong:  # neither side is a session or a time: words about what the sessions are about
                problems.append(wrong or f'Dòng Sửa: không có buổi nào là «{what.strip()}».')
        if DROP.match(waiting):  # «bỏ T6»
            moves.update(dict.fromkeys(_chosen(waiting, sessions, weeks, now)))
    ahead = [number for number, row in study.items() if row.day >= now.date().isoformat()]
    hours = {tuple(moves[number][2]) for number in ahead if moves.get(number) and moves[number][:2] == (None, None)}
    if len(hours) == 1 and all(moves.get(number) and moves[number][:2] == (None, None) for number in ahead):
        # every session to one hour («1-20 → 06:00»): the spare ones go with them
        moves = {**{-index: (None, None, [*hours][0]) for index, row in enumerate(spares, 1) if row.day >= now.date().isoformat()}, **moves}
    result = Edited({}, [], problems=problems)
    for number, row in sessions.items():
        moved = number in moves
        new = row if not moved else _moved(row, moves[number]) if moves[number] is not None else None
        if new is not None and number < 0 and free and new.day not in free and moves.get(number, (True,))[0] is None:
            new, moved = row, False
        if number > 0:
            if new is not None:
                result.study[number] = new
        elif new is None:
            result.dropped.add(week_of(row.day))
        else:
            result.spares.append(new)
            if moved:
                result.placed.add(new.key)
    return result


def _chosen(what: str, sessions: dict[int, PlanRow], weeks: list[tuple], now: datetime) -> list[int]:
    """The sessions the words name; the spare ones have negative numbers."""
    numbers = [int(number) for number in WEEK.findall(what)]
    found = {number: row for number, row in sessions.items()
             if not numbers or any(0 < week <= len(weeks) and weeks[week - 1] == week_of(row.day) for week in numbers)}
    words = WEEK.sub(' ', what)
    if SPARE.search(words):
        found = {number: row for number, row in found.items() if number < 0}
    tests = [_test(item, now) for item in WHAT.finditer(words)]
    if not tests and not numbers and not SPARE.search(words):
        return []
    ahead = lambda row: row.day >= now.date().isoformat()
    return [number for number, row in found.items()
            if (not tests and ahead(row)) or any(test(number, row) for test in tests)]


def _test(item: re.Match, now: datetime):
    today = now.date().isoformat()
    if item['all']:
        return lambda number, row: row.day >= today
    if item['day']:
        day = day_in(item['day'], now)
        return lambda number, row: day is not None and row.day == day.isoformat()
    if item['label']:
        index = WEEKDAYS.index(item['label'].upper())
        return lambda number, row: weekday(row.day) == index and row.day >= today
    first, last = int(item['first']), int(item['last'] or item['first'])
    return lambda number, row: first <= number <= last


def _where(words: str, now: datetime) -> tuple[tuple | None, str]:
    """((day, weekday, hours), '') or, for «bỏ», (None, ''); else what is wrong with the words."""
    if DROP.match(words):
        return None, ''
    day, label = day_in(words, now), LABEL.search(words)
    hours = [f'{int(hour):02d}:{minute or "00"}' for hour, minute in TIME.findall(DAY.sub(' ', words))]
    if day is not None and label and WEEKDAYS[day.weekday()] != label[1].upper():
        return None, f'Dòng Sửa ghi «{words.strip()}», nhưng ngày đó là {day_label(day.isoformat())}.'
    if day is None and not label and not hours:
        return None, f'Dòng Sửa: không đọc được «{words.strip()}» là ngày hay giờ nào.'
    return (day, WEEKDAYS.index(label[1].upper()) if label else None, hours), ''


def _moved(row: PlanRow, target: tuple) -> PlanRow:
    day, index, hours = target
    if day is None:
        day = date.fromisoformat(row.day)
        day += timedelta(days=index - day.weekday()) if index is not None else timedelta()
    start = hours[0] if hours else row.start
    return replace(row, day=day.isoformat(), start=start, end=hours[1] if len(hours) > 1 else ends(start, row.length), label='')


def ends(start: str, length: int) -> str:
    """The end of a session of ``length`` minutes; '' when the length is not known or midnight comes first."""
    end = minutes(start) + length
    return f'{end // 60:02d}:{end % 60:02d}' if length and end < DAY_END else ''
