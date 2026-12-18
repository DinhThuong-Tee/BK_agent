import tempfile
import os
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import chat_store
from app.core.tasks import intents as task_intents
from app.skill_runtime.personal_calendar import telegram_calendar as tg
from app.skill_runtime.personal_calendar import telegram_routes as routes
from mcp_servers.services.study_profile import private_graph
from app.core.tasks.task_agent import TaskAgent, reply
from app.schemas import ChatRequest
from app.core.tasks.intent_schema import Intent


class TelegramCalendarTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.patches = [patch.object(tg, 'DB_PATH', root / 'calendar.sqlite3'),
                        patch.object(tg, 'TOKEN_FILE', root / 'token.bin'),
                        patch.object(tg, 'RECIPIENT_FILE', root / 'recipient.json'),
                        patch.dict(os.environ, {'TELEGRAM_BOT_TOKEN': '123456:' + 'a' * 35}),
                        patch.object(routes, 'pending', None),
                        patch.object(tg, 'last_error', ''),
                        patch.object(chat_store, 'DB_PATH', root / 'chat.sqlite3'),
                        patch.object(private_graph, 'DB_PATH', root / 'graph.sqlite3'),
                        patch('app.core.tasks.task_agent.DEFAULT_CALENDAR_PROVIDER', 'telegram')]
        for item in self.patches: item.start()
        self.config = {'token': '123456:' + 'a' * 35, 'username': 'bk_copilot_bot', 'chat_id': 1234}
        self.now = datetime.fromisoformat('2026-10-23T10:15:00+07:00')
        self.event = {'id': str(uuid4()), 'title': 'Họp với thầy', 'day': '2026-10-23', 'start': '10:30:00',
                      'end': '11:00:00', 'room': 'D9', 'reminder_minutes': 15, 'category': 'personal', 'status': 'tentative'}
        app = FastAPI(); app.include_router(routes.router)
        self.client = TestClient(app)
        self.session = uuid4()

    def tearDown(self):
        for item in reversed(self.patches): item.stop()
        self.temp.cleanup()

    def connect(self):
        tg.save_credentials(self.config)

    def ask(self, intent, text='Tạo lịch cá nhân', request_id=None):
        pending = chat_store.get_state(str(self.session)).get('pending')
        if intent.get('action') == 'confirm' and pending:
            self.last_draft_id = pending['id']
        draft_id = getattr(self, 'last_draft_id', None) if intent.get('action') == 'confirm' else None
        with patch.object(task_intents, 'extract', return_value=Intent.model_validate(intent)), patch('app.core.tasks.task_agent.now_local', return_value=self.now):
            return TaskAgent().handle(ChatRequest(question=text, session_id=self.session, request_id=request_id or uuid4(), draft_id=draft_id))

    def test_secure_pairing_only_accepts_exact_nonce_and_private_chat(self):
        with patch.object(tg, 'api', return_value={'username': 'bk_copilot_bot'}):
            response = self.client.post('/v1/telegram/setup', json={})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(self.config['token'], response.text)
        code = routes.pending['code']
        updates = [dict(update_id=1, message={'chat': {'id': 9999, 'type': 'private'}, 'text': '/start wrong'}),
                   dict(update_id=2, message={'chat': {'id': -100, 'type': 'group'}, 'text': '/start ' + code})]
        with patch.object(tg, 'api', return_value=updates):
            self.assertFalse(self.client.post('/v1/telegram/pair', json={}).json()['connected'])
        updates = [dict(update_id=3, message={'chat': {'id': 1234, 'type': 'private'}, 'text': '/start ' + code})]
        with patch.object(tg, 'api', return_value=updates):
            found = self.client.post('/v1/telegram/pair', json={}).json()
            self.assertFalse(found['connected'])
            self.assertEqual(found['user_id'], 1234)
            self.assertFalse(tg.RECIPIENT_FILE.exists())
        with patch.object(tg, 'api', return_value=[]):
            self.assertEqual(self.client.post('/v1/telegram/pair', json={'user_id': 9999}).status_code, 409)
            self.assertTrue(self.client.post('/v1/telegram/pair', json={'user_id': 1234}).json()['connected'])
        self.assertEqual(tg.credentials()['chat_id'], 1234)
        self.assertNotIn(self.config['token'], self.client.get('/v1/telegram/status').text)
        self.assertNotIn(self.config['token'], tg.RECIPIENT_FILE.read_text())

    def test_pair_expiry_and_cross_origin_guard(self):
        self.assertEqual(self.client.post('/v1/telegram/pair', json={}).status_code, 410)
        response = self.client.post('/v1/telegram/setup', json={}, headers={'Origin': 'https://evil.example'})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.post('/v1/telegram/setup', json={'token': 'bad'}).status_code, 422)

    def test_token_in_chat_never_reaches_model_or_history(self):
        with patch.object(task_intents, 'extract') as extract:
            result = TaskAgent().handle(ChatRequest(question=self.config['token'], session_id=self.session, request_id=uuid4()))
        extract.assert_not_called()
        self.assertEqual(result.actions[0]['type'], 'connect_telegram')
        self.assertFalse(chat_store.get_state(str(self.session))['history'])

    def test_class_reminder_uses_telegram_for_default_and_explicit_provider(self):
        self.connect()
        for provider in [None, 'telegram']:
            with self.subTest(provider=provider):
                self.session = uuid4()
                tg.DB_PATH = Path(self.temp.name) / (str(self.session) + '.sqlite3')
                private_graph.DB_PATH = Path(self.temp.name) / (str(self.session) + '-graph.sqlite3')
                intent = {'action': 'calendar_add', 'calendar_provider': provider, 'events': [
                    {'title': 'Đi học', 'day': '2026-10-24', 'start': '06:30', 'event_kind': 'class'}]}
                with patch('app.skill_runtime.connections.google_calendar.read_calendar') as read, patch('app.skill_runtime.connections.google_calendar.publish_chat_events') as publish:
                    result = self.ask(intent, 'Đi học lúc 6h30 ngày mai')
                    self.assertEqual(result.task_status, 'awaiting_confirmation')
                    self.assertIn('Telegram', result.answer)
                    self.assertNotIn('Google', result.answer)
                    result = self.ask({'action': 'confirm'}, 'Chốt lịch')
                    self.assertEqual(result.task_status, 'done')
                    self.assertEqual(len(tg.all_events()), 1)
                    self.assertEqual(tg.all_events()[0]['title'], 'Đi học')
                    read.assert_not_called()
                    publish.assert_not_called()

    def test_create_confirm_list_delete_without_google(self):
        self.connect()
        request_id = uuid4()
        with patch('app.skill_runtime.connections.google_calendar.publish_chat_events') as google:
            result = self.ask({'action': 'calendar_add', 'events': [{'title': 'Họp với thầy', 'day': '2026-10-23', 'start': '10:30'}]})
            self.assertEqual(result.task_status, 'awaiting_confirmation')
            self.assertFalse(tg.all_events())
            result = self.ask({'action': 'confirm'}, 'Chốt lịch', request_id=request_id)
            self.assertEqual(result.task_status, 'done')
            self.ask({'action': 'confirm'}, 'Chốt lịch', request_id=request_id)
            self.assertEqual(len(tg.all_events()), 1)
            result = self.ask({'action': 'calendar_list'}, 'Đọc lịch')
            self.assertIn('1. Họp với thầy', result.answer)
            result = self.ask({'action': 'calendar_delete', 'target_index': 1}, 'Xóa số 1')
            self.assertEqual(result.task_status, 'awaiting_confirmation')
            self.assertIn('hủy nhắc Telegram', result.answer)
            self.assertEqual(len(tg.all_events()), 1)
            result = self.ask({'action': 'confirm'}, 'Chốt')
            self.assertEqual(result.task_status, 'done')
            self.assertFalse(tg.all_events())
            self.assertFalse(private_graph.schedule())
            google.assert_not_called()

    def test_delete_not_on_this_computer_looks_on_google(self):
        # "xóa lịch đi làm trên máy và gg calendar" (2026-12-15): nothing saved here, so Google is searched; still a
        # draft, and 'chốt' deletes on Google, not in the local calendar.
        self.connect()
        from app.skill_runtime.connections import google_calendar
        token = Path(self.temp.name) / 'google-token.bin'
        token.write_bytes(b'x')
        remote = [{'id': 'g1', 'title': 'Đi làm', 'etag': 'v1', 'start': {'dateTime': '2026-10-24T08:00:00+07:00'},
                   'end': {'dateTime': '2026-10-24T08:30:00+07:00'}}]
        intent = {'action': 'calendar_delete', 'query': 'Đi làm', 'all_matches': True}
        with patch.object(google_calendar, 'has_session', return_value=True), \
                patch.object(google_calendar, 'TOKEN_FILE', token), \
                patch.object(google_calendar, 'read_calendar', return_value=remote), \
                patch.object(google_calendar, 'remove_calendar_events',
                             return_value=[{'id': 'g1', 'title': 'Đi làm', 'status': 'deleted'}]) as remove:
            result = self.ask(intent, 'xóa lịch đi làm trên máy và gg calendar')
            self.assertEqual(result.task_status, 'awaiting_confirmation')
            self.assertIn('khỏi Google Calendar', result.answer)
            remove.assert_not_called()
            result = self.ask({'action': 'confirm'}, 'Chốt')
            self.assertEqual(result.task_status, 'done')
            remove.assert_called_once()
            self.assertEqual([event['id'] for event in remove.call_args.args[0]], ['g1'])
            # Each deleted event with its date and time (owner, 2026-12-15: twenty «Đi làm» said nothing).
            self.assertIn('• Đi làm — 2026-10-24 08:00', result.answer)

    def test_one_delete_covers_this_computer_and_google(self):
        # Owner, 2026-12-15: one draft and one 'chốt' delete the local reminder and the Google-only events of the same
        # name; the Google copy of the local reminder is left to mirror_delete, not listed twice.
        self.connect()
        from app.skill_runtime.connections import google_calendar
        with patch.object(google_calendar, 'has_session', return_value=False):
            self.ask({'action': 'calendar_add', 'events': [{'title': 'Đi làm', 'day': '2026-10-24', 'start': '08:00'}]})
            self.assertEqual(self.ask({'action': 'confirm'}, 'Chốt lịch').task_status, 'done')
        local_id = tg.all_events()[0]['id']
        slot = {'start': {'dateTime': '2026-10-24T08:00:00+07:00'}, 'end': {'dateTime': '2026-10-24T08:30:00+07:00'}}
        remote = [{'id': 'copy', 'title': 'Đi làm', 'etag': 'v1', 'local_id': local_id, **slot},
                  {'id': 'g1', 'title': 'Đi làm', 'etag': 'v1', 'local_id': None, **slot}]
        intent = {'action': 'calendar_delete', 'query': 'Đi làm', 'all_matches': True}
        with patch.object(google_calendar, 'has_session', return_value=True), \
                patch.object(google_calendar, 'read_calendar', return_value=remote), \
                patch.object(google_calendar, 'remove_calendar_events',
                             return_value=[{'id': 'g1', 'title': 'Đi làm', 'status': 'deleted'}]) as remove:
            result = self.ask(intent, 'xóa lịch đi làm trên máy và gg calendar')
            self.assertEqual(result.task_status, 'awaiting_confirmation')
            self.assertIn('hủy nhắc Telegram', result.answer)
            self.assertIn('lịch chỉ có trên Google', result.answer)
            remove.assert_not_called()
            result = self.ask({'action': 'confirm'}, 'Chốt')
            self.assertEqual(result.task_status, 'done')
            self.assertFalse(tg.all_events())
            self.assertEqual([event['id'] for event in remove.call_args.args[0]], ['g1'])
            self.assertIn('Đã xóa trên Google Calendar: Đi làm — 2026-10-24 08:00.', result.answer)
            self.assertIn('Telegram tương ứng:\n• Đi làm — 2026-10-24 08:00', result.answer)

    def test_google_part_of_a_series_delete_is_one_target_per_series(self):
        from app.skill_runtime.connections import google_calendar
        slot = {'start': {'dateTime': '2026-10-24T08:00:00+07:00'}, 'end': {'dateTime': '2026-10-24T08:30:00+07:00'}}
        remote = [{'id': f's_{day}', 'title': 'Đi làm', 'etag': 'v1', 'recurring_event_id': 's', **slot} for day in (1, 2, 3)]
        remote.append({'id': 'other', 'title': 'Họp', 'etag': 'v1', **slot})
        with patch.object(google_calendar, 'has_session', return_value=True), \
                patch.object(google_calendar, 'read_calendar', return_value=remote):
            targets, note = TaskAgent().google_only_matches(self.now, self.now, 'Đi làm', [], series=True)
        self.assertEqual(note, '')
        self.assertEqual([(item['id'], item['etag'], item['series']) for item in targets], [('s', None, True)])
        with patch.object(google_calendar, 'has_session', return_value=True), \
                patch.object(google_calendar, 'read_calendar', side_effect=google_calendar.GoogleUnreachable('x')):
            self.assertIn('chỉ xóa trên máy', TaskAgent().google_only_matches(self.now, self.now, 'Đi làm', [])[1])

    def test_weekly_personal_calendar_ignores_generic_semantic_query(self):
        self.connect()
        self.now = datetime.fromisoformat('2026-11-03T07:00:00+07:00')
        created = self.ask({'action': 'calendar_add', 'events': [{
            'title': 'Đi làm', 'day': '2026-11-03', 'start': '08:00',
            'weekdays': [0, 1, 2, 3, 4], 'repeat_until': '2026-12-31',  # a new weekly series needs an end (CAL-03)
        }]})
        self.assertEqual(created.task_status, 'awaiting_confirmation')
        self.assertEqual(self.ask({'action': 'confirm'}, 'Chốt lịch').task_status, 'done')

        config = Mock(intent_api_key='test-only', intent_local_fast_path=False)
        semantic = Intent(action='calendar_list', query='cá nhân',
                          from_day='2026-11-02', to_day='2026-11-08')
        request = ChatRequest(question='Đọc lịch cá nhân của tôi tuần này',
                              session_id=self.session, request_id=uuid4())
        with patch.object(task_intents, 'settings', config), \
             patch.object(task_intents, 'semantic_extract', return_value=semantic), \
             patch('app.core.tasks.task_agent.now_local', return_value=self.now):
            result = TaskAgent().handle(request)
        self.assertEqual(result.answer.count('Đi làm'), 4)
        for day in ('2026-11-03', '2026-11-04', '2026-11-05', '2026-11-06'):
            self.assertIn(day, result.answer)

        named = Intent(action='calendar_list', query='không khớp',
                       from_day='2026-11-02', to_day='2026-11-08')
        request = ChatRequest(question='Đọc lịch không khớp tuần này',
                              session_id=self.session, request_id=uuid4())
        with patch.object(task_intents, 'settings', config), \
             patch.object(task_intents, 'semantic_extract', return_value=named), \
             patch('app.core.tasks.task_agent.now_local', return_value=self.now):
            result = TaskAgent().handle(request)
        self.assertNotIn('Đi làm', result.answer)
        self.assertIn('Không có lịch cá nhân phù hợp', result.answer)

    def test_unconnected_still_saves_and_offers_setup_then_resume(self):
        self.ask({'action': 'calendar_add', 'events': [{'title': 'Họp', 'day': '2026-10-23', 'start': '10:30'}]})
        result = self.ask({'action': 'confirm'}, 'Chốt lịch')
        self.assertEqual(result.task_status, 'setup_required')
        self.assertEqual(len(tg.all_events()), 1)
        self.connect()
        result = self.ask({'action': 'resume'}, 'Tiếp tục')
        self.assertEqual(result.task_status, 'done')
        self.assertEqual(len(tg.all_events()), 1)

    def test_reminder_is_due_once_and_durable_after_reload(self):
        self.connect(); tg.save_events([self.event])
        with patch.object(tg, 'api', return_value={}) as send:
            tg.tick(self.now - timedelta(seconds=1)); send.assert_not_called()
            tg.tick(self.now); tg.tick(self.now + timedelta(seconds=15))
            send.assert_called_once()
            self.assertEqual(send.call_args.args[1], 'sendMessage')
            self.assertIn('10:30', send.call_args.args[2]['text'])
            self.assertEqual(send.call_args.args[2]['chat_id'], 1234)
        with tg.connection() as conn:
            self.assertEqual(conn.execute('SELECT status FROM deliveries').fetchone()[0], 'sent')

    def test_a_class_reminder_names_the_floor_and_the_school_week(self):
        self.connect(); tg.save_events([{**self.event, 'room': 'D3-5-301', 'event_kind': 'class'}])
        with patch.object(tg, 'api', return_value={}) as send:
            tg.tick(self.now)
        text = send.call_args.args[2]['text']
        self.assertIn('(giờ Việt Nam), tuần 8 năm học 2026-2027', text)
        self.assertIn('Địa điểm: D3-5-301 (tầng 3)', text)

    def test_unknown_send_not_retried_and_definite_failure_retried(self):
        self.connect(); tg.save_events([self.event])
        with patch.object(tg, 'api', side_effect=tg.TelegramFailure('timeout', ambiguous=True)) as send:
            tg.tick(self.now); tg.tick(self.now)
            send.assert_called_once()
        with tg.connection() as conn:
            self.assertEqual(conn.execute('SELECT status FROM deliveries').fetchone()[0], 'unknown')
            conn.execute('DELETE FROM deliveries')
        with patch.object(tg, 'api', side_effect=tg.TelegramFailure('rejected')):
            tg.tick(self.now)
        with tg.connection() as conn: conn.execute('UPDATE deliveries SET retry_at=0')
        with patch.object(tg, 'api', return_value={}) as send:
            tg.tick(self.now); send.assert_called_once()

    def test_delete_cancels_reminder_and_disconnect_pauses(self):
        self.connect(); tg.save_events([self.event])
        self.client.post('/v1/telegram/disconnect', json={})
        with patch.object(tg, 'api') as send:
            tg.tick(self.now); send.assert_not_called()
        self.connect()
        matches = tg.read_calendar(self.now, self.now + timedelta(days=1))
        tg.delete_events(matches)
        with patch.object(tg, 'api') as send:
            tg.tick(self.now); send.assert_not_called()

    def test_delete_single_occurrence_preserves_next_week(self):
        self.connect()
        self.event['recurrence'] = ['RRULE:FREQ=WEEKLY;BYDAY=FR']
        tg.save_events([self.event])
        matches = tg.read_calendar(self.now, self.now + timedelta(days=8))
        self.assertEqual(len(matches), 2)
        tg.delete_events([matches[0]])
        matches = tg.read_calendar(self.now, self.now + timedelta(days=8))
        self.assertEqual(len(matches), 1)
        self.assertTrue(matches[0]['start']['dateTime'].startswith('2026-10-30'))
        with patch.object(tg, 'api') as send:
            tg.tick(self.now); send.assert_not_called()
            tg.tick(self.now + timedelta(days=7)); send.assert_called_once()

    def test_worker_skips_past_events_but_catches_up_upcoming(self):
        self.connect(); tg.save_events([self.event])
        with patch.object(tg, 'api', return_value={}) as send:
            tg.tick(self.now + timedelta(minutes=21)); send.assert_not_called()
            tg.tick(self.now + timedelta(minutes=5)); send.assert_called_once()

    def test_test_button_only_sends_to_paired_chat(self):
        self.connect()
        with patch.object(tg, 'api', return_value={}) as send:
            response = self.client.post('/v1/telegram/test', json={})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(send.call_args.args[2]['chat_id'], 1234)

    def test_http_errors_never_expose_bot_token_and_429_preserves_retry(self):
        import httpx
        with patch.object(tg.httpx, 'Client') as client:
            post = client.return_value.__enter__.return_value.post
            post.side_effect = httpx.ReadTimeout('secret URL ' + self.config['token'])
            with self.assertRaises(tg.TelegramFailure) as caught:
                tg.api(self.config['token'], 'sendMessage', {})
            self.assertTrue(caught.exception.ambiguous)
            self.assertNotIn(self.config['token'], str(caught.exception))
            post.side_effect = None
            post.return_value.status_code = 429
            post.return_value.json.return_value = {'ok': False, 'error_code': 429, 'parameters': {'retry_after': 120}}
            with self.assertRaises(tg.TelegramFailure) as caught:
                tg.api(self.config['token'], 'sendMessage', {})
            self.assertFalse(caught.exception.ambiguous)
            self.assertEqual(caught.exception.retry_after, 120)

    def test_explicit_google_provider_still_uses_google(self):
        with patch('app.skill_runtime.connections.google_calendar.read_calendar', return_value=[]) as read, patch('app.skill_runtime.connections.google_calendar.TOKEN_FILE') as token:
            token.is_file.return_value = True
            result = self.ask({'action': 'calendar_list', 'calendar_provider': 'google'}, 'Đọc lịch Google')
        read.assert_called_once()
        self.assertIn('Google Calendar', result.answer)

    def test_missing_fixed_token_never_asks_end_user_to_supply_token(self):
        with patch.dict(os.environ, {'TELEGRAM_BOT_TOKEN': ''}), patch.object(tg, 'api') as api:
            response = self.client.post('/v1/telegram/setup', json={})
            self.assertEqual(response.status_code, 503)
            self.assertIn('TELEGRAM_BOT_TOKEN', response.json()['detail'])
            self.assertFalse(self.client.get('/v1/telegram/status').json()['configured'])
            api.assert_not_called()

    def test_disconnect_keeps_fixed_token_but_removes_recipient(self):
        self.connect()
        self.client.post('/v1/telegram/disconnect', json={})
        self.assertFalse(tg.RECIPIENT_FILE.exists())
        self.assertEqual(tg.bot_token(), self.config['token'])
        status = self.client.get('/v1/telegram/status').json()
        self.assertTrue(status['configured'])
        self.assertFalse(status['connected'])
        self.assertFalse(tg.is_connected())

    def test_changing_bot_requires_pairing_recipient_again(self):
        self.connect()
        with patch.dict(os.environ, {'TELEGRAM_BOT_TOKEN': '987654:' + 'b' * 35}):
            self.assertFalse(tg.is_connected())

    def test_first_use_requests_id_and_start_of_named_bot(self):
        self.ask({'action': 'calendar_add', 'events': [{'title': 'Họp', 'day': '2026-10-23', 'start': '10:30'}]})
        result = self.ask({'action': 'confirm'}, 'Chốt lịch')
        for text in ['BK copilot', '@bk_copilot_bot', 'Start', 'User ID']:
            self.assertIn(text, result.answer)
        self.assertTrue(chat_store.get_state(str(self.session))['awaiting_telegram_id'])

    def test_user_can_provide_id_in_chat_and_resume_saved_calendar(self):
        import time
        self.ask({'action': 'calendar_add', 'events': [{'title': 'Họp', 'day': '2026-10-23', 'start': '10:30'}]})
        self.ask({'action': 'confirm'}, 'Chốt lịch')
        routes.pending = {**self.config, 'code': 'test-nonce', 'expires': time.monotonic() + 600, 'offset': 0, 'verified_chat_id': 1234}
        request = ChatRequest(question='ID: 1234', session_id=self.session, request_id=uuid4())
        with patch.object(tg, 'api', return_value=[]) as api, patch('app.core.tasks.task_agent.now_local', return_value=self.now):
            result = TaskAgent().handle(request)
            repeated = TaskAgent().handle(request)
        self.assertEqual(result.task_status, 'done')
        self.assertEqual(repeated, result)
        self.assertEqual(api.call_count, 1)
        self.assertTrue(tg.is_connected())
        self.assertFalse(chat_store.get_state(str(self.session)).get('awaiting_telegram_id'))
        self.assertEqual(len(tg.all_events()), 1)

    def test_setup_rejects_token_for_different_bot(self):
        with patch.object(tg, 'api', return_value={'username': 'some_other_bot'}):
            response = self.client.post('/v1/telegram/setup', json={})
        self.assertEqual(response.status_code, 409)
        self.assertIn('@bk_copilot_bot', response.json()['detail'])

    def test_getting_link_again_keeps_same_start_code(self):
        with patch.object(tg, 'api', return_value={'username': 'bk_copilot_bot'}) as api:
            first = self.client.post('/v1/telegram/setup', json={}).json()
            second = self.client.post('/v1/telegram/setup', json={}).json()
        self.assertEqual(first['url'], second['url'])
        self.assertEqual(first['start_command'], second['start_command'])
        self.assertTrue(second['reused'])
        api.assert_called_once()

    def test_plain_start_and_old_code_get_specific_help(self):
        with patch.object(tg, 'api', return_value={'username': 'bk_copilot_bot'}):
            self.client.post('/v1/telegram/setup', json={})
        for text, expected in [('/start', 'chưa có mã kết nối'), ('/start old-code', 'liên kết khác')]:
            with self.subTest(text=text), patch.object(tg, 'api', return_value=[{'update_id': 1, 'message': {'chat': {'id': 1234, 'type': 'private'}, 'text': text}}]):
                response = self.client.post('/v1/telegram/pair', json={'user_id': 1234}).json()
            self.assertFalse(response['connected'])
            self.assertIn(expected, response['message'])
            self.assertFalse(tg.is_connected())

    def test_start_found_after_first_page_and_with_bot_command_suffix(self):
        with patch.object(tg, 'api', return_value={'username': 'bk_copilot_bot'}):
            self.client.post('/v1/telegram/setup', json={})
        old = [{'update_id': index, 'message': {'chat': {'id': 9999, 'type': 'private'}, 'text': 'hello'}} for index in range(100)]
        fresh = [{'update_id': 101, 'message': {'chat': {'id': 1234, 'type': 'private'}, 'text': '/start@bk_copilot_bot   ' + routes.pending['code']}}]
        with patch.object(tg, 'api', side_effect=[old, fresh]) as api:
            response = self.client.post('/v1/telegram/pair', json={'user_id': 1234}).json()
        self.assertTrue(response['connected'])
        self.assertEqual(api.call_count, 2)
        self.assertEqual(api.call_args_list[1].args[2]['offset'], 100)

    def test_updated_reminder_zero_only_sends_at_start(self):
        self.connect(); tg.save_events([self.event])
        self.event['reminder_minutes'] = 0
        tg.save_events([self.event], update=True)
        with patch.object(tg, 'api', return_value={}) as send:
            tg.tick(self.now); send.assert_not_called()
            tg.tick(self.now + timedelta(minutes=15)); send.assert_called_once()
            tg.tick(self.now + timedelta(minutes=15, seconds=15)); send.assert_called_once()

    def test_moved_event_does_not_send_at_old_time(self):
        self.connect(); tg.save_events([self.event])
        self.event.update(start='11:30:00', end='12:00:00')
        tg.save_events([self.event], update=True)
        with patch.object(tg, 'api', return_value={}) as send:
            tg.tick(self.now); send.assert_not_called()
            tg.tick(self.now + timedelta(hours=1)); send.assert_called_once()


