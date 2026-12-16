"""Deterministic Telegram worker checks; all I/O is isolated or mocked."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import httpx

from app.skill_runtime.personal_calendar import telegram_calendar as tg


class TelegramWorkerEval(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.clock = datetime(2026, 11, 3, 7, 45, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))
        self.epoch = 1_000_000.0
        self.event = {
            'id': 'isolated-event', 'title': 'Đi làm', 'day': '2026-11-03',
            'start': '08:00', 'end': '08:30', 'reminder_minutes': 15,
        }
        patches = [
            patch.object(tg, 'DB_PATH', Path(self.tmp.name) / 'worker-test.db'),
            patch.object(tg, 'is_connected', return_value=True),
            patch.object(tg, 'credentials', return_value={'token': 'fake', 'chat_id': 123}),
            patch.object(tg.private_graph, 'index_event'),
            patch.object(tg.clock, 'time', side_effect=lambda: self.epoch),
            # Fail closed if a test forgets to mock the Telegram HTTP client.
            patch.object(tg.httpx, 'Client', side_effect=AssertionError('No network allowed')),
        ]
        for mock_patch in patches:
            mock_patch.start()
            self.addCleanup(mock_patch.stop)
        tg.save_events([self.event])

    def delivery(self):
        with tg.connection() as conn:
            return conn.execute('SELECT status, attempts, retry_at FROM deliveries').fetchone()

    def test_before_due_does_not_send(self):
        with patch.object(tg, 'api') as send:
            tg.tick(self.clock - timedelta(seconds=1))
            send.assert_not_called()
        self.assertIsNone(self.delivery())

    def test_exact_due_sends_once(self):
        with patch.object(tg, 'api', return_value={}) as send:
            tg.tick(self.clock)
            send.assert_called_once()
            self.assertIn('08:00', send.call_args.args[2]['text'])
        self.assertEqual(self.delivery()[:2], ('sent', 1))

    def test_multiple_ticks_do_not_duplicate(self):
        with patch.object(tg, 'api', return_value={}) as send:
            for seconds in (0, 15, 30, 60):
                tg.tick(self.clock + timedelta(seconds=seconds))
            send.assert_called_once()

    def test_catch_up_before_event_starts(self):
        with patch.object(tg, 'api', return_value={}) as send:
            tg.tick(self.clock + timedelta(minutes=14))
            send.assert_called_once()

    def test_catch_up_at_five_minutes_after_start(self):
        with patch.object(tg, 'api', return_value={}) as send:
            tg.tick(self.clock + timedelta(minutes=20))
            send.assert_called_once()

    def test_skip_more_than_five_minutes_after_start(self):
        with patch.object(tg, 'api') as send:
            tg.tick(self.clock + timedelta(minutes=20, seconds=1))
            send.assert_not_called()
        self.assertIsNone(self.delivery())

    def test_sent_is_not_repeated_after_worker_restart(self):
        with patch.object(tg, 'api', return_value={}) as send:
            tg.tick(self.clock)
            with patch.object(tg, 'worker', None), patch.object(tg, 'worker_stop', Mock()), patch.object(tg.threading, 'Thread'):
                tg.start_worker()
            tg.tick(self.clock + timedelta(seconds=30))
            send.assert_called_once()
        self.assertEqual(self.delivery()[0], 'sent')

    def test_inflight_on_restart_becomes_unknown_and_is_not_resent(self):
        occurrence = datetime(2026, 11, 3, 8, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh')).isoformat()
        with tg.connection() as conn:
            conn.execute('INSERT INTO deliveries VALUES (?, ?, ?, ?, ?)',
                         (self.event['id'], occurrence, 'sending', 1, 0))
        with patch.object(tg, 'worker', None), patch.object(tg, 'worker_stop', Mock()), patch.object(tg.threading, 'Thread'):
            tg.start_worker()
        with patch.object(tg, 'api') as send:
            tg.tick(self.clock + timedelta(seconds=30))
            send.assert_not_called()
        self.assertEqual(self.delivery()[0], 'unknown')

    def test_definite_failure_waits_until_retry_at(self):
        with patch.object(tg, 'api', side_effect=tg.TelegramFailure('rejected', retry_after=120)):
            tg.tick(self.clock)
        self.assertEqual(self.delivery(), ('failed', 1, self.epoch + 120))
        with patch.object(tg, 'api', return_value={}) as send:
            self.epoch += 119
            tg.tick(self.clock + timedelta(seconds=119))
            send.assert_not_called()
            self.epoch += 1
            tg.tick(self.clock + timedelta(seconds=120))
            send.assert_called_once()
        self.assertEqual(self.delivery()[:2], ('sent', 2))

    def test_read_timeout_is_unknown_and_never_auto_retried(self):
        with patch.object(tg.httpx, 'Client') as client:
            post = client.return_value.__enter__.return_value.post
            post.side_effect = httpx.ReadTimeout('offline')
            tg.tick(self.clock)
            self.epoch += 120
            tg.tick(self.clock + timedelta(seconds=120))
            post.assert_called_once()
        self.assertEqual(self.delivery()[0], 'unknown')

    def test_connect_error_retries_after_network_recovers(self):
        with patch.object(tg.httpx, 'Client') as client:
            post = client.return_value.__enter__.return_value.post
            ok = Mock(status_code=200)
            ok.json.return_value = {'ok': True, 'result': {}}
            post.side_effect = [httpx.ConnectError('offline'), ok]
            tg.tick(self.clock)
            self.assertEqual(self.delivery()[0], 'failed')
            self.epoch += 60
            tg.tick(self.clock + timedelta(seconds=60))
            self.assertEqual(post.call_count, 2)
        self.assertEqual(self.delivery()[:2], ('sent', 2))

    def test_connect_timeout_is_safe_to_retry_and_hides_token(self):
        with patch.object(tg.httpx, 'Client') as client:
            post = client.return_value.__enter__.return_value.post
            post.side_effect = httpx.ConnectTimeout('secret-token')
            with self.assertRaises(tg.TelegramFailure) as caught:
                tg.api('secret-token', 'sendMessage', {})
        self.assertFalse(caught.exception.ambiguous)
        self.assertNotIn('secret-token', str(caught.exception))

    def test_http_429_obeys_server_retry_delay(self):
        with patch.object(tg.httpx, 'Client') as client:
            post = client.return_value.__enter__.return_value.post
            limited, ok = Mock(status_code=429), Mock(status_code=200)
            limited.json.return_value = {'ok': False, 'error_code': 429, 'parameters': {'retry_after': 120}}
            ok.json.return_value = {'ok': True, 'result': {}}
            post.side_effect = [limited, ok]
            tg.tick(self.clock)
            self.epoch += 119
            tg.tick(self.clock + timedelta(seconds=119))
            self.assertEqual(post.call_count, 1)
            self.epoch += 1
            tg.tick(self.clock + timedelta(seconds=120))
            self.assertEqual(post.call_count, 2)
        self.assertEqual(self.delivery()[:2], ('sent', 2))

    def test_recurring_reminders_are_once_per_occurrence(self):
        self.event['recurrence'] = ['RRULE:FREQ=WEEKLY;BYDAY=TU,WE']
        tg.save_events([self.event], update=True)
        with patch.object(tg, 'api', return_value={}) as send:
            tg.tick(self.clock)
            tg.tick(self.clock + timedelta(seconds=15))
            tg.tick(self.clock + timedelta(days=1))
            tg.tick(self.clock + timedelta(days=1, seconds=15))
            self.assertEqual(send.call_count, 2)
        with tg.connection() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM deliveries').fetchone()[0], 2)


if __name__ == '__main__':
    unittest.main()
