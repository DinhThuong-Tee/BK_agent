from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings
from scripts.eval_regulations import evaluate_case, load_cases


class RegulationsClarificationEvalTests(unittest.TestCase):
    def test_optional_clarification_label_is_validated(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'cases.jsonl'
            case = {
                'id': 'clarify', 'question': 'Which regulation applies?', 'mode': 'linear',
                'acceptable_sources': [], 'expected_sections': [],
                'category': 'test', 'unanswerable': False,
                'expected_answer': 'Ask for the relevant cohort.',
                'expect_clarification': 'yes',
            }
            path.write_text(json.dumps(case), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'expect_clarification'):
                load_cases(path)

    def test_current_tool_does_not_claim_to_ask_a_clarifying_question(self):
        with TemporaryDirectory() as temp:
            service = StudentAdvisoryService(AppSettings(input_dir=Path(temp), graph_enabled=False))
            row = evaluate_case(service, {
                'id': 'clarify', 'question': 'Which cohort?', 'mode': 'linear',
                'acceptable_sources': [], 'expected_sections': [],
                'category': 'test', 'unanswerable': False,
                'expect_clarification': True,
            })
        self.assertTrue(row['clarification_expected'])
        self.assertFalse(row['clarification_requested'])
        self.assertFalse(row['clarification_correct'])


if __name__ == '__main__':
    unittest.main()
