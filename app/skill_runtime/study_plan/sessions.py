"""The sessions of one study plan as the answer model names them, by number, and the table the app makes of what it
writes (frame.py): each session at its place, the week's spare session after them, the total below."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import datetime

from app.skill_runtime.personal_calendar import plan_rows
from app.skill_runtime.personal_calendar.plan_rows import PlanRow, clean, day_label, week_of, weeks
from app.skill_runtime.study_plan import edits, layout

NUMBER_COLUMNS = {'buổi', 'số buổi', 'buổi số', 'số', 'stt', '#'}
NUMBER = re.compile(r'\W*(?:buổi\s*)?(\d{1,3})(?![\d/:h])', re.IGNORECASE)
RULE = re.compile(r':?-+:?')
KEPT = {'', '-', '—', '…', '...', 'giữ nguyên', 'như cũ'}  # a cell that leaves what the session was about


@dataclass(slots=True)
class Table:
    """A table of numbered sessions in the model's text: which cells are «Phần», «Việc làm», «Tự kiểm tra», its rows as
    written, and whether the text has gone on after it."""
    columns: tuple[int | None, ...]
    rows: list[list[str]] = field(default_factory=list)
    ended: bool = False

    @classmethod
    def of(cls, cells: list[str]) -> Table | None:
        """The table this head opens; None for any other table (one with its own days, a plan by weeks)."""
        names = [clean(cell).casefold() for cell in cells]
        if names[0] not in NUMBER_COLUMNS or 'giờ' in names:
            return None
        where = lambda options: next((names.index(name) for name in options if name in names), None)
        return cls(tuple(where(options) for options in (plan_rows.NAME_COLUMNS, plan_rows.WORK_COLUMNS, plan_rows.TEST_COLUMNS)))

    def sessions(self) -> list[tuple[str, tuple[str, ...]]]:
        """(the first cell, what the session is about) of each row, without spare sessions: the app writes those."""
        about = lambda row: tuple(row[index] if index is not None and index < len(row) else '' for index in self.columns)
        found = [(clean(row[0]), about(row)) for row in self.rows if not all(RULE.fullmatch(cell) for cell in row)]
        return [(cell, words) for cell, words in found if any(words) and not plan_rows.SPARE.match(clean(words[0] or words[1]))]


@dataclass(frozen=True, slots=True)
class Plan:
    rows: list[PlanRow]  # study and spare sessions in time order; the study ones are numbered from 1
    free: list[PlanRow]  # the free slots known, its own places among them or not
    now: datetime
    known: bool = True   # the student has seen it: what became of its spare sessions is worth a word

    def study(self) -> dict[int, PlanRow]:
        return dict(enumerate((row for row in self.rows if not row.spare), 1))

    def spares(self) -> list[PlanRow]:
        return [row for row in self.rows if row.spare]

    def weeks(self) -> list[tuple[int, int]]:
        """«Tuần 1», «Tuần 2»…: the plan's own weeks and the later ones that still have a free slot."""
        own = {week_of(row.day) for row in self.rows}
        return sorted(own | {week_of(slot.day) for slot in self.free if week_of(slot.day) > min(own)})

    def listed(self) -> dict:
        """What the answer model reads of the plan: a line a week with the numbers, the days and what is still free."""
        study = self.study()
        usual = study[1]
        hours = lambda row: '' if (row.start, row.end) == (usual.start, usual.end) else f' {row.start}' + (f'–{row.end}' if row.end else '')
        about = lambda row: f' ({clean(row.cells[0])})' if row.cells[0] else ''
        open_ = [slot for slot in self.free if not any(layout.clash(slot, row) for row in self.rows)]
        lines = []
        for index, week in enumerate(self.weeks(), 1):
            here = lambda row: week_of(row.day) == week
            parts = ['; '.join(f'{number} = {day_label(row.day)}{hours(row)}{about(row)}' for number, row in study.items() if here(row)),
                     ', '.join(f'dự phòng {day_label(row.day)}{hours(row)}' for row in self.spares() if here(row)),
                     ', '.join(f'còn trống {day_label(row.day)}{hours(row)}' for row in open_ if here(row))]
            lines.append(f"Tuần {index}: {' | '.join(filter(None, parts))}")
        clock = f'{usual.start}–{usual.end} ({usual.length} phút)' if usual.end else usual.start
        return {'buoi_hoc': f'{len(study)} buổi, số 1 tới {len(study)}; giờ {clock}, buổi nào khác giờ thì ghi riêng', 'tuan': lines}

    def written(self, tables: list[Table], problems: list[str]) -> list[list[str]]:
        """The lines of each table of a plan the model wrote in full. Sessions it left out are not in the plan; while a
        table is still being written, its last week waits for its spare session."""
        study = self.study()
        parts = [[row for _, row in self._sessions(table, study, problems)] for table in tables]
        whole = self._whole([row for part in parts for row in part], self.spares(), set(), set())
        last = {week: max(row.key for row in rows if not row.spare) for week, rows in weeks(whole).items()}
        shown = []
        for table, part in zip(tables, parts):
            keys, open_week = {row.key for row in part}, None if table.ended or not part else week_of(part[-1].day)
            spares = [row for row in whole if row.spare and last[week_of(row.day)] in keys and week_of(row.day) != open_week]
            shown.append(layout.table(sorted(part + spares, key=lambda row: row.key)) if part else [])
        if whole and tables[-1].ended:
            shown[-1] += ['', layout.facts(whole, self.rows, self.known)]
        return shown

    def edited(self, words: str, tables: list[Table], problems: list[str], done: bool) -> list[str]:
        """The lines of this plan after «Sửa: ``words``», with the sessions the tables under it write anew."""
        changed = edits.apply(words, self.study(), self.spares(), self.weeks(), self.now, {slot.day for slot in self.free})
        problems += changed.problems
        study = dict(changed.study)
        for table in tables:
            for number, row in self._sessions(table, changed.study, problems):
                study[number or max(study, default=0) + 1] = row
        if done and (empty := [str(number) for number, row in study.items() if not any(row.cells)]):
            problems.append(f"Chưa có nội dung cho buổi {', '.join(empty)}.")
        whole = self._whole(list(study.values()), changed.spares, changed.placed, changed.dropped)
        return [*layout.table(whole), '', layout.facts(whole, self.rows, self.known)] if whole else []

    def _whole(self, study: list[PlanRow], spares: list[PlanRow], placed: set, dropped: set) -> list[PlanRow]:
        """The sessions with their weeks' spare ones; places the plan's sessions had may be free now too."""
        had = {week_of(row.day) for row in self.spares()}
        without = {week_of(row.day) for row in self.rows} - had | dropped
        places = {(row.day, row.start, row.end) for row in [*self.free, *self.rows]}
        return layout.settle(study, spares, [PlanRow(day, start, '', False, end=end) for day, start, end in sorted(places)], placed, without,
                             self.known)

    def _sessions(self, table: Table, study: dict[int, PlanRow], problems: list[str]) -> list[tuple[int, PlanRow]]:
        """(number, session) of each row, at the place its first cell names; number 0: one more session, given by its day."""
        found: list[tuple[int, PlanRow]] = []
        for cell, about in table.sessions():
            named, day = NUMBER.match(cell), plan_rows.day_in(cell, self.now)
            number, place = int(named[1]) if named else 0, None
            if named:
                place = study.get(number)
                if place is None:
                    problems.append(f'Không có buổi {number}: chỉ có buổi {min(study, default=0)} tới {max(study, default=0)}.')
            elif day:
                number, place = self._on(day.isoformat(), cell, study, [row for _, row in found])
            else:
                problems.append(f'Cột Buổi ghi «{cell}», không phải số buổi hay ngày.')
            if place is not None:
                about = tuple(old if clean(new).casefold() in KEPT else new for new, old in zip(about, place.cells))
                found.append((number, replace(place, title=clean(about[0]), cells=about)))
        return found

    def _on(self, day: str, cell: str, study: dict[int, PlanRow], found: list[PlanRow]) -> tuple[int, PlanRow]:
        """The session a day names: the plan's own one of that day, else a new one (number 0) in the day's free slot, at the
        plan's usual hour when there is one."""
        hours = [f'{int(hour):02d}:{minute or "00"}' for hour, minute in plan_rows.TIME.findall(plan_rows.DAY.sub(' ', cell))]
        taken = {row.key for row in found}
        for number, row in study.items():
            if row.day == day and row.key not in taken and (not hours or row.start == hours[0]):
                return number, row
        usual = next(iter(study.values()), self.rows[0])
        start = hours[0] if hours else usual.start
        slots = [slot for slot in self.free if slot.day == day and not any(layout.clash(slot, row) for row in [*study.values(), *found])]
        slot = next((slot for slot in slots if slot.start == start), slots[0] if slots and not hours else None)
        return 0, slot or PlanRow(day, start, '', False, end=hours[1] if len(hours) > 1 else edits.ends(start, usual.length))
