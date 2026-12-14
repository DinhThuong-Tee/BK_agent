import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.tasks.task_agent import TaskAgent, reply
from app.schemas import ChatRequest
from app.core.tasks.intent_schema import Intent


class SemanticUnderstandingTests(unittest.TestCase):
    now = datetime.fromisoformat('2026-10-23T12:00:00+07:00')

    def setUp(self):
        config = patch.dict(os.environ, {'INTENT_LOCAL_FAST_PATH': 'false', 'DEEPSEEK_API_KEY': 'fake-unit-test-key', 'INTENT_MODEL': 'fake-primary', 'INTENT_FALLBACK_MODELS': ''})
        config.start(); self.addCleanup(config.stop)

    def test_semantics_runs_before_local_patterns(self):
        expected = Intent(action='calendar_add', events=[{'title': 'Hẹn', 'day': '2026-10-24', 'start': '10:30'}])
        with patch.object(task_intents, 'semantic_extract', return_value=expected) as semantic, patch.object(task_intents, 'simple_calendar') as local:
            result = task_intents.extract('Tạo lịch cá nhân: 10h30 ngày mai hẹn', {}, self.now)
        self.assertEqual(result, expected)
        semantic.assert_called_once()
        local.assert_not_called()

    def test_unknown_words_still_reach_semantic_model(self):
        text = 'Bữa kia tám rưỡi mình có buổi tập, nhớ báo sớm một chút nha'
        with patch.object(task_intents, 'semantic_extract', return_value=Intent(action='calendar_add', events=[{'title': 'Tập'}])) as semantic:
            result = task_intents.extract(text, {}, self.now)
        self.assertEqual(result.action, 'calendar_add')
        semantic.assert_called_once()

    def test_local_parser_is_backup_when_semantic_service_fails(self):
        with patch.object(task_intents, 'semantic_extract', side_effect=TimeoutError):
            result = task_intents.extract('Tạo lịch cá nhân: 10h30 ngày mai họp', {}, self.now)
        self.assertEqual(result.action, 'calendar_add')
        self.assertEqual(result.events[0].day.isoformat(), '2026-10-24')

    def test_outage_does_not_turn_unclear_request_into_advisory(self):
        with patch.object(task_intents, 'semantic_extract', side_effect=TimeoutError('must not leak a secret URL')):
            with self.assertRaises(task_intents.IntentUnderstandingUnavailable) as caught:
                task_intents.extract('Cái buổi vừa nãy ấy, tính lại giúp mình', {}, self.now)
        self.assertNotIn('secret URL', str(caught.exception))

    def test_ambiguity_is_returned_as_question(self):
        with patch.object(task_intents, 'semantic_extract', return_value=Intent(action='clarify', clarification='Bạn muốn bỏ buổi nào trong hai buổi vừa xem?')):
            result = task_intents.extract('Thôi bỏ nó đi', {'listed': [{'id': 'one'}, {'id': 'two'}]}, self.now)
        self.assertEqual(result.action, 'clarify')
        self.assertIn('buổi nào', result.clarification)

    def test_pending_partial_fields_are_preserved(self):
        state = {'pending': {'intent': {'action': 'calendar_add', 'calendar_provider': 'telegram', 'events': [{'title': 'Hẹn', 'day': '2026-10-24', 'start': None, 'room': 'Thư viện', 'reminder_minutes': 30}]}}}
        intent = task_intents.complete_context(Intent(action='calendar_add', continuation=True, events=[{'start': '09:00', 'duration_minutes': 45}]), state)
        event = intent.events[0]
        self.assertEqual(event.title, 'Hẹn')
        self.assertEqual(event.room, 'Thư viện')
        self.assertEqual(event.reminder_minutes, 30)
        self.assertEqual(event.duration_minutes, 45)

    def test_registration_followup_keeps_codes_when_only_semester_is_added(self):
        intent = task_intents.complete_context(Intent(action='course_register', continuation=True, semester='20261'), {'pending': {'intent': {'action': 'course_register', 'registrations': [{'course_code': 'PH1110'}]}}})
        self.assertEqual(intent.registrations[0].course_code, 'PH1110')
        self.assertEqual(intent.semester, '20261')

    def test_new_task_does_not_inherit_previous_day(self):
        state = {'pending': {'intent': {'action': 'calendar_add', 'events': [{'title': 'Cũ', 'day': '2026-10-24'}]}}}
        intent = task_intents.complete_context(Intent(action='calendar_add', continuation=False, events=[{'title': 'Mới', 'start': '09:00'}]), state)
        self.assertIsNone(intent.events[0].day)

    def test_null_non_slot_fields_use_defaults_but_dates_stay_unknown(self):
        intent = Intent.model_validate({'action': 'calendar_add', 'events': [{'title': 'Hẹn', 'day': None, 'start': None, 'room': None, 'reminder_minutes': None, 'weekdays': None}], 'registrations': None, 'query': None})
        self.assertEqual(intent.registrations, [])
        self.assertEqual(intent.query, '')
        self.assertEqual(intent.events[0].room, '')
        self.assertEqual(intent.events[0].reminder_minutes, 15)
        self.assertIsNone(intent.events[0].day)
        telegram = Intent.model_validate({'action': 'calendar_add', 'calendar_provider': 'telegram', 'events': [{'title': 'Hẹn', 'reminder_methods': []}]})
        self.assertEqual(telegram.events[0].reminder_methods, ['popup'])

    def test_single_action_array_can_be_repaired_but_multiple_cannot(self):
        from pydantic import ValidationError
        self.assertEqual(Intent.model_validate({'action': ['calendar_list']}).action, 'calendar_list')
        self.assertEqual(Intent.model_validate({'action': ['calendar_add', 'calendar_delete']}).action, 'clarify')
        self.assertEqual(Intent.model_validate({'action': {'type': 'calendar_add'}}).action, 'calendar_add')
        self.assertEqual(Intent.model_validate({'action': {'type': 'calendar_add', 'value': 'calendar_delete'}}).action, 'clarify')

    def test_fields_nested_in_an_action_object_are_kept(self):
        # deepseek-v4.1-flash, 2026-12-02: {"action":{"type":"calendar_delete","target_index":2},"query":"Đá bóng"}
        raw = '{"action":{"type":"calendar_delete","target_index":2},"query":"Đá bóng"}'
        intent = Intent.model_validate_json(raw)
        self.assertEqual((intent.action, intent.target_index, intent.query), ('calendar_delete', 2, 'Đá bóng'))
        self.assertEqual(Intent.model_validate({'action': {'type': 'calendar_delete', 'target_index': 2}, 'target_index': None}).target_index, 2)
        self.assertEqual(Intent.model_validate({'action': {'type': 'calendar_delete', 'target_index': 2}, 'target_index': 1}).target_index, 1)
        unknown = Intent.model_validate({'action': {'type': 'calendar_list', 'reason': 'x'}})
        self.assertEqual(unknown.action, 'calendar_list')

    def test_unclear_edit_does_not_keep_old_time_as_if_it_were_new(self):
        result = task_intents.complete_context(Intent(action='calendar_update', continuation=True, clarification='Bạn muốn chuyển sang mấy giờ tối?', events=[{'start': None}]), {'last_calendar_intent': {'action': 'calendar_add', 'events': [{'title': 'Hẹn', 'start': '10:00'}]}})
        self.assertEqual(result.action, 'clarify')

    def test_saved_update_resolves_known_id_and_preserves_duration(self):
        target = uuid4()
        state = {'last_calendar_event_id': str(target), 'last_calendar_intent': {'action': 'calendar_add', 'calendar_provider': 'telegram', 'events': [{'title': 'Hẹn', 'day': '2026-10-24', 'start': '10:00', 'end': '11:00', 'reminder_minutes': 20}]}}
        intent = task_intents.complete_context(Intent(action='calendar_update', events=[{'start': '21:00', 'reminder_minutes': 5}]), state)
        self.assertEqual(intent.target_event_id, target)
        self.assertEqual(intent.events[0].duration_minutes, 60)
        self.assertIsNone(intent.events[0].end)

    def test_model_retry_and_json_validation(self):
        with patch.dict(os.environ, {'INTENT_FALLBACK_MODELS': 'fake-backup'}), patch.object(task_intents, 'OpenAI') as client:
            create = client.return_value.chat.completions.create
            response = unittest.mock.Mock()
            response.choices = [unittest.mock.Mock(message=unittest.mock.Mock(content='```json\n{"action":"calendar_list"}\n```'))]
            create.side_effect = [TimeoutError(), response]
            result = task_intents.semantic_extract('Tuần tới có gì?', {}, self.now)
        self.assertEqual(result.action, 'calendar_list')
        self.assertEqual([call.kwargs['model'] for call in create.call_args_list], ['fake-primary', 'fake-backup'])

    def test_context_contains_recent_advisory_and_last_calendar(self):
        with patch.object(task_intents, 'OpenAI') as client:
            client.return_value.chat.completions.create.return_value.choices[0].message.content = '{"action":"advisory"}'
            task_intents.semantic_extract('Còn việc đó?', {'history': [{'role': 'assistant', 'text': 'Thông tin vừa trả lời'}], 'last_calendar_event_id': str(uuid4())}, self.now)
            context = json.loads(client.return_value.chat.completions.create.call_args.kwargs['messages'][1]['content'])
        self.assertEqual(context['recent'][0]['text'], 'Thông tin vừa trả lời')
        self.assertIn('last_calendar_event_id', context)

    def test_listed_events_carry_the_number_the_student_sees(self):
        listed = [{'id': 'a', 'title': 'Khám răng'}, {'id': 'b', 'title': 'Đá bóng'}]
        with patch.object(task_intents, 'OpenAI') as client:
            client.return_value.chat.completions.create.return_value.choices[0].message.content = '{"action":"advisory"}'
            task_intents.semantic_extract('Bỏ buổi thứ hai', {'listed': listed}, self.now)
            context = json.loads(client.return_value.chat.completions.create.call_args.kwargs['messages'][1]['content'])
        self.assertEqual([(item['index'], item['title']) for item in context['listed_events']], [(1, 'Khám răng'), (2, 'Đá bóng')])
        self.assertNotIn('index', listed[0])  # the stored list is not modified

    def test_advisory_is_remembered_and_replayed_without_reclassification(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(chat_store, 'DB_PATH', Path(directory) / 'chat.sqlite3'):
            request = ChatRequest(question='Thông tin môn đó thế nào?', session_id=uuid4(), request_id=uuid4())
            response = reply('Thông tin tham khảo')
            agent = TaskAgent()
            agent.remember_advisory(request, response)
            with patch.object(task_intents, 'extract') as extract:
                repeated = agent.handle(request)
            extract.assert_not_called()
            self.assertEqual(repeated, response)
            self.assertEqual(len(chat_store.get_state(str(request.session_id))['history']), 2)

    def test_advisory_followup_uses_semantic_topic_for_retrieval(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(chat_store, 'DB_PATH', Path(directory) / 'chat.sqlite3'):
            request = ChatRequest(question='Còn trường hợp đó thì sao?', session_id=uuid4(), request_id=uuid4())
            with patch.object(task_intents, 'extract', return_value=Intent(action='advisory', query='Điều kiện xét tốt nghiệp khi còn thiếu học phần')):
                self.assertIsNone(TaskAgent().handle(request))
            self.assertEqual(TaskAgent().advisory_question(request), 'Điều kiện xét tốt nghiệp khi còn thiếu học phần')


if __name__ == '__main__':
    unittest.main()
