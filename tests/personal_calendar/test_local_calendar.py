import tempfile
import os
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.tasks import calendar_rules
from app.skill_runtime.personal_calendar import telegram_calendar
from mcp_servers.services.study_profile import private_graph
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest


class LocalCalendarTests(unittest.TestCase):
    now = datetime.fromisoformat('2026-10-22T17:00:00+07:00')

    def setUp(self):
        local = patch.dict(os.environ, {'INTENT_LOCAL_FAST_PATH': 'true'})
        local.start()
        self.addCleanup(local.stop)

    def test_reported_start_only_request_works_without_ai(self):
        with patch.object(task_intents, 'OpenAI') as ai:
            result = task_intents.extract('Tạo lịch cá nhân: 10h30 ngày mai thông báo tôi đi họp với thầy', {}, self.now)
        ai.assert_not_called()
        self.assertEqual(result.action, 'calendar_add')
        self.assertEqual(result.calendar_provider, 'telegram')
        event = result.events[0]
        self.assertEqual(event.day.isoformat(), '2026-10-23')
        self.assertEqual(event.start.isoformat(), '10:30:00')
        self.assertEqual(event.title, 'đi họp với thầy')
        self.assertIsNone(event.end)

    def test_end_and_reminder_are_preserved(self):
        result = calendar_rules.simple_calendar('Thêm lịch làm báo cáo ngày mai từ 14h đến 16h, nhắc trước 20 phút', self.now)
        self.assertIsNotNone(result)
        event = result.events[0]
        self.assertEqual(event.title, 'làm báo cáo')
        self.assertEqual(event.start.isoformat(), '14:00:00')
        self.assertEqual(event.end.isoformat(), '16:00:00')
        self.assertEqual(event.reminder_minutes, 20)

    def test_today_explicit_dates_and_title_with_guidance(self):
        for when, day in [('hôm nay', '2026-10-22'), ('23/10/2026', '2026-10-23'), ('2026-10-23', '2026-10-23')]:
            with self.subTest(when=when):
                result = calendar_rules.simple_calendar(f'Tạo lịch cá nhân: 10:30 {when} họp với thầy hướng dẫn', self.now)
                self.assertEqual(result.events[0].day.isoformat(), day)
                self.assertEqual(result.events[0].title, 'họp với thầy hướng dẫn')

    def test_tomorrow_at_year_boundary(self):
        now = self.now.replace(month=12, day=31)
        result = calendar_rules.simple_calendar('Tạo lịch cá nhân: 10h ngày mai họp', now)
        self.assertEqual(result.events[0].day.isoformat(), '2027-01-01')

    def test_complex_or_incomplete_input_is_not_silently_simplified(self):
        for text in ['Tạo lịch họp thứ Hai hàng tuần lúc 10h30', 'Tạo lịch ngày mai họp',
                     'Tạo lịch 10h30 ngày mai họp kéo dài 2 giờ', 'Tạo lịch 10h30 ngày mai họp nhắc trước 1 giờ',
                     'Tạo lịch 10h30 ngày mai họp trên Google Calendar', 'Tạo lịch 10h30 ngày mai họp; 12h ăn trưa',
                     'Tạo lịch 10h30 ngày mai', 'Hướng dẫn tạo lịch cá nhân', 'Tạo lịch 25h30 ngày mai họp',
                     'Tạo lịch 10h30 ngày mai họp, nhắc trước 9999 phút', 'Tạo lịch 10h30 31/02/2026 họp']:
            with self.subTest(text=text):
                self.assertIsNone(calendar_rules.simple_calendar(text, self.now))

    def test_shorthand_time_and_reminders(self):
        for suffix, minutes in [('không nhắc trước', 0), ('nhắc đúng giờ', 0), ('và nhắc trước 5p', 5), ('nhắc trước 25p', 25)]:
            with self.subTest(suffix=suffix):
                result = calendar_rules.simple_calendar('Tạo lịch cá nhân: đúng 18h5p nhắc tôi đi về, ' + suffix, self.now)
                self.assertIsNone(result.events[0].day)
                self.assertEqual(result.events[0].start.isoformat(), '18:05:00')
                self.assertEqual(result.events[0].reminder_minutes, minutes)
                self.assertEqual(result.events[0].title, 'đi về')

    def test_unknown_followup_asks_for_target_without_ai(self):
        with patch.object(task_intents, 'OpenAI') as ai:
            intent = task_intents.extract('nhắc đúng giờ', {}, self.now)
        self.assertEqual(intent.action, 'clarify')
        ai.assert_not_called()

    def test_followups_and_saved_event_updates_do_not_duplicate_calendar(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(chat_store, 'DB_PATH', root / 'chat.sqlite3'), patch.object(private_graph, 'DB_PATH', root / 'graph.sqlite3'), patch.object(telegram_calendar, 'DB_PATH', root / 'telegram.sqlite3'), patch.object(telegram_calendar, 'is_connected', return_value=True), patch('app.core.tasks.task_agent.now_local', return_value=self.now), patch.object(task_intents, 'OpenAI') as ai:
                session = uuid4()
                def say(text):
                    pending = chat_store.get_state(str(session)).get('pending')
                    return TaskAgent().handle(ChatRequest(question=text, session_id=session, request_id=uuid4(),
                                                         draft_id=pending['id'] if pending and text.lower() == 'chốt lịch' else None))
                result = say('Tạo lịch cá nhân: đúng 18h20p nhắc tôi đi về')
                self.assertEqual(result.task_status, 'needs_information')
                self.assertIn('ngày', result.answer)
                self.assertEqual(say('hôm nay').task_status, 'awaiting_confirmation')
                self.assertEqual(say('chốt lịch').task_status, 'done')
                saved = telegram_calendar.all_events()[0]
                result = say('nhắc đúng giờ')
                self.assertEqual(result.task_status, 'awaiting_confirmation')
                self.assertIn('Đúng giờ', result.answer)
                self.assertEqual(telegram_calendar.all_events()[0]['reminder_minutes'], 15)
                self.assertEqual(say('dời đến 18h30').task_status, 'awaiting_confirmation')
                self.assertEqual(say('chốt lịch').task_status, 'done')
                events = telegram_calendar.all_events()
                self.assertEqual(len(events), 1)
                self.assertEqual(events[0]['id'], saved['id'])
                self.assertEqual(events[0]['start'], '18:30:00')
                self.assertEqual(events[0]['end'], '19:00:00')
                self.assertEqual(events[0]['reminder_minutes'], 0)
                self.assertEqual(say('nhắc trước 5p').task_status, 'awaiting_confirmation')
                self.assertEqual(say('chốt lịch').task_status, 'done')
                self.assertEqual(len(telegram_calendar.all_events()), 1)
                self.assertEqual(telegram_calendar.all_events()[0]['reminder_minutes'], 5)
                self.assertEqual(len(private_graph.schedule()), 1)
                ai.assert_not_called()

    def test_attachments_still_use_full_extraction(self):
        with patch.object(task_intents, 'OpenAI') as ai:
            ai.return_value.chat.completions.create.return_value.choices[0].message.content = '{"action":"clarify"}'
            task_intents.extract('Tạo lịch cá nhân: 10h30 ngày mai họp', {}, self.now, image_text='extra information in image')
        ai.assert_called_once()

    def test_draft_confirm_and_telegram_setup_continue_without_ai(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(chat_store, 'DB_PATH', root / 'chat.sqlite3'), patch.object(private_graph, 'DB_PATH', root / 'graph.sqlite3'), patch.object(telegram_calendar, 'DB_PATH', root / 'telegram.sqlite3'), patch.object(telegram_calendar, 'TOKEN_FILE', root / 'legacy.bin'), patch.object(telegram_calendar, 'RECIPIENT_FILE', root / 'recipient.json'), patch('app.core.tasks.task_agent.now_local', return_value=self.now), patch.object(task_intents, 'OpenAI') as ai:
                session = uuid4()
                result = TaskAgent().handle(ChatRequest(question='Tạo lịch cá nhân: 10h30 ngày mai thông báo tôi đi họp với thầy', session_id=session, request_id=uuid4()))
                self.assertEqual(result.task_status, 'awaiting_confirmation')
                self.assertEqual(len(telegram_calendar.all_events()), 0)
                result = TaskAgent().handle(ChatRequest(question='Chốt lịch', session_id=session, request_id=uuid4(),
                                                       draft_id=chat_store.get_state(str(session))['pending']['id']))
                self.assertEqual(result.task_status, 'setup_required')
                self.assertIn('@bk_copilot_bot', result.answer)
                self.assertEqual(len(telegram_calendar.all_events()), 1)
                ai.assert_not_called()


if __name__ == '__main__':
    unittest.main()
