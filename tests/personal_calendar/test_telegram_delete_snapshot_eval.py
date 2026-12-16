"""Telegram deletion snapshot validation with isolated calendar storage."""

from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException

from app.skill_runtime.personal_calendar import telegram_calendar as tg


@pytest.fixture
def store():
    with TemporaryDirectory() as folder, ExitStack() as stack:
        stack.enter_context(patch.object(tg, 'DB_PATH', Path(folder) / 'calendar.db'))
        index = stack.enter_context(patch.object(tg.private_graph, 'index_event'))
        remove = stack.enter_context(patch.object(tg.private_graph, 'remove_event'))
        yield index, remove


def event(event_id='event-1', **changes):
    return {
        'id': event_id, 'title': 'Đi làm', 'day': '2026-11-03',
        'start': '08:00:00', 'end': '08:30:00', 'reminder_minutes': 15,
        **changes,
    }


def listing(days=1):
    start = datetime(2026, 11, 3, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))
    return tg.read_calendar(start, start + timedelta(days=days))


def test_delete_multiple_occurrences_from_one_event(store):
    index, _ = store
    tg.save_events([event(recurrence=['RRULE:FREQ=WEEKLY;BYDAY=TU,WE,TH'])])
    snapshots = listing(3)
    assert len(snapshots) == 3
    index.reset_mock()
    results = tg.delete_events(snapshots[:2])
    assert len(results) == 2
    assert len(listing(3)) == 1
    assert listing(3)[0]['start']['dateTime'].startswith('2026-11-05')
    assert len(tg.all_events()[0]['excluded_starts']) == 2
    index.assert_called_once()


def test_stale_second_snapshot_does_not_partially_delete_first(store):
    first = event('event-1')
    second = event('event-2', title='Họp', start='09:00:00', end='09:30:00')
    tg.save_events([first, second])
    snapshots = listing()
    tg.save_events([{**second, 'start': '10:00:00', 'end': '10:30:00'}], update=True)
    with pytest.raises(HTTPException) as error:
        tg.delete_events(snapshots)
    assert error.value.status_code == 409
    assert {item['id'] for item in tg.all_events()} == {'event-1', 'event-2'}


def test_missing_event_snapshot_requires_read_again(store):
    tg.save_events([event()])
    snapshot = listing()[0]
    tg.delete_events([snapshot])
    with pytest.raises(HTTPException) as error:
        tg.delete_events([snapshot])
    assert error.value.status_code == 409
    assert 'đọc lại' in error.value.detail.lower()


def test_timezone_equivalent_occurrence_is_deleted_with_local_exclusion(store):
    tg.save_events([event(recurrence=['RRULE:FREQ=WEEKLY;BYDAY=TU'])])
    snapshot = listing()[0]
    for key in ('start', 'end'):
        snapshot[key]['dateTime'] = datetime.fromisoformat(snapshot[key]['dateTime']).astimezone(timezone.utc).isoformat()
    tg.delete_events([snapshot])
    assert listing() == []
    assert tg.all_events()[0]['excluded_starts'] == ['2026-11-03T08:00:00+07:00']


@pytest.mark.parametrize('field', ['title', 'end'])
def test_changed_title_or_end_rejects_stale_snapshot(store, field):
    initial = event()
    tg.save_events([initial])
    snapshot = listing()[0]
    updated = {**initial, field: 'Họp' if field == 'title' else '09:00:00'}
    tg.save_events([updated], update=True)
    with pytest.raises(HTTPException) as error:
        tg.delete_events([snapshot])
    assert error.value.status_code == 409
    assert tg.all_events()[0][field] == updated[field]


def test_timezone_missing_rejects_snapshot_without_deleting(store):
    tg.save_events([event()])
    snapshot = listing()[0]
    snapshot['start']['dateTime'] = '2026-11-03T08:00:00'
    with pytest.raises(HTTPException) as error:
        tg.delete_events([snapshot])
    assert error.value.status_code == 409
    assert len(tg.all_events()) == 1
