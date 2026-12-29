"""The days and hours of a study plan, laid out by the app from the free slots it found (skills/study_plan/SKILL.md,
Bước 3): each week its study sessions, then one spare session, and a day off.

The answer model used to place the sessions itself, by the steps. In the last four runs with a real model (2026-12-29)
every plan had to be written twice: a spare session midweek, two sessions on one evening, a total that was not the
table's. It now writes only what each session is about (frame.py). Plain arithmetic: nothing is read here.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from app.skill_runtime.personal_calendar.plan_rows import WEEKDAYS, PlanRow, day_label, minutes, week_of, weeks

SPARE_CELLS = ('Dự phòng', 'bù buổi lỡ hoặc phần còn yếu', '—')
HEAD = ('| Ngày | Giờ | Phần | Việc làm | Tự kiểm tra |', '|---|---|---|---|---|')
FULL_WEEK = 6  # free weekdays from which the last one is a day off


def weekday(day: str) -> int:
    return date.fromisoformat(day).weekday()


def looked_at(search: dict, day: str) -> bool:
    asked = search.get('arguments') or {}
    return (str(asked.get('from_day') or day) <= day <= str(asked.get('to_day') or day)
            and weekday(day) in (asked.get('weekdays') or range(7)))


def places(searches: list[dict], now: datetime) -> list[PlanRow]:
    """The free slots these searches found that are still ahead, each once, in time order."""
    found = {(slot['day'], slot['start'], slot['end']) for search in searches
             for slot in (search.get('result') or {}).get('slots') or []}
    ahead = (now.date().isoformat(), f'{now:%H:%M}')
    return [PlanRow(day, start, '', False, end=end) for day, start, end in sorted(found) if (day, start) > ahead]


def latest(searches: list[dict], now: datetime) -> list[PlanRow]:
    """The free slots a plan is made of: a day that two searches looked at is as the later one found it, so evenings and
    weekend mornings may be two searches, and a search made again replaces the first."""
    rows: list[PlanRow] = []
    for search in searches:
        rows = [row for row in rows if not looked_at(search, row.day)] + places([search], now)
    return sorted(rows, key=lambda row: row.key)


def fresh(slots: list[PlanRow], spares: bool = True, per_week: int = 0) -> list[PlanRow]:
    """The study sessions and spare sessions of a new plan. The last free weekday is a day off when six or seven are
    free; a week is filled from its first slot, up to 80 % of its free time and one slot short of its end, and the next
    slot is its spare session. A week with one slot has no spare session; ``spares`` False: no week has.
    ``per_week``: how many sessions the student wants a week, spread evenly over it (T2, T4, T6, then T7 spare)."""
    days = {weekday(slot.day) for slot in slots}
    off = max(days) if len(days) >= FULL_WEEK else None
    rows: list[PlanRow] = []
    for week in weeks(slots).values():
        usable = [slot for slot in week if weekday(slot.day) != off]
        study = min(len(usable) - 1, len(week) * 4 // 5) if len(usable) > 1 else len(usable)
        count = min(study, per_week or study)
        places = [-(-index * (len(usable) - 1) // count) for index in range(count)] if len(usable) > 1 else list(range(count))
        rows += [usable[place] for place in places] + [spare(slot) for slot in usable[places[-1] + 1:][:1] if spares] if places else []
    return rows


def spare(slot: PlanRow, cells: tuple[str, str, str] = SPARE_CELLS) -> PlanRow:
    return PlanRow(slot.day, slot.start, cells[0], True, end=slot.end, cells=cells)


def clash(left: PlanRow, right: PlanRow) -> bool:
    end = lambda row: minutes(row.end) if row.end else minutes(row.start) + 1
    return left.day == right.day and minutes(left.start) < end(right) and minutes(right.start) < end(left)


def after(row: PlanRow, last: PlanRow) -> bool:
    return row.day > last.day or (row.day == last.day and minutes(row.start) >= minutes(last.end or last.start))


def settle(study: list[PlanRow], spares: list[PlanRow], free: list[PlanRow], placed: set, bare: set,
           known: bool = True) -> list[PlanRow]:
    """The plan in time order, each week's spare session after its study sessions. A spare session that is no longer
    after them goes to the week's next free slot, at its own hour when there is one; without a free slot it stays in a
    plan the student has seen (``known``), unless a study session took its place, and else the week has none. ``placed``: the keys of spare sessions the student put where they are; ``bare``: weeks
    that have no spare session by choice."""
    rows = sorted(study, key=lambda row: row.key)
    kept: list[PlanRow] = []
    for week, sessions in weeks(rows).items():
        own = next((row for row in spares if week_of(row.day) == week), None)
        last = max(sessions, key=lambda row: (row.day, row.end or row.start))
        if own is not None and (own.key in placed or after(own, last)):
            kept.append(own)
        elif own is not None or week not in bare:
            open_ = [slot for slot in free if week_of(slot.day) == week and after(slot, last)]
            usual = (own or sessions[0]).start
            slot = next((slot for slot in open_ if slot.start == usual), open_[0] if open_ else None)
            if slot is not None:
                kept.append(spare(slot, own.cells if own is not None else SPARE_CELLS))
            elif known and own is not None and not any(clash(own, row) for row in sessions):
                kept.append(own)
    return sorted(rows + kept, key=lambda row: row.key)


def table(rows: list[PlanRow]) -> list[str]:
    """The lines of the table the student reads (and ``plan_rows`` reads back)."""
    clock = lambda row: f'{row.start}–{row.end}' if row.end else row.start
    return [*HEAD, *(f"| {day_label(row.day)} | {clock(row)} | {row.cells[0]} | {row.cells[1]} | {row.cells[2] or '—'} |"
                     for row in rows)]


def facts(rows: list[PlanRow], before: list[PlanRow], known: bool = True) -> str:
    """The line under the table: its hours, its spare sessions and its days off, counted from the rows. ``before``: the
    plan as it was laid out or shown, for what became of its spare sessions; one the student has not seen (``known`` False)
    only for the weeks that lost theirs."""
    study, spares = [row for row in rows if not row.spare], [row for row in rows if row.spare]
    lengths = {row.length for row in study}
    each = f' × {lengths.pop()} phút' if len(lengths) == 1 else ''
    hours = f'{sum(row.length for row in study) / 60:g}'.replace('.', ',')
    said = [f'**Tổng: {hours} giờ học** ({len(study)} buổi{each})'
            + (f', thêm {len(spares)} buổi dự phòng.' if spares else ', không có buổi dự phòng.')]
    found = weeks(rows)
    unused = [day for day in range(7) if day not in {weekday(row.day) for row in rows}]
    if 0 < len(unused) < 3:
        said.append(f"Nghỉ {', '.join(WEEKDAYS[day] for day in unused)}{' mỗi tuần' if len(found) > 1 else ''}.")
    full = [week for week, sessions in found.items() if len({row.day for row in sessions}) == 7]
    if full:
        said.append(f'{_named(full, found)} không còn ngày nghỉ.')
    old = {week_of(row.day): row for row in before if row.spare}
    new = {week_of(row.day): row for row in spares}
    moved = [(old[week], new[week]) for week in found if week in old and week in new and old[week].day != new[week].day]
    if moved and known:
        said.append('Buổi dự phòng dời ' + _moves(moved) + '.')
    lost = [week for week in found if week in old and week not in new]
    if lost and spares:
        said.append(f'{_named(lost, found)} không còn buổi dự phòng.')
    return ' '.join(said)


def _moves(pairs: list[tuple[PlanRow, PlanRow]]) -> str:
    """``từ T7 sang CN`` when every week changed the same way, else each day."""
    ways = {(weekday(old.day), weekday(new.day)) for old, new in pairs}
    if len(ways) > 1:
        return ', '.join(f'{day_label(old.day)} → {day_label(new.day)}' for old, new in pairs)
    before, now = ways.pop()
    return f'từ {WEEKDAYS[before]} sang {WEEKDAYS[now]}'


def _named(chosen: list[tuple[int, int]], found: dict[tuple[int, int], list[PlanRow]]) -> str:
    """``Tuần 04/01–10/01``."""
    names = []
    for week in chosen:
        monday = date.fromisoformat(found[week][0].day)
        monday -= timedelta(days=monday.weekday())
        names.append(f'{monday:%d/%m}–{monday + timedelta(days=6):%d/%m}')
    return ('Tuần ' if len(names) == 1 else 'Các tuần ') + ', '.join(names)
