"""Acknowledgements only hide review items; existing delivery history stays intact."""

from datetime import timedelta
from unittest.mock import patch

from app.skill_runtime.personal_calendar import telegram_calendar as tg
from tests.personal_calendar.test_telegram_delivery_visibility import NOW, client, event


OCCURRENCE = '2026-11-03T08:00:00+07:00'


def acknowledge(http, event_id, occurrence=OCCURRENCE):
    return http.post('/v1/telegram/delivery-review/acknowledgements',
                     json={'event_id': event_id, 'occurrence': occurrence})


def test_acknowledge_all_three_review_states_without_changing_events_or_deliveries(tmp_path):
    http, _, context = client(tmp_path)
    with context:
        tg.save_events([event(name, '2026-11-03') for name in ('unknown', 'failed', 'skipped', 'sent')])
        with tg.connection() as conn:
            conn.executemany('INSERT INTO deliveries VALUES (?, ?, ?, ?, ?)', [
                ('unknown', OCCURRENCE, 'unknown', 1, 0),
                ('failed', OCCURRENCE, 'failed', 5, 0),
                ('sent', OCCURRENCE, 'sent', 1, 0),
            ])
        with tg.connection() as conn:
            before_events = conn.execute('SELECT * FROM events ORDER BY id').fetchall()
            before_deliveries = conn.execute('SELECT * FROM deliveries ORDER BY event_id').fetchall()
            assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='delivery_acknowledgements'").fetchone()
        with patch.object(tg, 'tick', side_effect=AssertionError('POST must not run worker')):
            assert [acknowledge(http, name).status_code for name in ('unknown', 'failed', 'skipped')] == [200] * 3
        review = http.get('/v1/telegram/status').json()['delivery_review']['items']
        assert review == []
        with tg.connection() as conn:
            assert conn.execute('SELECT * FROM events ORDER BY id').fetchall() == before_events
            assert conn.execute('SELECT * FROM deliveries ORDER BY event_id').fetchall() == before_deliveries
            assert conn.execute('SELECT event_id FROM delivery_acknowledgements ORDER BY event_id').fetchall() == [
                ('failed',), ('skipped',), ('unknown',),
            ]
            assert conn.execute("SELECT status FROM deliveries WHERE event_id='sent'").fetchone() == ('sent',)


def test_acknowledgement_is_idempotent_and_recurring_occurrences_are_independent(tmp_path):
    http, _, context = client(tmp_path)
    monday = '2026-11-02T08:00:00+07:00'
    tuesday = OCCURRENCE
    with context:
        tg.save_events([event('weekly', '2026-11-02', recurrence=['RRULE:FREQ=WEEKLY;BYDAY=MO,TU'])])
        with tg.connection() as conn:
            conn.execute('INSERT INTO deliveries VALUES (?, ?, ?, ?, ?)', ('weekly', monday, 'unknown', 1, 0))
        first = acknowledge(http, 'weekly', monday)
        second = acknowledge(http, 'weekly', monday)
        assert first.status_code == second.status_code == 200
        assert first.json() == second.json()
        review = http.get('/v1/telegram/status', params={'from_day': '2026-11-02', 'to_day': '2026-11-03'}).json()
        assert [(item['event_id'], item['occurrence'], item['status']) for item in review['delivery_review']['items']] == [
            ('weekly', tuesday, 'skipped'),
        ]
        assert acknowledge(http, 'weekly', tuesday).status_code == 200
        assert http.get('/v1/telegram/status').json()['delivery_review']['items'] == []
        with tg.connection() as conn:
            assert conn.execute('SELECT COUNT(*) FROM delivery_acknowledgements').fetchone()[0] == 2
            assert conn.execute('SELECT status FROM deliveries WHERE event_id=? AND occurrence=?',
                                ('weekly', monday)).fetchone() == ('unknown',)
            assert conn.execute('SELECT 1 FROM deliveries WHERE event_id=? AND occurrence=?',
                                ('weekly', tuesday)).fetchone() is None


def test_post_rejects_sent_nonreview_occurrence_and_disabled_flag(tmp_path):
    http, _, context = client(tmp_path)
    with context:
        tg.save_events([event('sent', '2026-11-03'), event('failed-four', '2026-11-03')])
        with tg.connection() as conn:
            conn.executemany('INSERT INTO deliveries VALUES (?, ?, ?, ?, ?)', [
                ('sent', OCCURRENCE, 'sent', 1, 0),
                ('failed-four', OCCURRENCE, 'failed', 4, 0),
            ])
        assert acknowledge(http, 'sent').status_code == 404
        assert acknowledge(http, 'failed-four').status_code == 404
        assert acknowledge(http, 'missing').status_code == 404
        assert acknowledge(http, 'sent', '2026-11-03T09:00:00+07:00').status_code == 404
        assert acknowledge(http, 'sent', '2026-11-03T08:00:00').status_code == 422
        with tg.connection() as conn:
            assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='delivery_acknowledgements'").fetchone()
    off_path = tmp_path / 'off'
    off_path.mkdir()
    http, _, context = client(off_path, enabled=False)
    with context:
        assert acknowledge(http, 'missing').status_code == 404


def test_post_does_not_create_calendar_database_when_none_exists(tmp_path):
    http, db, context = client(tmp_path)
    with context:
        assert acknowledge(http, 'missing').status_code == 404
        assert not db.exists()


def test_acknowledgement_does_not_change_tick_or_send_again(tmp_path):
    http, _, context = client(tmp_path)
    with context:
        tg.save_events([event('unknown', '2026-11-03')])
        with tg.connection() as conn:
            conn.execute('INSERT INTO deliveries VALUES (?, ?, ?, ?, ?)',
                         ('unknown', OCCURRENCE, 'unknown', 1, 0))
        due = NOW - timedelta(hours=1, minutes=15)
        with patch.object(tg, 'is_connected', return_value=True), \
             patch.object(tg, 'credentials', return_value={'token': 'fake', 'chat_id': 7}), \
             patch.object(tg, 'api', side_effect=AssertionError('No Telegram sends')):
            tg.tick(due)
            assert acknowledge(http, 'unknown').status_code == 200
            tg.tick(due)
        with tg.connection() as conn:
            assert conn.execute('SELECT status, attempts FROM deliveries').fetchall() == [('unknown', 1)]
