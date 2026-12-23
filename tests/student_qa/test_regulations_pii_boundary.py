from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from app.contracts.regulations import RegulationSearchInput, RegulationSearchResult
from app.core.pii import redact_user_data, redact_user_text
from app.schemas import Citation, RetrievalMode, RetrievalStatus
from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings


class RegulationPIIBoundaryTests(unittest.TestCase):
    def test_nested_model_payload_uses_same_redaction_rule(self):
        payload = {"recent": [{"text": "MSSV 2026123456"}], "attachment": "Gửi tới sv@example.edu.vn",
                   "count": 2}
        safe = redact_user_data(payload)
        self.assertNotIn("2026123456", safe["recent"][0]["text"])
        self.assertNotIn("sv@example.edu.vn", safe["attachment"])
        self.assertEqual(safe["count"], 2)

    def test_user_question_and_extracted_attachment_are_redacted(self):
        text = ("MSSV 2026123456, số +84(0)24 3869 3108, email sv@example.edu.vn, "
                "mật khẩu: bí_mật_123, token=secret123456789.\n"
                "Nội dung tệp đính kèm: Liên hệ 0912 345 678, Nguyễn Văn An.")
        safe = redact_user_text(text)
        for private in ("2026123456", "+84(0)24 3869 3108", "sv@example.edu.vn",
                        "bí_mật_123", "secret123456789", "0912 345 678", "Nguyễn Văn An"):
            self.assertNotIn(private, safe)
        self.assertIn("[email đã che]", safe)
        self.assertIn("[số điện thoại đã che]", safe)
        self.assertEqual(redact_user_text("+84(0)24 3869 3108"), "[số điện thoại đã che]")

    def test_corpus_contact_reaches_model_and_citation_is_unchanged(self):
        with TemporaryDirectory() as temp:
            service = StudentAdvisoryService(AppSettings(input_dir=Path(temp), graph_enabled=False))
            citation = Citation(id="public-1", source="kb_13_ren_luyen__thamkhao_04.md",
                                section="Đời sống và rèn luyện",
                                excerpt="Email ctsv@hust.edu.vn, điện thoại +84(0)24 3869 3108.", score=4.5)
            search_result = RegulationSearchResult(
                query="Liên hệ CTSV", citations=[citation], context=citation.excerpt,
                retrieval=RetrievalStatus(linear=True, graph=False,
                                          selected_mode=RetrievalMode.LINEAR,
                                          selection_reason="test"),
            )
            captured = {}

            def fake_create(*args, **kwargs):
                captured["prompt"] = kwargs["messages"][-1]["content"]
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Đã tìm thấy."))])

            fake_client = SimpleNamespace(chat=SimpleNamespace(
                completions=SimpleNamespace(create=fake_create)))
            with patch.object(service.regulations_tool, "search", return_value=search_result), patch(
                "app.skill_runtime.student_qa.service.OpenAI", return_value=fake_client
            ), patch.object(type(service.config), "deepseek_api_key", property(lambda _: "test-key")):
                response = service.answer("MSSV 2026123456, email sv@example.edu.vn: liên hệ CTSV?",
                                          RetrievalMode.LINEAR)

        self.assertNotIn("2026123456", captured["prompt"])
        self.assertNotIn("sv@example.edu.vn", captured["prompt"])
        self.assertIn("ctsv@hust.edu.vn", captured["prompt"])
        self.assertIn("+84(0)24 3869 3108", captured["prompt"])
        self.assertEqual(response.citations, [citation])

    def test_graph_query_redacts_user_identifiers_before_external_retrieval(self):
        with TemporaryDirectory() as temp:
            (Path(temp) / "kb.md").write_text("# Học phí\nSinh viên có MSSV đóng học phí theo học kỳ.\n", encoding="utf-8")
            service = StudentAdvisoryService(AppSettings(input_dir=Path(temp), graph_enabled=False))
            with patch.object(service.graph, "query", return_value=(None, "test")) as graph_query:
                service.regulations_tool.search(RegulationSearchInput(
                    query="MSSV 2026123456 hỏi học phí", mode=RetrievalMode.LOCAL,
                ))
        self.assertNotIn("2026123456", graph_query.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
