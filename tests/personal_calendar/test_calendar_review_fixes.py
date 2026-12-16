"""Personal calendar review (2026-11-16): reminder worker robustness, series delete,
same-day preview, timetable in listings, numbered edits and overnight display."""
import json
import threading
import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.tasks import calendar_rules
from app.core.routing_text import fold
from app.core.tasks.intent_schema import Intent
from app.skill_runtime.personal_calendar import calendar_preview
from app.skill_runtime.personal_calendar import telegram_calendar as tg
from app.skill_runtime.personal_calendar.task_calendar import CalendarTaskMixin
from mcp_servers.services.study_profile import private_graph
from tests.personal_calendar import test_telegram_calendar as base


class CalendarReviewFixesTests(unittest.TestCase):
    setUp = base.TelegramCalendarTests.setUp
    tearDown = base.TelegramCalendarTests.tearDown
    connect = base.TelegramCalendarTests.connect
    ask = base.TelegramCalendarTests.ask

    def weekly(self, **extra):
        return {**self.event, 'recurrence': ['RRULE:FREQ=WEEKLY;BYDAY=FR'], **extra}

    # L3: a graph conflict is found before the event is saved, not after.
    def test_a_graph_conflict_saves_nothing(self):
        lesson = {**self.event, 'title': 'Giải tích 1', 'category': 'study', 'class_code': '162558', 'semester': '20261'}
        private_graph.index_event({**lesson, 'id': str(uuid4())}, source='user-confirmed')  # the same meeting, known
        with self.assertRaises(private_graph.FactConflict):
            tg.save_events([lesson])
        self.assertEqual(tg.all_events(), [])  # was: saved here, then refused by the graph

    # A: one unreadable event must not silence the others.
    def test_broken_event_is_skipped_and_reported_while_others_are_sent(self):
        self.connect()
        tg.save_events([self.event])
        broken = {'id': 'broken', 'title': 'Lịch hỏng', 'day': '2026-10-23', 'start': '25:00', 'end': '26:00', 'reminder_minutes': 5}
        with tg.connection() as conn:
            conn.execute('INSERT INTO events VALUES (?, ?)', ('broken', json.dumps(broken)))
        with patch.object(tg, 'all_events', side_effect=lambda real=tg.all_events: sorted(real(), key=lambda e: e['id'] != 'broken')), \
                patch.object(tg, 'api') as send:
            tg.tick(self.now)
        send.assert_called_once()
        self.assertIn('Lịch hỏng', tg.last_error)
        with tg.connection() as conn:
            conn.execute("DELETE FROM events WHERE id='broken'")
        with patch.object(tg, 'api'):
            tg.tick(self.now)
        self.assertEqual(tg.last_error, '')

    # F: chat writes do not wait for a slow Telegram call.
    def test_lock_is_free_while_telegram_is_called(self):
        self.connect()
        tg.save_events([self.event])
        observed = []

        def slow_send(*args, **kwargs):
            def other_thread():
                got = tg.lock.acquire(timeout=1)
                observed.append(got)
                if got:
                    tg.lock.release()
            worker = threading.Thread(target=other_thread)
            worker.start(); worker.join()
            return {}

        with patch.object(tg, 'api', side_effect=slow_send):
            tg.tick(self.now)
        self.assertEqual(observed, [True])

    # B: a whole recurring series can be removed.
    def test_series_delete_removes_event_row_and_future_reminders(self):
        self.connect()
        tg.save_events([self.weekly()])
        year = tg.read_calendar(self.now, self.now + timedelta(days=366))
        self.assertGreater(len(year), 50)
        result = tg.delete_events(year[:1], series=True)
        self.assertEqual(result, [{'title': 'Họp với thầy', 'status': 'deleted'}])
        self.assertEqual(tg.all_events(), [])
        self.assertEqual(private_graph.schedule(), [])
        self.assertEqual(tg.read_calendar(self.now, self.now + timedelta(days=800)), [])

    def test_chat_offers_series_delete_and_executes_it(self):
        self.connect()
        tg.save_events([self.weekly()])
        result = self.ask({'action': 'calendar_delete', 'query': 'Họp'}, 'Xóa lịch họp')
        self.assertEqual(result.task_status, 'awaiting_confirmation')
        self.assertIn("xóa cả chuỗi", result.answer)
        state = chat_store.get_state(str(self.session))
        widened = task_intents.extract('Xóa cả chuỗi', state, self.now)
        self.assertTrue(widened.delete_series)
        self.assertEqual(widened.query, 'Họp')
        result = self.ask(widened.model_dump(mode='json'), 'Xóa cả chuỗi')
        self.assertIn('cả chuỗi lặp hàng tuần T6', result.answer)
        result = self.ask({'action': 'confirm'}, 'Chốt')
        self.assertEqual(result.task_status, 'done')
        self.assertIn('Đã xóa cả chuỗi', result.answer)
        self.assertEqual(tg.all_events(), [])

    def test_series_wording_is_detected_but_range_wording_is_not(self):
        delete = Intent(action='calendar_delete', query='đá bóng')
        self.assertTrue(calendar_rules.mark_series(delete.model_copy(), fold('xóa cả chuỗi lịch đá bóng')).delete_series)
        self.assertTrue(calendar_rules.mark_series(delete.model_copy(), fold('xóa toàn bộ lịch lặp đá bóng')).delete_series)
        self.assertFalse(calendar_rules.mark_series(delete.model_copy(), fold('xóa tất cả các buổi đá bóng tuần này')).delete_series)
        listing = Intent(action='calendar_list')
        self.assertFalse(calendar_rules.mark_series(listing, fold('xem cả chuỗi')).delete_series)

    # C: the preview shows only what shares a day with the new event.
    def test_preview_hides_saved_events_on_other_days(self):
        self.connect()
        same_day = {**self.event, 'id': str(uuid4()), 'title': 'Đá bóng', 'day': '2026-10-24', 'start': '15:00:00', 'end': '16:00:00'}
        tg.save_events([self.event, same_day])
        result = self.ask({'action': 'calendar_add', 'events': [{'title': 'Ôn thi', 'day': '2026-10-24', 'start': '08:00'}]})
        self.assertEqual(result.task_status, 'awaiting_confirmation')
        self.assertIn('Ôn thi', result.answer)
        self.assertIn('Đá bóng', result.answer)
        self.assertNotIn('Họp với thầy', result.answer)
        self.assertIn('Đã ẩn 1 lịch', result.answer)

    # D: the timetable in the study profile is visible in "xem lịch" but not deletable as a reminder.
    def test_listing_includes_profile_timetable_with_source_label(self):
        self.connect()
        tg.save_events([self.event])
        private_graph.index_event({'id': str(uuid4()), 'title': 'Giải tích 1', 'day': '2026-10-24', 'start': '07:00:00',
                                   'end': '09:00:00', 'reminder_minutes': 15, 'category': 'study'}, source='user-confirmed')
        result = self.ask({'action': 'calendar_list'}, 'Xem lịch tuần này')
        self.assertIn('1. Họp với thầy', result.answer)
        self.assertIn('2. Giải tích 1', result.answer)
        self.assertIn('hồ sơ học tập', result.answer)
        result = self.ask({'action': 'calendar_delete', 'target_index': 2}, 'Xóa số 2')
        self.assertEqual(result.task_status, 'needs_information')
        self.assertIn('hồ sơ học tập', result.answer)
        self.assertEqual(len(private_graph.schedule()), 2)

    # E: edit any listed Telegram event by number, keeping unchanged fields.
    def test_numbered_edit_keeps_unchanged_fields_and_duration(self):
        self.connect()
        tg.save_events([self.event])
        self.ask({'action': 'calendar_list'}, 'Xem lịch')
        result = self.ask({'action': 'calendar_update', 'target_index': 1, 'events': [{'start': '14:00'}]}, 'Sửa lịch số 1 sang 14h')
        self.assertEqual(result.task_status, 'awaiting_confirmation', result.answer)
        result = self.ask({'action': 'confirm'}, 'Chốt lịch')
        self.assertEqual(result.task_status, 'done', result.answer)
        [saved] = tg.all_events()
        self.assertEqual(saved['id'], self.event['id'])
        self.assertEqual((saved['start'], saved['end'], saved['room'], saved['title']), ('14:00:00', '14:30:00', 'D9', 'Họp với thầy'))

    def test_numbered_edit_of_series_keeps_skipped_dates_skipped(self):
        self.connect()
        tg.save_events([self.weekly()])
        tg.delete_events(tg.read_calendar(self.now, self.now + timedelta(days=1)))  # skip 2026-10-23
        self.ask({'action': 'calendar_list', 'from_day': '2026-10-30', 'to_day': '2026-10-30'}, 'Xem lịch')
        self.ask({'action': 'calendar_update', 'target_index': 1, 'events': [{'start': '16:00'}]}, 'Sửa lịch số 1 sang 16h')
        result = self.ask({'action': 'confirm'}, 'Chốt lịch')
        self.assertEqual(result.task_status, 'done', result.answer)
        dates = [item['start']['dateTime'][:16] for item in tg.read_calendar(self.now - timedelta(days=1), self.now + timedelta(days=8))]
        self.assertEqual(dates, ['2026-10-30T16:00'])

    def test_numbered_edit_is_not_merged_with_last_created_event(self):
        state = {'listed': [{'local_id': 'x', 'calendar_provider': 'telegram'}],
                 'last_calendar_intent': {'action': 'calendar_add', 'events': [{'title': 'Khác', 'day': '2026-10-25', 'start': '09:00'}]},
                 'last_calendar_event_id': str(uuid4())}
        intent = task_intents.complete_context(Intent(action='calendar_update', target_index=1, events=[{'start': '14:00'}]), state)
        self.assertIsNone(intent.target_event_id)
        self.assertIsNone(intent.events[0].title)

    def test_numbered_edit_rejects_profile_item(self):
        self.connect()
        private_graph.index_event({'id': str(uuid4()), 'title': 'Giải tích 1', 'day': '2026-10-24', 'start': '07:00:00',
                                   'end': '09:00:00', 'reminder_minutes': 15, 'category': 'study'}, source='user-confirmed')
        self.ask({'action': 'calendar_list'}, 'Xem lịch')
        result = self.ask({'action': 'calendar_update', 'target_index': 1, 'events': [{'start': '14:00'}]}, 'Sửa lịch số 1')
        self.assertEqual(result.task_status, 'needs_information')
        self.assertIn('hồ sơ học tập', result.answer)

    # G: an overnight event says so.
    def test_overnight_event_is_marked_in_table(self):
        table = CalendarTaskMixin().schedule_table([{'title': 'Trực đêm', 'day': '2026-10-23', 'end_day': '2026-10-24',
                                                     'start': '23:30:00', 'end': '00:30:00', 'reminder_minutes': 0}])
        self.assertIn('23:30–00:30 (hôm sau)', table)
        self.assertIn('Đúng giờ', table)