if __name__ == '__main__':
    unittest.main()


class MissedReminderNoticeTests(unittest.TestCase):
    """skill_specs 7.3 E6/E8: a missed reminder and a Telegram error are told once under the next chat answer."""

    setUp = TelegramCalendarTests.setUp
    tearDown = TelegramCalendarTests.tearDown
    connect = TelegramCalendarTests.connect

    def notices(self, state, now):
        with patch('app.skill_runtime.personal_calendar.calendar_turns.now_local', return_value=now):
            return TaskAgent().turn_notices(state)

    def test_a_reminder_missed_while_the_app_was_off_is_told_once(self):
        tg.save_events([self.event])
        later = datetime.fromisoformat('2026-10-23T12:00:00+07:00')
        first = self.notices({}, later)
        self.assertEqual(len(first), 1)
        self.assertIn('Họp với thầy: 10:30 23/10', first[0])
        self.assertIn('app tắt', first[0])
        self.assertEqual(self.notices({}, later), [])  # another chat is not told again

    def test_the_google_offer_is_only_for_reminders_still_ahead(self):
        tg.save_events([self.event])
        later = datetime.fromisoformat('2026-10-23T12:00:00+07:00')
        offer = 'đưa tất cả lịch cũ lên Google'
        with patch('app.skill_runtime.connections.google_calendar.has_session', return_value=True):
            [note] = self.notices({}, later)
            self.assertNotIn(offer, note)  # the missed reminder is past: nothing left to put on Google
            tg.save_events([{**self.event, 'id': str(uuid4()), 'day': '2026-10-30'}])
            with patch.object(tg, 'missed_for_chat', return_value=[{'title': 'Họp với thầy', 'status': 'skipped',
                                                                       'occurrence': '2026-10-23T10:30:00+07:00'}]):
                [note] = self.notices({}, later)
        self.assertIn(offer, note)

    def test_a_sent_reminder_is_not_told(self):
        tg.save_events([self.event])
        self.connect()
        with patch.object(tg, 'api', return_value={}):
            tg.tick(self.now)
        self.assertEqual(self.notices({}, datetime.fromisoformat('2026-10-23T12:00:00+07:00')), [])

    def test_a_telegram_error_is_told_again_only_when_it_changes(self):
        state = {}
        with patch.object(tg, 'last_error', 'Telegram từ chối yêu cầu.'):
            self.assertEqual(len(self.notices(state, self.now)), 1)
            self.assertEqual(self.notices(state, self.now), [])
        self.assertEqual(self.notices(state, self.now), [])
        self.assertNotIn('telegram_error_told', state)

    def test_the_notice_goes_under_the_answer_and_a_failing_hook_costs_nothing(self):
        tg.save_events([self.event])
        later = datetime.fromisoformat('2026-10-23T12:00:00+07:00')
        request = ChatRequest(question='x', session_id=self.session, request_id=uuid4())
        with patch('app.skill_runtime.personal_calendar.calendar_turns.now_local', return_value=later):
            result = TaskAgent().add_turn_notices(request, reply('Câu trả lời.'))
        self.assertTrue(result.answer.startswith('Câu trả lời.\n\n⚠️'))
        with patch.object(tg, 'missed_for_chat', side_effect=RuntimeError('db')):
            self.assertEqual(TaskAgent().add_turn_notices(request, reply('Ổn.')).answer, 'Ổn.')


