import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import chat_store
from app.skill_runtime.personal_calendar import calendar_store as tg
from mcp_servers.services.study_profile import private_graph
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest
from app.core.tasks.intent_schema import Intent
from tests.agent.fake_writer import intent_is
from tests.agent.fake_writer import deciding


class CalendarStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.patches = [patch.object(tg, 'DB_PATH', root / 'calendar.sqlite3'),
                        patch.object(chat_store, 'DB_PATH', root / 'chat.sqlite3'),
                        patch.object(private_graph, 'DB_PATH', root / 'graph.sqlite3'),
                        patch('app.core.tasks.task_agent.DEFAULT_CALENDAR_PROVIDER', 'local')]
        for item in self.patches: item.start()
        self.now = datetime.fromisoformat('2026-10-23T10:15:00+07:00')
        self.event = {'id': str(uuid4()), 'title': 'Họp với thầy', 'day': '2026-10-23', 'start': '10:30:00',
                      'end': '11:00:00', 'room': 'D9', 'reminder_minutes': 15, 'category': 'personal', 'status': 'tentative'}
        self.session = uuid4()

    def tearDown(self):
        for item in reversed(self.patches): item.stop()
        self.temp.cleanup()

    def ask(self, intent, text='Tạo lịch cá nhân', request_id=None):
        pending = chat_store.get_state(str(self.session)).get('pending')
        if intent.get('action') == 'confirm' and pending:
            self.last_draft_id = pending['id']
        draft_id = getattr(self, 'last_draft_id', None) if intent.get('action') == 'confirm' else None
        with intent_is(Intent.model_validate(intent)), patch('app.core.tasks.task_agent.now_local', return_value=self.now):
            return TaskAgent().handle(ChatRequest(question=text, session_id=self.session, request_id=request_id or uuid4(), draft_id=draft_id))

    def test_token_in_chat_never_reaches_model_or_history(self):
        with deciding() as model:
            result = TaskAgent().handle(ChatRequest(question='123456:' + 'a' * 35, session_id=self.session, request_id=uuid4()))
        model.assert_not_called()
        self.assertIn('Không gửi token', result.answer)
        self.assertFalse(chat_store.get_state(str(self.session))['history'])

    def test_class_event_is_saved_here_without_a_google_call_while_google_is_off(self):
        for provider in [None, 'local', 'telegram']:  # 'telegram': an intent saved before 2026-12-19
            with self.subTest(provider=provider):
                self.session = uuid4()
                tg.DB_PATH = Path(self.temp.name) / (str(self.session) + '.sqlite3')
                private_graph.DB_PATH = Path(self.temp.name) / (str(self.session) + '-graph.sqlite3')
                intent = {'action': 'calendar_add', 'calendar_provider': provider, 'events': [
                    {'title': 'Đi học', 'day': '2026-10-24', 'start': '06:30', 'event_kind': 'class'}]}
                with patch('app.skill_runtime.connections.google_calendar.read_calendar') as read, patch('app.skill_runtime.connections.google_calendar.publish_chat_events') as publish:
                    result = self.ask(intent, 'Đi học lúc 6h30 ngày mai')
                    self.assertEqual(result.task_status, 'awaiting_confirmation')
                    self.assertIn('Google Calendar chưa kết nối', result.answer)
                    self.assertNotIn('Telegram', result.answer)
                    result = self.ask({'action': 'confirm'}, 'Chốt lịch')
                    self.assertEqual(result.task_status, 'done')
                    self.assertEqual(len(tg.all_events()), 1)
                    self.assertEqual(tg.all_events()[0]['title'], 'Đi học')
                    read.assert_not_called()
                    publish.assert_not_called()

    def test_create_confirm_list_delete_without_google(self):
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
            self.assertIn('Sẽ xóa các lịch cá nhân', result.answer)
            self.assertEqual(len(tg.all_events()), 1)
            result = self.ask({'action': 'confirm'}, 'Chốt')
            self.assertEqual(result.task_status, 'done')
            self.assertFalse(tg.all_events())
            self.assertFalse(private_graph.schedule())
            google.assert_not_called()

    def test_delete_not_on_this_computer_looks_on_google(self):
        # "xóa lịch đi làm trên máy và gg calendar" (2026-12-15): nothing saved here, so Google is searched; still a
        # draft, and 'chốt' deletes on Google, not in the local calendar.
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

    def test_a_draft_that_will_not_remind_offers_the_google_sign_in(self):
        from app.skill_runtime.connections import google_calendar
        event = {'title': 'Họp nhóm', 'day': '2026-10-24', 'start': '14:00', 'end': '15:00'}
        for client, kind in ((Path('client.json'), 'connect_google'), (None, 'setup_google')):
            with self.subTest(kind=kind), patch.object(google_calendar, 'has_session', return_value=False), \
                    patch.object(google_calendar, 'client_file', return_value=client):
                result = self.ask({'action': 'calendar_add', 'events': [event]})
            shown = {action['type']: action for action in result.actions}
            self.assertEqual(shown[kind]['label'], 'Kết nối Google Calendar')
            self.assertIn('confirm_draft', shown)
            self.assertNotIn('quick_replies', shown)  # «Tiếp tục» beside it did nothing before the sign-in
        with patch.object(google_calendar, 'has_session', return_value=True):
            result = self.ask({'action': 'calendar_add', 'events': [event]})
        self.assertFalse({'connect_google', 'setup_google'} & {action['type'] for action in result.actions})

    def test_one_delete_covers_this_computer_and_google(self):
        # Owner, 2026-12-15: one draft and one 'chốt' delete the local reminder and the Google-only events of the same
        # name; the Google copy of the local reminder is left to mirror_delete, not listed twice.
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
            self.assertIn('Sẽ xóa các lịch cá nhân', result.answer)
            self.assertIn('lịch chỉ có trên Google', result.answer)
            remove.assert_not_called()
            result = self.ask({'action': 'confirm'}, 'Chốt')
            self.assertEqual(result.task_status, 'done')
            self.assertFalse(tg.all_events())
            self.assertEqual([event['id'] for event in remove.call_args.args[0]], ['g1'])
            self.assertIn('Đã xóa trên Google Calendar: Đi làm — 2026-10-24 08:00.', result.answer)
            self.assertIn('Đã xóa lịch cá nhân:\n• Đi làm — 2026-10-24 08:00', result.answer)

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
        self.now = datetime.fromisoformat('2026-11-03T07:00:00+07:00')
        created = self.ask({'action': 'calendar_add', 'events': [{
            'title': 'Đi làm', 'day': '2026-11-03', 'start': '08:00',
            'weekdays': [0, 1, 2, 3, 4], 'repeat_until': '2026-12-31',  # a new weekly series needs an end (CAL-03)
        }]})
        self.assertEqual(created.task_status, 'awaiting_confirmation')
        self.assertEqual(self.ask({'action': 'confirm'}, 'Chốt lịch').task_status, 'done')

        listing = Intent(action='calendar_list',
                          from_day='2026-11-02', to_day='2026-11-08')
        request = ChatRequest(question='Đọc lịch cá nhân của tôi tuần này',
                              session_id=self.session, request_id=uuid4())
        with intent_is(listing), \
             patch('app.core.tasks.task_agent.now_local', return_value=self.now):
            result = TaskAgent().handle(request)
        self.assertEqual(result.answer.count('Đi làm'), 4)
        for day in ('2026-11-03', '2026-11-04', '2026-11-05', '2026-11-06'):
            self.assertIn(day, result.answer)

        named = Intent(action='calendar_list', query='không khớp',
                       from_day='2026-11-02', to_day='2026-11-08')
        request = ChatRequest(question='Đọc lịch không khớp tuần này',
                              session_id=self.session, request_id=uuid4())
        with intent_is(named), \
             patch('app.core.tasks.task_agent.now_local', return_value=self.now):
            result = TaskAgent().handle(request)
        self.assertNotIn('Đi làm', result.answer)
        self.assertIn('Không có lịch cá nhân phù hợp', result.answer)

    def test_without_google_it_is_saved_and_says_nothing_will_remind(self):
        self.ask({'action': 'calendar_add', 'events': [{'title': 'Họp', 'day': '2026-10-23', 'start': '10:30'}]})
        result = self.ask({'action': 'confirm'}, 'Chốt lịch')
        self.assertEqual(result.task_status, 'done')
        self.assertIn('chưa có trên Google Calendar nên sẽ không có thông báo nhắc', result.answer)
        self.assertNotIn('Telegram', result.answer)
        self.assertEqual(len(tg.all_events()), 1)

    def test_events_saved_before_the_rename_are_still_listed_and_edited(self):
        with tg.connection() as conn:
            conn.execute('INSERT INTO events VALUES (?, ?)',
                         (self.event['id'], json.dumps({**self.event, 'calendar_provider': 'telegram'})))
        self.assertIn('1. Họp với thầy', self.ask({'action': 'calendar_list'}, 'Đọc lịch').answer)
        state = chat_store.get_state(str(self.session))
        state['listed'][0]['calendar_provider'] = 'telegram'  # a list this chat read with the older app
        chat_store.put_state(str(self.session), state)
        self.ask({'action': 'calendar_update', 'target_index': 1, 'events': [{'start': '11:30'}]}, 'sửa số 1 sang 11h30')
        self.assertEqual(self.ask({'action': 'confirm'}, 'Chốt').task_status, 'done')
        [saved] = tg.all_events()
        self.assertEqual((saved['start'], saved['calendar_provider']), ('11:30:00', 'local'))

    def test_delete_single_occurrence_preserves_next_week(self):
        self.event['recurrence'] = ['RRULE:FREQ=WEEKLY;BYDAY=FR']
        tg.save_events([self.event])
        matches = tg.read_calendar(self.now, self.now + timedelta(days=8))
        self.assertEqual(len(matches), 2)
        tg.delete_events([matches[0]])
        matches = tg.read_calendar(self.now, self.now + timedelta(days=8))
        self.assertEqual(len(matches), 1)
        self.assertTrue(matches[0]['start']['dateTime'].startswith('2026-10-30'))

    def test_explicit_google_provider_still_uses_google(self):
        with patch('app.skill_runtime.connections.google_calendar.read_calendar', return_value=[]) as read, patch('app.skill_runtime.connections.google_calendar.TOKEN_FILE') as token:
            token.is_file.return_value = True
            result = self.ask({'action': 'calendar_list', 'calendar_provider': 'google'}, 'Đọc lịch Google')
        read.assert_called_once()
        self.assertIn('Google Calendar', result.answer)

