import os
from unittest.mock import patch
import unittest

from app.core.settings import AppSettings


class ModelConfigTests(unittest.TestCase):
    def test_single_provider_is_the_default(self):
        with patch.dict(os.environ, {
            'DEEPSEEK_API_KEY': 'fake-common-key',
            'INTENT_API_KEY': '', 'INTENT_BASE_URL': '', 'INTENT_MODEL': '', 'ADVISORY_MODEL': '',
        }):
            settings = AppSettings(deepseek_model='common-model', deepseek_base_url='https://common.example/v1')
            self.assertEqual(settings.intent_model, 'common-model')
            self.assertEqual(settings.advisory_model, 'common-model')
            self.assertEqual(settings.intent_base_url, 'https://common.example/v1')
            self.assertEqual(settings.intent_api_key, 'fake-common-key')

    def test_separate_intent_provider_does_not_change_answer_provider(self):
        with patch.dict(os.environ, {
            'DEEPSEEK_API_KEY': 'fake-answer-key', 'INTENT_API_KEY': 'fake-intent-key',
            'INTENT_BASE_URL': 'https://intent.example/v1', 'INTENT_MODEL': 'intent-model',
            'ADVISORY_MODEL': '',
        }):
            settings = AppSettings(deepseek_model='answer-model', deepseek_base_url='https://answer.example/v1')
            self.assertEqual(settings.intent_model, 'intent-model')
            self.assertEqual(settings.intent_api_key, 'fake-intent-key')
            self.assertEqual(settings.advisory_model, 'answer-model')

    def test_key_is_not_reused_across_different_endpoints(self):
        with patch.dict(os.environ, {
            'DEEPSEEK_API_KEY': 'fake-answer-key', 'INTENT_API_KEY': '',
            'INTENT_BASE_URL': 'https://intent.example/v1',
        }):
            settings = AppSettings(deepseek_base_url='https://answer.example/v1')
            self.assertIsNone(settings.intent_api_key)


if __name__ == '__main__':
    unittest.main()
