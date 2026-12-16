"""Two isolated worker processes must share the durable delivery claim."""

import multiprocessing
from datetime import datetime
from queue import Empty
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from app.skill_runtime.personal_calendar import telegram_calendar as tg


NOW = datetime(2026, 11, 3, 7, 45, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))


def _run_worker(db_path, ready, start, messages, ambiguous):
    def fake_api(_token, method, _data):
        messages.put(('send', method))
        if ambiguous:
            raise tg.TelegramFailure('Result unknown', ambiguous=True)
        return {}

    with patch.object(tg, 'DB_PATH', db_path), \
         patch.object(tg, 'is_connected', return_value=True), \
         patch.object(tg, 'credentials', return_value={'token': 'fake', 'chat_id': 123}), \
         patch.object(tg, 'api', side_effect=fake_api), \
         patch.object(tg.clock, 'time', return_value=1_000_000.0), \
         patch.object(tg.httpx, 'Client', side_effect=AssertionError('Network forbidden')):
        ready.put(True)
        if not start.wait(20):
            raise AssertionError('Workers did not start together')
        tg.tick(NOW)
        messages.put(('done', None))


@pytest.mark.parametrize('ambiguous,expected', [(False, 'sent'), (True, 'unknown')])
def test_two_processes_claim_once_and_send_once(tmp_path, ambiguous, expected):
    db_path = tmp_path / 'telegram-calendar.sqlite3'
    event = {'id': 'shared-event', 'title': 'Temporary event', 'day': '2026-11-03',
             'start': '08:00', 'end': '08:30', 'reminder_minutes': 15}
    with patch.object(tg, 'DB_PATH', db_path), patch.object(tg.private_graph, 'index_event'):
        tg.save_events([event])

    context = multiprocessing.get_context('spawn')
    ready, messages, start = context.Queue(), context.Queue(), context.Event()
    workers = [context.Process(target=_run_worker, args=(db_path, ready, start, messages, ambiguous))
               for _ in range(2)]
    try:
        for worker in workers:
            worker.start()
        for _ in workers:
            assert ready.get(timeout=30) is True
        start.set()
        for worker in workers:
            worker.join(timeout=30)
            assert worker.exitcode == 0
        received = []
        while sum(kind == 'done' for kind, _ in received) < 2:
            try:
                received.append(messages.get(timeout=5))
            except Empty:
                pytest.fail('Missing worker completion')
        assert received.count(('send', 'sendMessage')) == 1
        with patch.object(tg, 'DB_PATH', db_path):
            with tg.connection() as conn:
                rows = conn.execute('SELECT event_id, status, attempts FROM deliveries').fetchall()
        assert rows == [('shared-event', expected, 1)]
    finally:
        start.set()
        for worker in workers:
            if worker.is_alive():
                worker.terminate()
            worker.join(timeout=5)