if __name__ == '__main__':
    unittest.main()


class MirrorOldRemindersTests(unittest.TestCase):
    """Reminders saved before Google was connected can be put on Google: preview, then 'chốt'."""
    setUp = CalendarStoreTests.setUp
    tearDown = CalendarStoreTests.tearDown
    ask = CalendarStoreTests.ask

    def test_listed_reminder_goes_to_google_after_chot(self):
        from app.skill_runtime.connections import google_calendar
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


class GoogleAcrossFollowUpsTests(unittest.TestCase):
    """'nhắc tôi 10r nghe nhạc' refused as past, then sent again: the follow-up still goes to Google."""
    setUp = CalendarStoreTests.setUp
    tearDown = CalendarStoreTests.tearDown
    ask = CalendarStoreTests.ask

    def test_a_follow_up_after_a_refused_time_keeps_google(self):
        from app.skill_runtime.connections import google_calendar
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
    setUp = CalendarStoreTests.setUp
    tearDown = CalendarStoreTests.tearDown
    ask = CalendarStoreTests.ask

    def test_overlap_is_offered_and_tao_them_creates_it(self):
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
        tg.save_events([self.event])
        overlapping = {'title': 'Nghe nhạc', 'day': '2026-10-23', 'start': '10:45', 'reminder_minutes': 0}
        self.ask({'action': 'calendar_add', 'events': [overlapping]}, 'nhắc tôi 10h45 nghe nhạc')
        again = self.ask({'action': 'calendar_add', 'continuation': True, 'events': [overlapping]}, 'nhắc tôi 10h45 nghe nhạc')
        self.assertEqual(again.task_status, 'needs_information')
        self.assertEqual(len(tg.all_events()), 1)
