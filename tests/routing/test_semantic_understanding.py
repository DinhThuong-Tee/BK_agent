import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import chat_store
from app.core.tasks.task_agent import TaskAgent, reply
from app.schemas import ChatRequest
from app.core.tasks.intent_schema import Intent
from tests.agent.fake_writer import intent_is
from tests.agent.fake_writer import deciding


class SemanticUnderstandingTests(unittest.TestCase):
    now = datetime.fromisoformat('2026-10-23T12:00:00+07:00')

    def setUp(self):
        config = patch.dict(os.environ, {'INTENT_LOCAL_FAST_PATH': 'false', 'DEEPSEEK_API_KEY': 'fake-unit-test-key', 'INTENT_MODEL': 'fake-primary', 'INTENT_FALLBACK_MODELS': ''})
        config.start(); self.addCleanup(config.stop)

    def test_null_non_slot_fields_use_defaults_but_dates_stay_unknown(self):
        intent = Intent.model_validate({'action': 'calendar_add', 'events': [{'title': 'Hẹn', 'day': None, 'start': None, 'room': None, 'reminder_minutes': None, 'weekdays': None}], 'registrations': None, 'query': None})
        self.assertEqual(intent.registrations, [])
        self.assertEqual(intent.query, '')
        self.assertEqual(intent.events[0].room, '')
        self.assertEqual(intent.events[0].reminder_minutes, 15)
        self.assertIsNone(intent.events[0].day)
        telegram = Intent.model_validate({'action': 'calendar_add', 'calendar_provider': 'local', 'events': [{'title': 'Hẹn', 'reminder_methods': []}]})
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

    def test_advisory_is_remembered_and_replayed_without_reclassification(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(chat_store, 'DB_PATH', Path(directory) / 'chat.sqlite3'):
            request = ChatRequest(question='Thông tin môn đó thế nào?', session_id=uuid4(), request_id=uuid4())
            response = reply('Thông tin tham khảo')
            agent = TaskAgent()
            agent.remember_advisory(request, response)
            with deciding() as model:
                repeated = agent.handle(request)
            model.assert_not_called()
            self.assertEqual(repeated, response)
            self.assertEqual(len(chat_store.get_state(str(request.session_id))['history']), 2)

if __name__ == '__main__':
    unittest.main()
