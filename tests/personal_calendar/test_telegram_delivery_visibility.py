"""Read-only review of Telegram reminders using only temporary data."""

import hashlib
import json
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.skill_runtime.personal_calendar import telegram_calendar as tg
from app.skill_runtime.personal_calendar import telegram_routes as routes


NOW = datetime.fromisoformat('2026-11-03T09:00:00+07:00')


def client(tmp_path, enabled=True, connected=True):
    app = FastAPI()
    app.include_router(routes.router)
    db = tmp_path / 'calendar.sqlite3'
    recipient = tmp_path / 'recipient.json'
    if connected:
        recipient.write_text(json.dumps({'bot_id': '123456', 'username': 'fake_bot', 'chat_id': 7}), encoding='utf-8')
    stack = [
        patch.object(tg, 'DB_PATH', db),
        patch.object(tg, 'RECIPIENT_FILE', recipient),
        patch.object(tg, 'TOKEN_FILE', tmp_path / 'missing-token'),
        patch.object(routes, 'settings', SimpleNamespace(telegram_delivery_visibility_enabled=enabled)),
        patch.object(tg.local_clock, 'now_local', return_value=NOW),
        patch.object(tg, 'bot_token', return_value='123456:' + 'a' * 35),
        patch.object(tg, 'credentials', side_effect=AssertionError('status must not migrate credentials')) if enabled else patch.object(tg, 'credentials', return_value={'username': 'fake_bot', 'chat_id': 7}),
        patch.object(tg, 'api', side_effect=AssertionError('network forbidden')),
        patch.object(tg.private_graph, 'index_event'),
    ]
    from contextlib import ExitStack
    context = ExitStack()
    for item in stack:
        context.enter_context(item)
    return TestClient(app), db, context


def event(event_id, day, status='tentative', recurrence=None):
    row = {'id': event_id, 'title': event_id, 'day': day, 'start': '08:00',
           'end': '08:30', 'reminder_minutes': 15, 'status': status}
    if recurrence:
        row['recurrence'] = recurrence
    return row


def test_review_lists_unknown_exhausted_and_skipped_per_occurrence_without_writes(tmp_path):
    http, db, context = client(tmp_path)
    with context:
        tg.save_events([
            event('weekly', '2026-11-02', recurrence=['RRULE:FREQ=WEEKLY;BYDAY=MO,TU']),
            event('exhausted', '2026-11-03'), event('sent', '2026-11-03'),
            event('retrying', '2026-11-03'),
        ])
        with tg.connection() as conn:
            conn.executemany('INSERT INTO deliveries VALUES (?, ?, ?, ?, ?)', [
                ('weekly', '2026-11-02T08:00:00+07:00', 'unknown', 1, 0),
                ('exhausted', '2026-11-03T08:00:00+07:00', 'failed', 5, 0),
                ('sent', '2026-11-03T08:00:00+07:00', 'sent', 1, 0),
                ('retrying', '2026-11-03T08:00:00+07:00', 'failed', 4, 0),
            ])
        before = (hashlib.sha256(db.read_bytes()).hexdigest(), db.stat().st_mtime_ns)
        result = http.get('/v1/telegram/status', params={'from_day': '2026-11-02', 'to_day': '2026-11-03'})
        after = (hashlib.sha256(db.read_bytes()).hexdigest(), db.stat().st_mtime_ns)
        assert result.status_code == 200
        assert before == after
        body = result.json()
        assert body['delivery_review']['from_day'] == '2026-11-02'
        assert body['delivery_review']['to_day'] == '2026-11-03'
        assert body['uncertain_deliveries'] == 1
        assert [(item['event_id'], item['status']) for item in body['delivery_review']['items']] == [
            ('weekly', 'unknown'), ('exhausted', 'failed_exhausted'), ('weekly', 'skipped'),
        ]


def test_review_is_available_while_disconnected_and_does_not_create_db(tmp_path):
    http, db, context = client(tmp_path, connected=False)
    with context:
        body = http.get('/v1/telegram/status').json()
        assert body['connected'] is False
        assert body['delivery_review']['items'] == []
        assert body['delivery_review']['from_day'] == '2026-10-27'
        assert body['delivery_review']['to_day'] == '2026-11-03'
        assert not db.exists()


def test_review_limits_range_and_off_keeps_legacy_response(tmp_path):
    http, _, context = client(tmp_path)
    with context:
        assert http.get('/v1/telegram/status', params={'from_day': '2026-09-01', 'to_day': '2026-11-03'}).status_code == 422
        assert http.get('/v1/telegram/status', params={'from_day': '2026-11-04', 'to_day': '2026-11-03'}).status_code == 422
    http, _, context = client(tmp_path, enabled=False)
    with context:
        assert 'delivery_review' not in http.get('/v1/telegram/status').json()