if __name__ == '__main__':
    unittest.main()


class EditPreviewAndScopeTests(unittest.TestCase):
    """skill_specs 7.3 (sửa): the preview shows old → new and the scope; one occurrence of a series can be edited."""
    setUp = base.TelegramCalendarTests.setUp
    tearDown = base.TelegramCalendarTests.tearDown
    connect = base.TelegramCalendarTests.connect
    ask = base.TelegramCalendarTests.ask

    def weekly(self, **extra):
        return {**self.event, 'recurrence': ['RRULE:FREQ=WEEKLY;BYDAY=FR;UNTIL=20261231T165959Z'], **extra}

    def test_preview_shows_old_and_new_values(self):
        self.connect()
        tg.save_events([self.event])
        self.ask({'action': 'calendar_list'}, 'Xem lịch')
        result = self.ask({'action': 'calendar_update', 'target_index': 1, 'events': [{'start': '14:00'}]}, 'Sửa lịch số 1 sang 14h')
        self.assertIn('• Giờ: 10:30–11:00 → 14:00–14:30', result.answer)
        self.assertNotIn('• Tên', result.answer)
        self.assertNotIn('Phạm vi', result.answer)

    def test_series_edit_says_it_changes_every_occurrence(self):
        self.connect()
        tg.save_events([self.weekly()])
        self.ask({'action': 'calendar_list'}, 'Xem lịch')
        result = self.ask({'action': 'calendar_update', 'target_index': 1, 'events': [{'start': '16:00'}]}, 'Sửa lịch số 1 sang 16h')
        self.assertIn('Phạm vi: cả chuỗi lặp', result.answer)
        self.assertIn('chỉ buổi này', result.answer)

    def test_only_this_occurrence_moves_one_date_and_keeps_the_series(self):
        self.connect()
        tg.save_events([self.weekly()])
        self.ask({'action': 'calendar_list', 'from_day': '2026-10-30', 'to_day': '2026-10-30'}, 'Xem lịch')
        preview = self.ask({'action': 'calendar_update', 'target_index': 1, 'events': [{'start': '16:00'}]},
                           'Sửa lịch số 1 sang 16h, chỉ buổi này')
        self.assertEqual(preview.task_status, 'awaiting_confirmation', preview.answer)
        self.assertIn('Phạm vi: chỉ buổi 30/10/2026', preview.answer)
        self.assertIn('• Giờ: 10:30–11:00 → 16:00–16:30', preview.answer)
        result = self.ask({'action': 'confirm'}, 'Chốt lịch')
        self.assertEqual(result.task_status, 'done', result.answer)
        self.assertIn('Đã sửa riêng buổi 30/10/2026', result.answer)
        week = [item['start']['dateTime'][:16] for item in tg.read_calendar(self.now, self.now + timedelta(days=15))]
        self.assertEqual(week, ['2026-10-23T10:30', '2026-10-30T16:00', '2026-11-06T10:30'])
        self.assertEqual(len(tg.all_events()), 2)

    def test_a_weekly_series_says_how_many_occurrences_it_has(self):
        note = calendar_preview.series_counts([self.weekly(), self.event])
        self.assertEqual(note, '\nChuỗi “Họp với thầy”: 10 buổi, đến 31/12/2026.')


