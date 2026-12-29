"""The sessions of the exam or study plan the chat showed last (skills/exam_planning, skills/study_plan), read from its
own table, so a draft of it does not depend on what the model copies: ``draft_calendar`` takes each session's title from
its row and says on the card how many sessions are still to be drafted.

2026-12-28: a real model drafted a 20-session plan as 14 sessions all called "Tự học Python", up to the middle of a week,
without a word about the other 6.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

NOTE = 'plan_note'  # the run's scratch (draft_calendar) → the draft's card (CalendarTaskMixin.calendar)
NAME_COLUMNS = ('phần', 'môn')
WORK_COLUMNS = ('việc làm', 'nội dung cụ thể', 'nội dung')
KIND_COLUMN = 'loại'
SPARE = re.compile(r'(?:buổi |tuần )?(?:dự phòng|nghỉ|bù)\b', re.IGNORECASE)
DAY = re.compile(r'\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b')
TIME = re.compile(r'\b(\d{1,2})(?::|h)(\d{2})?')
LABEL = re.compile(r'(T[2-7]|CN)\b', re.IGNORECASE)
EXAM = re.compile(r'\W*(?:(?:ngày|buổi|giờ|lịch)\s+)?thi\b(?!\s+thử)', re.IGNORECASE)  # the exam itself, not a session
TITLE_CHARS = 200  # EventDraft.title
# The student names the events themselves: the title the model passes is theirs, not a shortcut.
OWN_NAME = re.compile(r'đặt tên|tên chung|cùng tên|cùng một tên|tên là|tiêu đề', re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class PlanRow:
    day: str     # 2027-01-04
    start: str   # 19:00
    title: str
    spare: bool  # «Dự phòng», «Nghỉ»: not a study session
    end: str = ''    # '' when the row has none («18:00 (1h30)» gives a length)
    label: str = ''  # the weekday as written, T2…CN
    rest: bool = False
    exam: bool = False

    @property
    def key(self) -> tuple[str, str]:
        return self.day, self.start


def _cells(line: str) -> list[str]:
    return [re.sub(r'[*_`]{2,}|`', '', cell).replace('\\|', '|').strip()
            for cell in re.split(r'(?<!\\)\|', line.strip().strip('|'))]


def _day(text: str, now: datetime) -> date | None:
    """``T2 28/12``: the plan's table has no year, so the nearest such day to now."""
    found = DAY.search(text)
    if not found:
        return None
    day, month, year = found.groups()
    days = []
    for candidate in ([int(year)] if year else range(now.year - 1, now.year + 2)):
        try:
            days.append(date(candidate, int(month), int(day)))
        except ValueError:
            continue
    return min(days, key=lambda item: abs((item - now.date()).days), default=None)


def _tables(text: str, now: datetime) -> list[list[PlanRow]]:
    """The tables that have «Ngày» and «Giờ», each with its dated rows as written."""
    tables, columns = [], None
    for line in text.splitlines():
        if not line.lstrip().startswith('|'):
            columns = None
            continue
        cells = _cells(line)
        if columns is None:
            names = [cell.casefold() for cell in cells]
            columns = {name: index for index, name in reversed(list(enumerate(names)))} if {'ngày', 'giờ'} <= set(names) else None
            tables.append([])
            continue
        cell = lambda *names: next((cells[columns[name]] for name in names if name in columns and columns[name] < len(cells)), '')
        day, times = _day(cell('ngày'), now), [f'{int(hour):02d}:{minute or "00"}' for hour, minute in TIME.findall(cell('giờ'))]
        if not day or not times:
            continue
        name, work, kind = cell(*NAME_COLUMNS), cell(*WORK_COLUMNS), cell(KIND_COLUMN)
        title = ' – '.join(filter(None, (name, work))) + (f' ({kind})' if kind else '')
        label = LABEL.match(cell('ngày'))
        tables[-1].append(PlanRow(
            day.isoformat(), times[0], title[:TITLE_CHARS].strip(), bool(SPARE.match(name or work)),
            end=times[1] if len(times) > 1 and times[1] > times[0] else '', label=label[1].upper() if label else '',
            rest=(name or work).casefold().startswith('nghỉ'), exam=any(EXAM.match(part) for part in (name, work, kind))))
    return [table for table in tables if table]


def table(text: str, now: datetime) -> tuple[list[PlanRow], bool]:
    """(the plan's rows as written, whether another table for the same days was left out). A plan may have a table for
    each week; of two tables for the same days the last counts: a model that sees its table is wrong writes the right
    one below it (2026-12-28)."""
    rows, replaced = [], False
    for part in reversed(_tables(text, now)):
        if {row.day for row in part} & {row.day for row in rows}:
            replaced = True
        else:
            rows = part + rows
    return rows, replaced


def read(text: str, now: datetime) -> list[PlanRow]:
    """The plan's sessions in time order; [] for a plan by weeks or without a table. Two rows at one time are one
    session, the study one before a spare one."""
    rows: dict[tuple[str, str], PlanRow] = {}
    for row in table(text, now)[0]:
        if row.key not in rows or (rows[row.key].spare and not row.spare):
            rows[row.key] = row
    return sorted(rows.values(), key=lambda row: row.key)


def drafted(rows: list[PlanRow], slots: list[dict]) -> dict[str, PlanRow]:
    """slot_id → its row when these slots are sessions of the plan, else {}. Only slots of the plan search (strategy
    spread, whose id is the time itself) and only when every one is in the table: other events that happen to fall on
    a plan's hours keep the names the student gave them."""
    by_time = {row.key: row for row in rows}
    found = {slot['slot_id']: by_time.get((slot['day'], slot['start'])) for slot in slots}
    if not found or not all(found.values()) or any(slot['slot_id'] != f"{slot['day']}T{slot['start']}" for slot in slots):
        return {}
    return found


def _dates(rows: list[PlanRow]) -> str:
    first, last = (date.fromisoformat(row.day).strftime('%d/%m') for row in (rows[0], rows[-1]))
    return first if first == last else f'{first}–{last}'


def left_note(rows: list[PlanRow], chosen: dict[str, PlanRow]) -> str:
    """What the card says when sessions of the plan after this draft's first one are not in it; '' when none is left."""
    here = sorted((row for row in chosen.values() if not row.spare and not row.exam), key=lambda row: row.key)
    if not here:
        return ''
    keys = {row.key for row in here}
    study = [row for row in rows if not row.spare and not row.exam]
    left = [row for row in study if row.key > here[0].key and row.key not in keys]
    if not left:
        return ''
    return (f'Kế hoạch có {len(study)} buổi (không tính dự phòng); bản nháp này có {len(here)} buổi ({_dates(here)}). '
            f'**Còn {len(left)} buổi ({_dates(left)}) chưa lập nháp**: lưu xong bản này, nhắn «lập nháp các buổi còn lại».')


def by_weeks(slots: list[dict], limit: int) -> list[int]:
    """How many sessions each draft takes when the slots (in time order) are split at whole weeks, at most ``limit`` in
    one; a week with more than that is cut at the limit."""
    weeks: dict[tuple, int] = {}
    for slot in slots:
        week = tuple(date.fromisoformat(slot['day']).isocalendar())[:2]
        weeks[week] = weeks.get(week, 0) + 1
    drafts = [0]
    for count in weeks.values():
        if drafts[-1] and drafts[-1] + count > limit:
            drafts.append(0)
        while drafts[-1] + count > limit:
            drafts[-1], count = limit, count - limit
            drafts.append(0)
        drafts[-1] += count
    return [count for count in drafts if count]
