"""The busy intervals of the calendar's agent tools read this computer's calendars and Google at the same time
(app/skill_runtime/personal_calendar/agent_data.py, 2026-12-16): the step waits for the slower read, not both."""
from __future__ import annotations

import contextvars
import threading
import time
from datetime import date

import pytest

from app.skill_runtime.connections import google_calendar
from app.skill_runtime.personal_calendar import agent_data, telegram_calendar
from app.skill_runtime.personal_calendar.agent_tools import DateRange
from mcp_servers.services.study_profile import private_graph

DELAY = 0.3
DAY = date(2026, 12, 21)
GOOGLE_EVENT = {'id': 'g1', 'title': 'Họp CLB', 'start': {'dateTime': '2026-12-21T19:00:00+07:00'},
                'end': {'dateTime': '2026-12-21T20:00:00+07:00'}}

marker = contextvars.ContextVar('marker', default=None)


@pytest.fixture
def connected(tmp_path, monkeypatch):
    token = tmp_path / 'token.bin'
    token.write_bytes(b'x')
    monkeypatch.setattr(google_calendar, 'TOKEN_FILE', token)
    threads = {}

    def slow_local():
        threads['local'] = threading.current_thread()
        time.sleep(DELAY)
        return []

    def slow_google(begin, end):
        threads['google'] = threading.current_thread()
        time.sleep(DELAY)
        return [GOOGLE_EVENT]
    monkeypatch.setattr(private_graph, 'schedule', slow_local)
    monkeypatch.setattr(telegram_calendar, 'all_events', lambda: [])
    monkeypatch.setattr(google_calendar, 'read_calendar', slow_google)
    return threads


def test_google_and_this_computer_are_read_at_the_same_time(connected):
    started = time.perf_counter()
    busy = agent_data.schedule_snapshot(DateRange(from_day=DAY, to_day=DAY, scope='all'))
    seconds = time.perf_counter() - started
    assert [item['id'] for item in busy] == ['g1']
    assert connected['local'] is not connected['google']
    assert seconds < DELAY * 1.8, seconds  # one wait, not two


def test_a_local_read_does_not_start_a_google_read(connected, monkeypatch):
    monkeypatch.setattr(google_calendar, 'read_calendar', lambda begin, end: pytest.fail('Google was read'))
    assert agent_data.schedule_snapshot(DateRange(from_day=DAY, to_day=DAY)) == []


def test_errors_are_as_before(connected, monkeypatch):
    def broken(begin, end):
        raise RuntimeError('google down')
    monkeypatch.setattr(google_calendar, 'read_calendar', broken)
    with pytest.raises(RuntimeError, match='google down'):
        agent_data.schedule_snapshot(DateRange(from_day=DAY, to_day=DAY, scope='all'))
    monkeypatch.setattr(private_graph, 'schedule', lambda: (_ for _ in ()).throw(OSError('local db')))
    with pytest.raises(OSError, match='local db'):  # the local error first, as before
        agent_data.schedule_snapshot(DateRange(from_day=DAY, to_day=DAY, scope='all'))
    google_calendar.TOKEN_FILE.unlink()
    monkeypatch.setattr(private_graph, 'schedule', lambda: [])
    with pytest.raises(ValueError, match='Chưa kết nối Google'):
        agent_data.schedule_snapshot(DateRange(from_day=DAY, to_day=DAY, scope='all'))


def test_the_google_read_sees_the_turns_context(connected, monkeypatch):
    """The thread runs in a copy of the caller's context: the turn's trace (tracing's context variables) goes on."""
    seen = []
    marker.set('turn')
    monkeypatch.setattr(google_calendar, 'read_calendar', lambda begin, end: seen.append(marker.get()) or [])
    agent_data.schedule_snapshot(DateRange(from_day=DAY, to_day=DAY, scope='all'))
    assert seen == ['turn']
