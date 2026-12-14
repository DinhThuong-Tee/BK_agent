"""Regression cases for the offline clarification screen; no model calls."""
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from app.schemas import RetrievalMode
from scripts.eval_regulations import (
    _asked_clarification_fields, _asks_for_cohort_and_program,
    _reports_insufficient_information, evaluate_case,
)


class ClarificationDetectorTests(unittest.TestCase):
    def test_saved_answers_previously_missed_by_the_screen(self):
        # Verbatim requests from the saved answers; these are addressed to the user.
        requests = {
            "ng_clarify_01_after": (
                "Để xác định đúng mức, em cho biết **khóa và chương trình đào tạo** "
                "đang theo học; đồng thời tra **phụ lục chuẩn ngoại ngữ của khóa/chương trình hiện hành**."
            ),
            "ng_clarify_02_after": (
                "Nếu em cho biết **chương trình, khóa và học kỳ dự kiến đăng ký ĐATN**, "
                "mình có thể hướng dẫn đúng phạm vi cần kiểm tra."
            ),
            "ng_clarify_03_after": (
                "Để xác định đúng mức của em, em cần cho biết:\n"
                "1. **Khóa của em** (ví dụ K71 hay khóa khác), và  \n"
                "2. **CTĐT/ngành hoặc nhóm CTĐT** em đang học."
            ),
            "ng004_before": (
                "Anh/chị cho em biết thêm 2 thông tin:\n"
                "1. Khóa của em (ví dụ K71, K70…)\n"
                "2. Ngành/CTĐT em đang học, và ngoại ngữ chuẩn đầu ra là tiếng Anh hay ngôn ngữ khác"
            ),
            "ng004_after": (
                "Để xác định mức riêng, em cần cho biết:\n"
                "1. Khóa của em;\n2. CTĐT/ngành;\n"
                "3. Ngoại ngữ chuẩn đầu ra, nếu không phải tiếng Anh."
            ),
        }
        for name, answer in requests.items():
            with self.subTest(name=name):
                self.assertEqual(_asked_clarification_fields(answer), (True, True))

    def test_saved_ng_clarify_04_before_and_insufficient_only_are_distinct(self):
        # The saved answer *does* ask for both fields, although the old screen missed it.
        saved_request = (
            "Chưa thể kết luận chứng chỉ tiếng Nhật N3 của em đã đạt chuẩn ngoại ngữ đầu ra "
            "hay chưa, vì còn thiếu thông tin. Em cho mình biết thêm:\n\n"
            "1. **Khóa của em** (ví dụ K71, K72…).\n"
            "2. **Chương trình đào tạo/mã CTĐT** của em — đặc biệt CTĐT đó có chuẩn "
            "đầu ra là **tiếng Nhật** hay tiếng Anh."
        )
        self.assertEqual(_asked_clarification_fields(saved_request), (True, True))
        insufficient_only = "Chưa đủ thông tin để kết luận N3 đạt chuẩn theo khóa và CTĐT."
        self.assertEqual(_asked_clarification_fields(insufficient_only), (False, False))
        self.assertTrue(_reports_insufficient_information(insufficient_only))

        # Both can pass ng_clarify_04, but only the first passes by asking.
        result = SimpleNamespace(
            citations=[], context="", retrieval=SimpleNamespace(selected_mode=RetrievalMode.LINEAR)
        )
        service = SimpleNamespace(
            regulations_tool=SimpleNamespace(search=lambda _: result),
            linear=SimpleNamespace(passages=[]),
        )
        case = {
            "id": "ng_clarify_04", "question": "N3 có đạt chuẩn không?", "mode": "linear",
            "category": "test", "acceptable_sources": [], "expected_sections": [],
            "unanswerable": False, "expected_answer": "Cần đối chiếu phụ lục",
            "expect_clarification": True, "accept_insufficient_information": True,
        }
        rows = []
        for answer in (saved_request, insufficient_only):
            fake = SimpleNamespace(answer=answer, generated_by="deepseek")
            with patch("scripts.eval_regulations._answer_via_service", return_value=(fake, {})):
                rows.append(evaluate_case(service, case, with_model=True))
        asked, exception = rows
        self.assertTrue(asked["clarification_correct"])
        self.assertTrue(asked["clarification_requested"])
        self.assertTrue(asked["clarification_complete"])
        self.assertTrue(exception["clarification_correct"])
        self.assertFalse(exception["clarification_requested"])
        self.assertFalse(exception["clarification_complete"])
        self.assertTrue(exception["insufficient_information_reported"])

    def test_independent_negative_controls(self):
        # Each expectation is about a request addressed to this user, not a topic mention.
        controls = {
            "negated_request": (
                "Không cần cho biết khóa và chương trình đào tạo; đã có đủ dữ kiện.",
                (False, False),
            ),
            "quoted_other_person": (
                'Cố vấn từng hỏi: “Bạn cho biết khóa và CTĐT của mình?” '
                "Đây là lời trích, không phải câu hỏi dành cho em.",
                (False, False),
            ),
            "explanatory_list": (
                "Bạn vui lòng cho biết mục cần tư vấn:\n"
                "- Quy định phụ thuộc khóa và CTĐT.\n"
                "- Phụ lục nêu điều kiện khác.",
                (False, False),
            ),
            "complete_answer": (
                "Với khóa K71 và chương trình Khoa học máy tính, bản năm 2026 áp dụng.",
                (False, False),
            ),
            "only_cohort_requested": (
                "Bạn học khóa nào? Chương trình đã được ghi trong câu hỏi.",
                (True, False),
            ),
            "unrelated_question": (
                "Bạn có muốn xem lịch học tuần tới không?",
                (False, False),
            ),
        }
        for name, (answer, expected) in controls.items():
            with self.subTest(name=name):
                self.assertEqual(_asked_clarification_fields(answer), expected)
                self.assertFalse(_asks_for_cohort_and_program(answer))


if __name__ == "__main__":
    unittest.main()
