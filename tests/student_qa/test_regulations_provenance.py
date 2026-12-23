from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.contracts.regulations import RegulationSearchInput
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
from app.schemas import Citation, RetrievalMode
from app.skill_runtime.student_qa.regulations.search import RegulationsSearchTool


class GraphWithoutSources:
    def query(self, question):
        return "Tổng hợp từ chỉ mục GraphRAG.", None


class RegulationsProvenanceTests(unittest.TestCase):
    def test_graph_summary_has_no_fabricated_citation(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "regulation.md"
            path.write_text("# Điều 1\n\nCác quy định về phúc tra điểm học phần nộp tại khoa quản lý học phần.\n", encoding="utf-8")
            tool = RegulationsSearchTool(LinearGraphRetriever(Path(temp)), GraphWithoutSources())
            result = tool.search(RegulationSearchInput(query="So sánh các quy định", mode=RetrievalMode.LOCAL))
        self.assertIn("Tổng hợp từ chỉ mục GraphRAG.", result.context)
        self.assertEqual([citation.source for citation in result.citations], ["regulation.md"])
        self.assertNotIn("GraphRAG", result.citations[0].excerpt)
        self.assertTrue(result.retrieval.graph)
        self.assertIn("chưa có nguồn kiểm chứng", result.retrieval.graph_message)

    def test_hybrid_keeps_linear_citations_separate_from_graph_summary(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "regulation.md"
            path.write_text("# Điều 1\n\nQuy định phúc tra điểm học phần được nộp tại khoa quản lý học phần.\n", encoding="utf-8")
            tool = RegulationsSearchTool(LinearGraphRetriever(Path(temp)), GraphWithoutSources())
            result = tool.search(RegulationSearchInput(query="phúc tra điểm", mode=RetrievalMode.HYBRID))
        self.assertTrue(result.citations)
        self.assertEqual(result.citations[0].source, "regulation.md")
        self.assertEqual(result.citations[0].retriever, "linear")
        self.assertIn("chưa có nguồn kiểm chứng", result.retrieval.graph_message)

    def test_extended_citation_fields_are_optional_for_existing_callers(self):
        citation = Citation(id="1", source="a.md", section="Điều 1", excerpt="Nội dung", score=1.0)
        self.assertIsNone(citation.article)
        self.assertEqual(citation.retriever, "linear")


if __name__ == "__main__":
    unittest.main()
