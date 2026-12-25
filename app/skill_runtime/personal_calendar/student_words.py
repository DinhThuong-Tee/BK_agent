"""A calendar draft checked against the words the student typed, for ``draft_calendar_change``: the model's weekdays
follow the weekdays a weekly request names, and a bare "7h" is asked about (sáng or tối) instead of guessed."""
from __future__ import annotations

import re
import unicodedata

from app.core.routing_text import fold

ASK_PERIOD = 'Bạn muốn {hour} giờ là buổi sáng hay buổi chiều/tối?'

# "thứ 3" is Tuesday, 1 here (0 = Monday). "theo thứ tự" (in order) folds to "thu tu" too.
_NAMES = {'2': 0, 'hai': 0, '3': 1, 'ba': 1, '4': 2, 'tu': 2, '5': 3, 'nam': 3, '6': 4, 'sau': 4, '7': 5, 'bay': 5}
_WEEKDAY = re.compile(r'(?<!theo )\b(?:thu\s*(2|3|4|5|6|7|hai|ba|tu|nam|sau|bay)(?!\s+uu tien)|t([2-7])|(chu nhat|cn))\b')
_WEEKLY = re.compile(r'\b(?:hang|moi)\s+tuan\b|\bmoi\s+(?:thu|t[2-7]|chu nhat)\b|\blap\s+lai\b')
_CLOCK = re.compile(r'(?<![\w:.,/])(\d{1,2})(?:h(?:[0-5]\d)?|:[0-5]\d)(?![\w])')  # "7h", "7h30", "07:00"
_PERIOD = re.compile(r'\b(?:sáng|chiều|tối|trưa|đêm|khuya|am|pm)\b')
# Without accents "toi" is also "tôi": a period word counts only beside a clock or a day.
_PLAIN_PERIOD = re.compile(r'(?:\dh\d*|\d:\d\d)\s*(?:sang|chieu|toi|trua|dem)\b|\b(?:sang|chieu|toi)\s+(?:nay|mai)\b'
                           r'|\bbuoi\s+(?:sang|chieu|toi|trua)\b')


def weekdays_named(words: str) -> list[int] | None:
    """The weekdays of the latest line of ``words`` that names any, when it is a weekly request; else None."""
    lines = [fold(line) for line in words.splitlines() if line.strip()]
    weekly = any(_WEEKLY.search(line) for line in lines)
    for line in reversed(lines):
        found = _WEEKDAY.findall(line)
        if found:
            return sorted({6 if sunday else _NAMES[number or short] for number, short, sunday in found}) if weekly else None
    return None


def follow_weekdays(events: list, words: str) -> None:
    """A single weekly event takes the weekdays the student named; a first day off them is computed again."""
    days = weekdays_named(words)
    if days is None or len(events) != 1 or not events[0].weekdays or sorted(events[0].weekdays) == days:
        return
    events[0].weekdays = days
    if events[0].day is not None and events[0].day.weekday() not in days:
        events[0].day = None


def unclear_hour(events: list, words: str) -> int | None:
    """The hour of the only time the student wrote, a bare 1-9 with no sáng/chiều/tối anywhere, when an event starts
    at it ("07:00" and "19h" say which half of the day). A range or several times ("từ 9h đến 9h30") are not asked."""
    text = unicodedata.normalize('NFC', words).casefold()
    if _PERIOD.search(text) or _PLAIN_PERIOD.search(text):
        return None
    clocks = _CLOCK.findall(text)
    if len(clocks) != 1 or len(clocks[0]) != 1 or clocks[0] == '0':
        return None
    hour = int(clocks[0])
    return hour if any(event.start is not None and event.start.hour % 12 == hour for event in events) else None
