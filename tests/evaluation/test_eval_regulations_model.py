from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings
from app.core.pii import redact_user_text
from app.contracts.regulations import RegulationSearchResult
from app.schemas import RetrievalMode, RetrievalStatus
from scripts.eval_regulations import (
    _answer_via_service, _asks_for_cohort_and_program, _outside_evidence, _refuses, _rule_check,
    evaluate_case,
)
from scripts import eval_regulations_holdout_pair as pair


class RegulationModelEvalTests(unittest.TestCase):
    def test_contact_details_are_removed_from_user_text(self):
        original = "Liên hệ chuyên viên Nguyễn Kim Huệ, abc@example.edu.vn, 0912 345 678. "
        original += "Đơn do Trần Minh Anh ký, mã 2025001234."
        redacted = redact_user_text(original)
        for private in ("Nguyễn Kim Huệ", "Trần Minh Anh", "abc@example.edu.vn",
                        "0912 345 678", "2025001234"):
            self.assertNotIn(private, redacted)

    def test_rule_screen_requires_points_and_numbers(self):
        case = {"expected_answer": "Nộp trong 7 ngày; không áp dụng với thi vấn đáp"}
        good = _rule_check("Nộp trong 7 ngày, không áp dụng với thi vấn đáp.", case)
        bad = _rule_check("Nộp trong 10 ngày.", case)
        self.assertFalse(good["needs_human_review"])
        self.assertTrue(bad["needs_human_review"])
        self.assertEqual(bad["missing_numbers"], ["7"])

    def test_refusal_and_clarification_are_scored_separately(self):
        self.assertTrue(_refuses("Chưa tìm thấy trong tài liệu hiện có."))
        self.assertTrue(_refuses("Ngữ cảnh chưa nêu điều kiện cụ thể; không đủ để suy ra."))
        self.assertFalse(_refuses("Bạn cần nộp tại khoa."))
        self.assertTrue(_asks_for_cohort_and_program("Bạn học khóa nào và chương trình đào tạo nào?"))
        self.assertFalse(_asks_for_cohort_and_program("Chuẩn khác nhau theo khóa và chương trình."))

    def test_refusal_detects_missing_evidence_wording_after_normalization(self):
        for answer in (
            "Ngữ cảnh hiện có **không nêu** mức học phí mỗi tín chỉ.",
            "Chưa đủ thông tin để nêu mức CPA cụ thể.",
            "Tài liệu không chứa thông tin về thực đơn hôm nay.",
            "Mức này không có trong tài liệu đã cung cấp.",
            "Tôi chưa thể đưa ra con số cụ thể từ các đoạn hiện có.",
            "Không thể trả lời chính xác khi thiếu phụ lục áp dụng.",
        ):
            with self.subTest(answer=answer):
                self.assertTrue(_refuses(answer))
        for answer in (
            "Mức học phí là 500.000 đồng mỗi tín chỉ.",
            "Quy chế nêu đầy đủ điều kiện đăng ký học phần.",
        ):
            with self.subTest(answer=answer):
                self.assertFalse(_refuses(answer))

    def test_model_row_uses_existing_search_and_captured_usage(self):
        with TemporaryDirectory() as temp:
            service = StudentAdvisoryService(AppSettings(input_dir=Path(temp), graph_enabled=False))
            case = {"id": "trial", "question": "Điều kiện?", "mode": "linear", "category": "test",
                    "acceptable_sources": [], "expected_sections": [], "unanswerable": False,
                    "expected_answer": "Nộp trong 7 ngày"}
            fake = SimpleNamespace(answer="Nộp trong 7 ngày.", generated_by="deepseek")
            with patch("scripts.eval_regulations._answer_via_service",
                       return_value=(fake, {"input_tokens": 100, "output_tokens": 20})):
                row = evaluate_case(service, case, with_model=True,
                                    input_price_per_million=1, output_price_per_million=2)
        self.assertEqual(row["model_tokens"], 120)
        self.assertEqual(row["model_cost_usd"], 0.00014)
        self.assertFalse(row["needs_human_review"])

    def test_service_prompt_is_redacted_and_usage_is_recorded(self):
        with TemporaryDirectory() as temp:
            service = StudentAdvisoryService(AppSettings(input_dir=Path(temp), graph_enabled=False))
            result = RegulationSearchResult(
                query="Thủ tục?", citations=[],
                context="Liên hệ đầu mối công khai qua ctsv@hust.edu.vn.",
                retrieval=RetrievalStatus(linear=True, graph=False,
                                          selected_mode=RetrievalMode.LINEAR,
                                          selection_reason="test"),
            )
            captured = {}

            def fake_create(*args, **kwargs):
                captured["prompt"] = kwargs["messages"][-1]["content"]
                return SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content="Trả lời kiểm thử"))],
                    usage=SimpleNamespace(prompt_tokens=40, completion_tokens=10),
                )

            def fake_client(*args, **kwargs):
                return SimpleNamespace(chat=SimpleNamespace(
                    completions=SimpleNamespace(create=fake_create)))

            with patch("scripts.eval_regulations.OpenAI", fake_client), patch.object(
                type(service.config), "deepseek_api_key", property(lambda _: "test-key")
            ):
                response, usage = _answer_via_service(
                    service, "Thủ tục? Liên hệ chuyên viên Nguyễn Kim Huệ qua abc@example.edu.vn.",
                    RetrievalMode.LINEAR, result,
                )

        self.assertEqual(response.answer, "Trả lời kiểm thử")
        self.assertEqual(usage, {"input_tokens": 40, "output_tokens": 10})
        self.assertIn("Thủ tục?", captured["prompt"])
        self.assertNotIn("Nguyễn Kim Huệ", captured["prompt"])
        self.assertNotIn("abc@example.edu.vn", captured["prompt"])

    def test_outside_evidence_flags_numbers_and_unseen_phrase(self):
        flagged = _outside_evidence("Điều 99 cho phép học thử 10 ngày.",
                                    "Quy chế chỉ nêu tiếp nhận tạm thời 7 ngày.")
        self.assertEqual(len(flagged), 1)
        self.assertEqual(flagged[0]["numbers_not_in_source"], ["10", "99"])
        self.assertIn("Điều 99", flagged[0]["legal_refs_not_in_source"])
        self.assertIn("học thử", flagged[0]["keyword_phrases_not_in_source"])

    def test_model_diagnostics_capture_finish_and_reasoning_tokens(self):
        with TemporaryDirectory() as temp:
            service = StudentAdvisoryService(AppSettings(input_dir=Path(temp), graph_enabled=False))
            result = RegulationSearchResult(
                query="Thủ tục?", citations=[], context="Quy trình hiện hành.",
                retrieval=RetrievalStatus(linear=True, graph=False,
                                          selected_mode=RetrievalMode.LINEAR,
                                          selection_reason="test"),
            )
            details = SimpleNamespace(reasoning_tokens=100,
                                      model_dump=lambda **_: {"reasoning_tokens": 100, "text_tokens": 20})
            raw = SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="", reasoning_content=""),
                                         finish_reason="length")],
                usage=SimpleNamespace(prompt_tokens=40, completion_tokens=120,
                                      completion_tokens_details=details),
            )
            client = SimpleNamespace(chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda *_, **__: raw)))
            diagnostics = {}
            with patch("scripts.eval_regulations.OpenAI", return_value=client), patch.object(
                type(service.config), "deepseek_api_key", property(lambda _: "test-key")
            ), self.assertLogs("app.skill_runtime.student_qa.service", level="WARNING"):
                _, usage = _answer_via_service(service, "Thủ tục?", RetrievalMode.LINEAR,
                                               result, diagnostics=diagnostics)

        self.assertEqual(usage, {"input_tokens": 40, "output_tokens": 120})
        self.assertEqual(diagnostics["finish_reason"], "length")
        self.assertEqual(diagnostics["model_content_length"], 0)
        self.assertEqual(diagnostics["reasoning_tokens"], 100)
        self.assertEqual(diagnostics["completion_token_details"],
                         {"reasoning_tokens": 100, "text_tokens": 20})

    def test_pair_evaluator_overrides_only_actual_sdk_max_tokens(self):
        with TemporaryDirectory() as temp:
            service = StudentAdvisoryService(AppSettings(
                input_dir=Path(temp), graph_enabled=False))
            result = RegulationSearchResult(
                query="Synthetic question", citations=[], context="Synthetic evidence.",
                retrieval=RetrievalStatus(linear=True, graph=False,
                                          selected_mode=RetrievalMode.LINEAR,
                                          selection_reason="test"),
            )
            case = {"id": "synthetic", "question": "Synthetic question", "mode": "linear",
                    "category": "test", "acceptable_sources": [], "expected_sections": [],
                    "expected_answer": "Synthetic answer", "unanswerable": False}
            sent = []
            details = SimpleNamespace(reasoning_tokens=200,
                                      model_dump=lambda **_: {"reasoning_tokens": 200})

            def fake_create(*args, **kwargs):
                sent.append(kwargs["max_tokens"])
                return SimpleNamespace(
                    choices=[SimpleNamespace(
                        message=SimpleNamespace(content="Synthetic answer", reasoning_content=""),
                        finish_reason="stop")],
                    usage=SimpleNamespace(prompt_tokens=100, completion_tokens=220,
                                          completion_tokens_details=details),
                )

            def fake_client(*args, **kwargs):
                return SimpleNamespace(chat=SimpleNamespace(
                    completions=SimpleNamespace(create=fake_create)))

            # The app default is pinned below the pair override so the override stays visible.
            with patch("scripts.eval_regulations.OpenAI", fake_client), patch.object(
                type(service.config), "deepseek_api_key", property(lambda _: "test-key")
            ), patch.dict("os.environ", {"ADVISORY_MAX_TOKENS": "1600"}):
                _answer_via_service(service, case["question"], RetrievalMode.LINEAR, result)
                bm25_row = pair._model_answer(service, case, result, max_tokens=4000)
                a3_service = StudentAdvisoryService(AppSettings(
                    input_dir=Path(temp), graph_enabled=False,
                    embedding_hybrid_enabled=True, regulations_context_variant="a3"))
                a3_row = pair._model_answer(a3_service, case, result, max_tokens=4000)

        assert sent == [1600, 4000, 4000]
        for row in (bm25_row, a3_row):
            assert row["model_diagnostics"]["sdk_max_tokens"] == 4000
            assert row["model_diagnostics"]["request_parameters"]["max_tokens"] == 4000
            assert row["model_diagnostics"]["reasoning_tokens"] == 200
            assert row["model_input_tokens"] == 100 and row["model_output_tokens"] == 220


if __name__ == "__main__":
    unittest.main()