class GoogleDraftToTelegramTests(unittest.TestCase):
    """skill_specs 7.3 E3: when Google needs signing in, the same reminder can go to Telegram instead."""
    setUp = TelegramCalendarTests.setUp
    tearDown = TelegramCalendarTests.tearDown
    ask = TelegramCalendarTests.ask

    def test_nhac_qua_telegram_turns_the_google_draft_into_a_telegram_preview(self):
        event = {'title': 'Họp với thầy', 'day': '2026-10-23', 'start': '10:30', 'end': '11:00', 'reminder_minutes': 15}
        with patch('app.skill_runtime.connections.google_calendar.has_session', return_value=False):
            preview = self.ask({'action': 'calendar_add', 'calendar_provider': 'google', 'events': [event]},
                               'thêm họp với thầy vào Google Calendar')
            self.assertEqual(preview.task_status, 'awaiting_confirmation')
            asked = self.ask({'action': 'confirm'}, 'chốt')
            self.assertIn('nhắc qua Telegram', asked.answer)
            moved = self.ask({'action': 'clarify', 'clarification': '?'}, 'nhắc qua Telegram')
        self.assertEqual(moved.task_status, 'awaiting_confirmation')
        self.assertIn('nhắc qua Telegram', moved.answer)
        self.assertNotIn('Google', moved.answer.split('\n')[-1])
        state = chat_store.get_state(str(self.session))
        self.assertEqual(state['pending']['intent']['calendar_provider'], 'telegram')


