import json
import os
import sys
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from app.skill_runtime.student_qa.telemetry import record_regulations_trace, redact_regulation_question


class FakeObservation:
    def __init__(self, calls):
        self.calls = calls

    def update(self, **kwargs):
        self.calls.append(kwargs)


class FakeClient:
    def __init__(self):
        self.calls = []

    @contextmanager
    def start_as_current_observation(self, **kwargs):
        self.calls.append(kwargs)
        yield FakeObservation(self.calls)


class RegulationsTelemetryTests(unittest.TestCase):
    def test_question_allowlist_removes_identifiers(self):
        value = redact_regulation_question(
            'Nguyễn Văn An 2026123456 email an@example.com: Đơn phúc tra điểm nộp ở đâu? Mật khẩu Secret123'
        )
        self.assertIn('phúc', value)
        self.assertNotIn('Nguyễn', value)
        self.assertNotIn('2026123456', value)
        self.assertNotIn('example', value)
        self.assertNotIn('Secret123', value)

    def test_trace_sends_only_allowlisted_question_and_metadata(self):
        client = FakeClient()
        message = SimpleNamespace(
            content='private attachment contents and password Secret123',
            tool_calls=[{'name': 'search_regulations', 'args': {'query': 'private@example.com'}}],
            usage_metadata={'input_tokens': 12, 'output_tokens': 5},
        )
        with patch.dict(os.environ, {'LANGFUSE_ENABLED': 'true', 'LANGFUSE_PUBLIC_KEY': 'fake-public',
                                     'LANGFUSE_SECRET_KEY': 'fake-secret'}), \
             patch.dict(sys.modules, {'langfuse': SimpleNamespace(get_client=lambda: client)}):
            record_regulations_trace('Đơn phúc tra của Nguyễn Văn An 2026123456?', 'linear',
                                     [message], 12.5, 'test-model')
        sent = json.dumps(client.calls, ensure_ascii=False)
        self.assertEqual(len(client.calls), 4)
        self.assertIn('search_regulations', sent)
        self.assertIn('"input": 12', sent)
        for secret in ('Nguyễn', '2026123456', 'private@example.com', 'private attachment', 'Secret123', 'fake-secret'):
            self.assertNotIn(secret, sent)

    def test_trace_is_off_without_cloud_keys(self):
        with patch.dict(os.environ, {'LANGFUSE_ENABLED': 'true', 'LANGFUSE_PUBLIC_KEY': '',
                                     'LANGFUSE_SECRET_KEY': ''}):
            record_regulations_trace('Một câu hỏi', 'linear', [], 1, 'model')


if __name__ == '__main__':
    unittest.main()