class HalfHourShorthandTests(unittest.TestCase):
    """'nhắc tôi 10r nghe nhạc' (10:16): '10r' is 10:30, not 10:00 already past."""

    def test_shorthand_becomes_ruoi(self):
        self.assertEqual(calendar_rules.expand_half_hours('nhắc tôi 10r nghe nhạc'), 'nhắc tôi 10 rưỡi nghe nhạc')
        self.assertEqual(calendar_rules.expand_half_hours('tối nay 7hr đá bóng'), 'tối nay 7 rưỡi đá bóng')

    def test_other_r_is_left_alone(self):
        for text in ('xong r', 'học 2 r', 'phòng 10r2', 'lúc 10:30', 'CPA 1,5r', '24r'):
            self.assertEqual(calendar_rules.expand_half_hours(text), text)

    def test_the_model_reads_the_expanded_text(self):
        seen = []
        def semantic(text, *args, **kwargs):
            seen.append(text)
            return Intent(action='clarify', clarification='?')
        from types import SimpleNamespace
        with patch.object(task_intents, 'semantic_extract', side_effect=semantic), \
                patch.object(task_intents, 'settings', SimpleNamespace(intent_local_fast_path=False, intent_api_key='x')):
            task_intents.extract('nhắc tôi 10r nghe nhạc', {}, None)
        self.assertEqual(seen, ['nhắc tôi 10 rưỡi nghe nhạc'])