class MirrorOldRemindersTests(unittest.TestCase):
    """Reminders saved before Google was connected can be put on Google: preview, then 'chốt'."""
    setUp = TelegramCalendarTests.setUp
    tearDown = TelegramCalendarTests.tearDown
    connect = TelegramCalendarTests.connect
    ask = TelegramCalendarTests.ask

    def test_listed_reminder_goes_to_google_after_chot(self):
        from app.skill_runtime.connections import google_calendar
        self.connect()
        tg.save_events([self.event])
        self.ask({'action': 'calendar_list'}, 'Xem lịch')
        with patch.object(google_calendar, 'has_session', return_value=True), \
                patch('app.skill_runtime.personal_calendar.google_mirror.now_local', return_value=self.now):
            preview = self.ask({'action': 'clarify', 'clarification': '?'}, 'Đưa lịch số 1 lên Google')
            self.assertEqual(preview.task_status, 'awaiting_confirmation', preview.answer)
            self.assertIn('Sẽ thêm 1 lịch vào Google Calendar', preview.answer)
            self.assertNotIn('google_copy', tg.all_events()[0])
            created = [{'id': self.event['id'], 'title': self.event['title'], 'status': 'created', 'etag': '"v1"'}]
            with patch.object(google_calendar, 'publish_chat_events', return_value=created) as publish:
                done = self.ask({'action': 'confirm'}, 'chốt')
        self.assertEqual(done.task_status, 'done', done.answer)
        publish.assert_called_once()
        [saved] = tg.all_events()
        self.assertTrue(saved['google_copy'])
        self.assertEqual(saved['google_etag'], '"v1"')

    def test_a_late_chot_sends_nothing(self):
        from app.skill_runtime.connections import google_calendar
        self.connect()
        tg.save_events([self.event])
        with patch.object(google_calendar, 'has_session', return_value=True), \
                patch('app.skill_runtime.personal_calendar.google_mirror.now_local', return_value=self.now):
            self.ask({'action': 'clarify', 'clarification': '?'}, 'Đưa tất cả lịch cũ lên Google')
        self.now += timedelta(minutes=30)  # the card's draft expires like every draft
        with patch.object(google_calendar, 'has_session', return_value=True), \
                patch.object(google_calendar, 'publish_chat_events') as publish:
            late = self.ask({'action': 'confirm'}, 'chốt')
        publish.assert_not_called()
        self.assertIn('hết hạn', late.answer)

    def test_the_request_is_a_card_and_a_typed_ok_sends_nothing(self):
        """The typed request is a calendar_mirror draft with the «Cho phép một lần» card; a typed "ok" does not
        send it (skills review 2026-12-08: "ok" within 15 minutes used to)."""
        from app.skill_runtime.connections import google_calendar
        self.connect()
        tg.save_events([self.event])
        with patch.object(google_calendar, 'has_session', return_value=True), \
                patch('app.skill_runtime.personal_calendar.google_mirror.now_local', return_value=self.now):
            preview = self.ask({'action': 'clarify', 'clarification': '?'}, 'Đưa tất cả lịch cũ lên Google')
            self.assertEqual(preview.task_status, 'awaiting_confirmation', preview.answer)
            self.assertTrue(any(action.get('type') == 'confirm_draft' for action in preview.actions), preview.actions)
            self.assertEqual(chat_store.get_state(str(self.session))['pending']['intent']['action'], 'calendar_mirror')
            with patch.object(google_calendar, 'publish_chat_events') as publish:
                self.ask({'action': 'clarify', 'clarification': '?'}, 'ok')
        publish.assert_not_called()
        self.assertNotIn('google_copy', tg.all_events()[0])


