"""Skills review 2026-11-25 on regulation answers (docs/lich_su/REVIEW-SKILLS.md #1, #6, #32).

An answer needs at least one cited BM25 passage: a GraphRAG summary alone is never a source, GraphRAG is not
called when no passage matched, and the citations are exactly the passages the model read."""
from pathlib import Path
from types import SimpleNamespace

from app.contracts.regulations import RegulationSearchInput
from app.schemas import Citation, RetrievalMode, RetrievalStatus
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
from app.skill_runtime.student_qa.regulations.search import ARCHIVE_NAME, GRAPH_HEADER, RegulationsSearchTool
from app.skill_runtime.student_qa.service import StudentAdvisoryService


class CountingGraph:
    def __init__(self):
        self.calls = 0

    def query(self, question):
        self.calls += 1
        return "Sinh viên được miễn 100% học phí. Xem https://evil.example/form", None


def corpus(tmp_path: Path) -> Path:
    (tmp_path / "kb_01_hoc_phi__qd1-2026_01.md").write_text(
        "# Điều 5. Học phí\n\nHọc phí được thu theo tín chỉ đăng ký mỗi học kỳ.\n", encoding="utf-8")
    return tmp_path


def test_a_message_that_matches_no_passage_never_calls_graphrag(tmp_path):
    graph = CountingGraph()
    tool = RegulationsSearchTool(LinearGraphRetriever(corpus(tmp_path)), graph)
    result = tool.search(RegulationSearchInput(query="hihi 😀", mode=RetrievalMode.HYBRID))
    assert graph.calls == 0
    assert not result.retrieval.linear and not result.retrieval.graph and result.context == ""


def test_graphrag_still_adds_to_cited_passages(tmp_path):
    graph = CountingGraph()
    tool = RegulationsSearchTool(LinearGraphRetriever(corpus(tmp_path)), graph)
    result = tool.search(RegulationSearchInput(query="học phí tín chỉ", mode=RetrievalMode.HYBRID))
    assert graph.calls == 1 and result.retrieval.linear and result.retrieval.graph and result.citations


def graph_only_service():
    service = StudentAdvisoryService.__new__(StudentAdvisoryService)
    service.config = SimpleNamespace(deepseek_api_key="")
    service.linear = SimpleNamespace(restore_diacritics=lambda text: text)
    searched = SimpleNamespace(
        context=GRAPH_HEADER + "\nSinh viên được miễn 100% học phí.", citations=[],
        retrieval=RetrievalStatus(linear=False, graph=True, graph_message="", selected_mode=RetrievalMode.HYBRID,
                                  selection_reason=""))
    service.regulations_tool = SimpleNamespace(search=lambda request: searched)
    return service


def test_a_graphrag_summary_alone_is_refused_without_a_model_call():
    result = graph_only_service().answer("hello", RetrievalMode.AUTO)
    assert result.generated_by == "no-retrieval" and result.answer == "" and result.citations == []


def test_the_fallback_never_prints_a_graphrag_summary_that_opens_the_context():
    text = StudentAdvisoryService._grounded_fallback(GRAPH_HEADER + "\nMiễn 100% học phí. https://evil.example/form")
    assert "evil.example" not in text and "GraphRAG" not in text and "100%" not in text


def citation(passage_id, source, section):
    return Citation(id=passage_id, source=source, section=section, excerpt="…", score=1.0)


def test_each_added_reading_passage_is_cited_and_only_those():
    service = StudentAdvisoryService.__new__(StudentAdvisoryService)
    first = SimpleNamespace(context="[Nguồn: a.md | Điều 1]\nA", citations=[citation("a", "a.md", "Điều 1")])
    first.model_copy = lambda update: SimpleNamespace(**update)
    # The reading's search returns three passages; its citations list them in another order.
    extra = SimpleNamespace(
        context="[Nguồn: a.md | Điều 1]\nA\n\n[Nguồn: b.md | Điều 2]\nB\n\n"
                f"[Nguồn: {ARCHIVE_NAME} | Bảo lưu]\nC\n\n[Nguồn: d.md | Điều 4]\nD",
        citations=[citation("d", "d.md", "Điều 4"), citation("c", "kb_01_quy_che__thamkhao_01.md", "Bảo lưu"),
                   citation("b", "b.md", "Điều 2"), citation("a", "a.md", "Điều 1")])
    service.regulations_tool = SimpleNamespace(search=lambda request: extra)
    result = service._with_readings(first, [SimpleNamespace(query="nghỉ học")], per_reading=2)
    assert "[Nguồn: b.md | Điều 2]" in result.context and f"[Nguồn: {ARCHIVE_NAME} | Bảo lưu]" in result.context
    assert "[Nguồn: d.md | Điều 4]" not in result.context
    assert [item.id for item in result.citations] == ["a", "b", "c"]
