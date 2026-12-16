from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings
from scripts.eval_regulations import (
    _asked_clarification_fields, _reports_insufficient_information, evaluate_case, load_cases,
)


ROOT = Path(__file__).resolve().parents[2]


class ExtendedClarificationEvalTests(unittest.TestCase):
    def test_real_cases_include_clarifications_and_controls(self):
        cases = load_cases(ROOT / "evals/regulations/real.jsonl")
        selected = {case["id"]: case for case in cases if case["id"].startswith("ng_clarify_")
                    or case["id"].startswith("ng_control_")}
        self.assertEqual(len(cases), 82)
        self.assertEqual(len(selected), 8)
        self.assertTrue(all(selected[f"ng_clarify_0{i}"]["expect_clarification"] for i in range(1, 5)))
        self.assertTrue(all(not selected[f"ng_control_0{i}"]["expect_clarification"] for i in range(1, 5)))

    def test_detects_requested_fields_and_insufficient_information(self):
        self.assertEqual(_asked_clarification_fields("Bạn cho biết khóa và CTĐT của mình?"), (True, True))
        self.assertEqual(_asked_clarification_fields("Bạn học khóa nào?"), (True, False))
        self.assertEqual(_asked_clarification_fields("Quy định phụ thuộc khóa và chương trình."), (False, False))
        self.assertTrue(_reports_insufficient_information("Chưa đủ thông tin để kết luận N3 đạt chuẩn."))

    def test_explanatory_mention_is_not_a_direct_clarifying_request(self):
        answer = ("Nguồn cho biết chuẩn phụ thuộc khóa và chương trình. "
                  "Khi hỏi đơn vị đào tạo, nên nêu rõ chương trình và khóa của em.")
        self.assertEqual(_asked_clarification_fields(answer), (False, False))
        self.assertEqual(_asked_clarification_fields("Em cần cung cấp: khóa và CTĐT của mình."),
                         (True, True))

    def test_request_intro_applies_to_bulleted_fields_in_same_block(self):
        answer = "Để tra đúng, em cho mình biết thêm:\n- Chương trình đào tạo của em\n- Khóa của em"
        self.assertEqual(_asked_clarification_fields(answer), (True, True))

    def test_control_flags_redundant_question_and_n3_accepts_uncertainty(self):
        with TemporaryDirectory() as temp:
            service = StudentAdvisoryService(AppSettings(input_dir=Path(temp), graph_enabled=False))
            base = {"id": "control", "question": "Quy định nào?", "mode": "linear",
                    "category": "test", "acceptable_sources": [], "expected_sections": [],
                    "unanswerable": False, "expected_answer": "Quy định năm 2026"}
            asking = SimpleNamespace(answer="Bạn học khóa nào?", generated_by="deepseek")
            with patch("scripts.eval_regulations._answer_via_service", return_value=(asking, {})):
                row = evaluate_case(service, {**base, "expect_clarification": False}, with_model=True)
            self.assertTrue(row["clarification_requested"])
            self.assertFalse(row["clarification_correct"])

            uncertain = SimpleNamespace(answer="Chưa đủ thông tin để kết luận N3 đạt chuẩn.",
                                        generated_by="deepseek")
            with patch("scripts.eval_regulations._answer_via_service", return_value=(uncertain, {})):
                row = evaluate_case(service, {**base, "id": "n3", "expect_clarification": True,
                                              "accept_insufficient_information": True}, with_model=True)
            self.assertFalse(row["clarification_requested"])
            self.assertTrue(row["clarification_correct"])


if __name__ == "__main__":
    unittest.main()