class BothChannelsAcrossFollowUpsTests(unittest.TestCase):
    """'nhắc tôi 10r nghe nhạc' refused as past, then sent again: the follow-up still goes to Google too."""
    setUp = TelegramCalendarTests.setUp
    tearDown = TelegramCalendarTests.tearDown
    connect = TelegramCalendarTests.connect
    ask = TelegramCalendarTests.ask

    def test_a_follow_up_after_a_refused_time_keeps_google(self):
        from app.skill_runtime.connections import google_calendar
        self.connect()
        past = {'title': 'Nghe nhạc', 'day': '2026-10-23', 'start': '10:00', 'reminder_minutes': 0}
        with patch.object(google_calendar, 'has_session', return_value=True):
            refused = self.ask({'action': 'calendar_add', 'events': [past]}, 'nhắc tôi 10r nghe nhạc')
            self.assertEqual(refused.task_status, 'needs_information', refused.answer)
            for continuation in (True, None):
                with self.subTest(continuation=continuation):
                    preview = self.ask({'action': 'calendar_add', 'continuation': continuation,
                                        'events': [{**past, 'start': '10:30'}]}, 'nhắc tôi 10 rưỡi nghe nhạc')
                    self.assertEqual(preview.task_status, 'awaiting_confirmation', preview.answer)
                    self.assertIn('thêm vào Google Calendar', preview.answer)
                    self.ask({'action': 'cancel'}, 'hủy')
                    self.ask({'action': 'calendar_add', 'events': [past]}, 'nhắc tôi 10r nghe nhạc')


