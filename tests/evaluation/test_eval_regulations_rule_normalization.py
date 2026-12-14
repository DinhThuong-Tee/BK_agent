import unittest

from scripts.eval_regulations import _normalize, _rule_check, _rule_numbers


class RegulationRuleNormalizationTests(unittest.TestCase):
    def test_markdown_whitespace_and_decimal_comma(self):
        self.assertEqual(_normalize("  **Trọng số**  0,5\nđến   0.8  "), "trong so 0.5 den 0.8")
        case = {"expected_answer": "Trọng số từ 0,5 đến 0,8"}
        result = _rule_check("**Trọng số** từ 0.5 đến 0.8.", case)
        self.assertFalse(result["needs_human_review"])
        self.assertEqual(result["missing_numbers"], [])

    def test_dates_times_and_list_numbers_are_not_required_numbers(self):
        expected = "- 1. Nộp lúc 09:00 ngày 01/10/2026 trong đợt 2; hoàn tất trong 7 ngày"
        self.assertEqual(_rule_numbers(expected), {"7"})
        result = _rule_check("Nộp và hoàn tất trong 7 ngày.", {"expected_answer": expected})
        self.assertEqual(result["missing_numbers"], [])

    def test_quantities_still_required(self):
        result = _rule_check("Nộp trong 10 ngày.", {"expected_answer": "Nộp trong 7 ngày"})
        self.assertEqual(result["missing_numbers"], ["7"])
        self.assertTrue(result["needs_human_review"])

    def test_code_tokens_survive_punctuation(self):
        result = _rule_check("Mã **IT-TN** được đăng ký.",
                             {"expected_answer": "IT-TN"})
        self.assertFalse(result["needs_human_review"])

    def test_redacted_public_contact_does_not_pass_from_generic_words(self):
        result = _rule_check("Cách đóng học phí: liên hệ đầu mối qua email [email đã che].",
                             {"expected_answer": "Cách đóng học phí: abc@hust.edu.vn"})
        self.assertTrue(result["needs_human_review"])

    def test_example_account_requires_domain_but_not_example_username(self):
        result = _rule_check("Tài khoản Office 365 do HUST cấp, dạng @sis.hust.edu.vn.",
                             {"expected_answer": "Tài khoản Office 365 do HUST cấp, ví dụ dạng khoa.nb123@sis.hust.edu.vn"})
        self.assertFalse(result["needs_human_review"])

    def test_grade_table_can_match_prose_with_same_values(self):
        result = _rule_check("| Điểm chữ | Điểm hệ 4 |\n| B | 3.0 |\n| F | 0.0 |",
                             {"expected_answer": "B = 3,0; F = 0,0"})
        self.assertFalse(result["needs_human_review"])


if __name__ == "__main__":
    unittest.main()
