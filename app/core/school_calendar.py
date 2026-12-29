"""HUST school weeks: which date a timetable week is, which week a date is in, and the days off (hướng 1).

The timetable numbers weeks across the school year ("Tuần 2-9,11-18"; week 10 is the HK1 midterm week), counted from
the Monday of week 1 in config/school_calendar.yaml, copied from the official yearly plan. A year with no plan there
is unknown: every function then answers None or nothing, and the calendar asks for dates as before instead of guessing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

import yaml

from app.core.paths import CORPUS

DATA = CORPUS / "config" / "school_calendar.yaml"
# The weeks a class meets, as class_table.compact_weeks writes them in an event's notes: "Tuần học: 2-9,11-18".
WEEKS_NOTE = re.compile(r"Tuần học:\s*(\d{1,2}(?:\s*-\s*\d{1,2})?(?:\s*,\s*\d{1,2}(?:\s*-\s*\d{1,2})?)*)")
TERM = re.compile(r"^(20\d{2})\.?[123]$")
# The meetings QLĐT marks cancelled, as portal_timetable writes them in a class event's notes: "Nghỉ theo QLĐT: 17/12/2026".
CANCELLED_NOTE = re.compile(r"Nghỉ theo QLĐT:\s*(\d{1,2}/\d{1,2}/\d{4}(?:\s*,\s*\d{1,2}/\d{1,2}/\d{4})*)")


@dataclass(frozen=True, slots=True)
class SchoolYear:
    name: str
    source: str
    week_one: date
    weeks: int
    holidays: dict[date, str]

    @property
    def last_day(self) -> date:
        return self.week_one + timedelta(weeks=self.weeks, days=-1)

    def holidays_from(self, day: date) -> list[tuple[date, date, str]]:
        """(first day, last day, name) of each holiday that ends on ``day`` or later, in order."""
        spans: list[tuple[date, date, str]] = []
        for when, name in sorted(self.holidays.items()):
            if spans and spans[-1][2] == name and when - spans[-1][1] == timedelta(days=1):
                spans[-1] = (spans[-1][0], when, name)
            else:
                spans.append((when, when, name))
        return [span for span in spans if span[1] >= day]

    def monday(self, week: int) -> date | None:
        return self.week_one + timedelta(weeks=week - 1) if 1 <= week <= self.weeks else None

    def week_of(self, day: date) -> int | None:
        return (day - self.week_one).days // 7 + 1 if self.week_one <= day <= self.last_day else None


@lru_cache(maxsize=1)
def years() -> tuple[SchoolYear, ...]:
    try:
        raw = yaml.safe_load(DATA.read_text(encoding="utf-8")) or {}
    except FileNotFoundError:
        return ()
    found = []
    for item in raw.get("years") or ():
        holidays: dict[date, str] = {}
        for entry in item.get("holidays") or ():
            first = entry["from"]
            for offset in range(((entry.get("to") or first) - first).days + 1):
                holidays[first + timedelta(days=offset)] = str(entry["name"])
        found.append(SchoolYear(name=str(item["name"]), source=str(item.get("source") or ""), week_one=item["week_one"],
                                weeks=int(item["weeks"]), holidays=holidays))
    return tuple(found)


def year_of(day: date) -> SchoolYear | None:
    return next((year for year in years() if year.week_one <= day <= year.last_day), None)


def year_of_term(term: str | None) -> SchoolYear | None:
    """The school year of a semester code: 20261, 2026.2 and 20263 are all in 2026-2027."""
    match = TERM.match(str(term or "").strip())
    return next((year for year in years() if year.week_one.year == int(match[1])), None) if match else None


def week_label(day: date) -> str:
    """"tuần 12" for a day in a known school year, else ""."""
    year = year_of(day)
    return f"tuần {year.week_of(day)}" if year else ""


def parse_weeks(text: str) -> list[int]:
    """[2, 3, …, 9, 11, …] from "2-9,11-18"; [] when the text holds no week list."""
    weeks: set[int] = set()
    for part in str(text or "").split(","):
        bounds = [int(value) for value in re.findall(r"\d{1,2}", part)]
        if len(bounds) == 1:
            weeks.add(bounds[0])
        elif len(bounds) == 2 and bounds[0] <= bounds[1]:
            weeks.update(range(bounds[0], bounds[1] + 1))
    return sorted(weeks)


def weeks_in_notes(notes: str) -> list[int]:
    match = WEEKS_NOTE.search(notes or "")
    return parse_weeks(match[1]) if match else []


def cancelled_in_notes(notes: str) -> list[date]:
    """The days of "Nghỉ theo QLĐT: dd/mm/yyyy, …" in an event's notes; a day that is not a date is left out."""
    match = CANCELLED_NOTE.search(notes or "")
    days = []
    for text in re.findall(r"\d{1,2}/\d{1,2}/\d{4}", match[1] if match else ""):
        day, month, year = (int(part) for part in text.split("/"))
        try:
            days.append(date(year, month, day))
        except ValueError:
            continue
    return sorted(set(days))


@dataclass(frozen=True, slots=True)
class ClassSeries:
    """A weekly class over its teaching weeks: the days it meets, and the days in between it does not."""
    year: SchoolYear
    dates: tuple[date, ...]
    skipped: tuple[date, ...]          # weeks off the list (midterm week, Tết) on the class's weekdays
    holidays: tuple[tuple[date, str], ...]   # teaching weeks' days that are public holidays

    @property
    def first(self) -> date:
        return self.dates[0]

    @property
    def last(self) -> date:
        return self.dates[-1]


def class_series(year: SchoolYear, weeks: list[int], weekdays: list[int]) -> ClassSeries | None:
    """The meetings of a class on ``weekdays`` (0 = Monday) in ``weeks``; None when a week is outside the year."""
    if not weeks or not weekdays or any(year.monday(week) is None for week in weeks):
        return None
    taught = set(weeks)
    meets, skipped, holidays = [], [], []
    for week in range(min(weeks), max(weeks) + 1):
        for weekday in sorted(set(weekdays)):
            day = year.monday(week) + timedelta(days=weekday)
            if week not in taught:
                skipped.append(day)
            elif day in year.holidays:
                holidays.append((day, year.holidays[day]))
            else:
                meets.append(day)
    if not meets:
        return None
    first, last = meets[0], meets[-1]
    return ClassSeries(year=year, dates=tuple(meets), skipped=tuple(day for day in skipped if first < day < last),
                       holidays=tuple(item for item in holidays if first < item[0] < last))