class OnlyThisOccurrenceButtonTests(unittest.TestCase):
    """A series edit preview offers “chỉ buổi này” as a button; pressing it redoes the edit for that occurrence."""
    setUp = base.TelegramCalendarTests.setUp
    tearDown = base.TelegramCalendarTests.tearDown
    connect = base.TelegramCalendarTests.connect
    ask = base.TelegramCalendarTests.ask

    def test_button_moves_only_the_listed_occurrence(self):
        from app.core.chat import quick_replies
        self.connect()
        tg.save_events([{**self.event, 'recurrence': ['RRULE:FREQ=WEEKLY;BYDAY=FR;UNTIL=20261231T165959Z']}])
        self.ask({'action': 'calendar_list', 'from_day': '2026-10-30', 'to_day': '2026-10-30'}, 'Xem lịch')
        preview = self.ask({'action': 'calendar_update', 'target_index': 1, 'events': [{'start': '16:00'}]}, 'Sửa lịch số 1 sang 16h')
        self.assertIn({'label': 'Chỉ buổi này', 'message': 'chỉ buổi này'}, quick_replies.options_for(preview.answer, preview.actions))
        one = self.ask({'action': 'clarify', 'clarification': '?'}, 'chỉ buổi này')
        self.assertIn('Phạm vi: chỉ buổi 30/10/2026', one.answer)
        done = self.ask({'action': 'confirm'}, 'Chốt lịch')
        self.assertEqual(done.task_status, 'done', done.answer)
        week = [item['start']['dateTime'][:16] for item in tg.read_calendar(self.now, self.now + timedelta(days=15))]
        self.assertEqual(week, ['2026-10-23T10:30', '2026-10-30T16:00', '2026-11-06T10:30'])