class CreateAnywayTests(unittest.TestCase):
    """'Lịch bị trùng' then 'tạo thêm' / 'vẫn tạo': the overlapping reminder is created, the overlap named."""
    setUp = TelegramCalendarTests.setUp
    tearDown = TelegramCalendarTests.tearDown
    connect = TelegramCalendarTests.connect
    ask = TelegramCalendarTests.ask

    def test_overlap_is_offered_and_tao_them_creates_it(self):
        self.connect()
        tg.save_events([self.event])  # Họp với thầy 10:30–11:00
        overlapping = {'title': 'Nghe nhạc', 'day': '2026-10-23', 'start': '10:45', 'reminder_minutes': 0}
        blocked = self.ask({'action': 'calendar_add', 'events': [overlapping]}, 'nhắc tôi 10h45 nghe nhạc')
        self.assertEqual(blocked.task_status, 'needs_information')
        self.assertIn('“vẫn tạo”', blocked.answer)
        preview = self.ask({'action': 'clarify', 'clarification': 'Bạn muốn giữ hay tạo thêm?'}, 'tạo thêm')
        self.assertEqual(preview.task_status, 'awaiting_confirmation', preview.answer)
        self.assertIn('vẫn tạo theo yêu cầu của bạn', preview.answer)
        done = self.ask({'action': 'confirm'}, 'chốt lịch')
        self.assertEqual(done.task_status, 'done', done.answer)
        self.assertEqual(sorted(event['title'] for event in tg.all_events()), ['Họp với thầy', 'Nghe nhạc'])

    def test_without_saying_so_the_overlap_still_stops(self):
        self.connect()
        tg.save_events([self.event])
        overlapping = {'title': 'Nghe nhạc', 'day': '2026-10-23', 'start': '10:45', 'reminder_minutes': 0}
        self.ask({'action': 'calendar_add', 'events': [overlapping]}, 'nhắc tôi 10h45 nghe nhạc')
        again = self.ask({'action': 'calendar_add', 'continuation': True, 'events': [overlapping]}, 'nhắc tôi 10h45 nghe nhạc')
        self.assertEqual(again.task_status, 'needs_information')
        self.assertEqual(len(tg.all_events()), 1)


def test_the_floor_comes_from_the_room_number():
    """As mcp_servers/services/wayfinding/places.floor_of counts it: floor 1 is the ground floor; no number, no floor."""
    assert [tg._floor(room) for room in ("D9-105", "TC-208", "D3-5-301", "D3-5 1004", "B1-302A")] == [1, 2, 3, 10, 3]
    assert [tg._floor(room) for room in ("Online", "Sân Mỹ Đình", "phòng họp CLB", "", None)] == [None] * 5
    text = tg.reminder_text({"title": "Họp CLB", "room": "Online"},
                            datetime.fromisoformat("2026-12-15T19:00:00+07:00"))
    assert text == "⏰ Họp CLB\nBắt đầu: 19:00 · 15/12/2026 (giờ Việt Nam)\nĐịa điểm: Online"   # not a class: no week
