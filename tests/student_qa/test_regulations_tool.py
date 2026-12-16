from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.schemas import RetrievalMode
from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings
from app.contracts.regulations import RegulationSearchInput


class RegulationsToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        root = Path(self.temp.name)
        self.input_dir = root / "input"
        self.input_dir.mkdir()
        (self.input_dir / "sample-regulation.md").write_text(
            "# HUST Thủ tục\n\n## Phúc tra điểm\n\n"
            "Sinh viên trao đổi với giảng viên trước, sau đó nộp đơn cho khoa quản lý học phần.\n\n"
            "## Hạn nộp\n\nĐơn cần nộp trong thời hạn theo hướng dẫn của đơn vị.\n",
            encoding="utf-8",
        )
        self.root = root

    def tearDown(self):
        self.temp.cleanup()

    def service(self) -> StudentAdvisoryService:
        config = AppSettings(
            root=self.root,
            input_dir=self.input_dir,
            output_dir=self.root / "output",
            linear_top_k=4,
            graph_enabled=False,
        )
        return StudentAdvisoryService(config)

    def test_tool_returns_evidence_and_source_citations(self):
        service = self.service()
        result = service.regulations_tool.search(RegulationSearchInput(
            query="Đơn phúc tra nộp ở đâu?", mode=RetrievalMode.LINEAR,
        ))

        self.assertTrue(result.context)
        self.assertTrue(result.citations)
        self.assertEqual(result.citations[0].source, "sample-regulation.md")
        self.assertEqual(result.retrieval.selected_mode, RetrievalMode.LINEAR)
        self.assertFalse(result.retrieval.graph)

    def test_answer_uses_the_tool_context(self):
        service = self.service()
        observed = {}

        def generate(question, context, previous=None):
            observed["call"] = (question, context, previous)
            return "Trả lời dựa trên nguồn", "test-model"

        service._generate = generate
        question = "Đơn phúc tra điểm nộp ở đâu?"
        response = service.answer(question, RetrievalMode.AUTO)
        searched = service.regulations_tool.search(RegulationSearchInput(query=question, mode=RetrievalMode.AUTO))

        self.assertEqual(observed["call"], (question, searched.context, None))
        self.assertEqual([c.id for c in response.citations], [c.id for c in searched.citations])


if __name__ == "__main__":
    unittest.main()
