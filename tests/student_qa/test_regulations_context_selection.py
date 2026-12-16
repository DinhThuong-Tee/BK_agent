"""Context/citation split remains opt-in and cites only supplied passages."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.skill_runtime.student_qa.regulations.embedding_index import build_index
from app.skill_runtime.student_qa.regulations.hybrid_retrieval import HybridRegulationRetriever
from app.skill_runtime.student_qa.regulations.retrieval import RetrievedPassage
from app.schemas import RetrievalMode
from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings
from app.skill_runtime.student_qa.regulations.context_selection import select_regulation_passages
from scripts.eval_regulations_context import score_selection
from tests.student_qa.test_hybrid_retrieval import FakeBM25, FakeEmbedding


class RankedRetriever:
    def __init__(self, results):
        self.results = results
        self.calls = []

    def search(self, question, limit):
        self.calls.append((question, limit))
        return self.results[:limit]


def _ids(results):
    return [item.passage.id for item in results]


def _assert_subset(selection):
    assert set(_ids(selection.citations)) <= set(_ids(selection.context))


def test_off_and_hybrid_disabled_keep_exact_legacy_result():
    bm25 = FakeBM25()
    ranked = RankedRetriever(bm25.results)
    for variant, enabled in (("off", False), ("off", True), ("a", False), ("a2", False)):
        selection = select_regulation_passages("q", ranked, bm25, 4,
                                               variant=variant, hybrid_enabled=enabled)
        assert selection.context == bm25.results
        assert selection.citations is selection.context
        assert selection.variant == "off"
        _assert_subset(selection)
    assert ranked.calls == [("q", 4)] * 4

    rrf = [RetrievedPassage(item.passage, .03, "rrf") for item in reversed(bm25.results)]
    ranked_rrf = RankedRetriever(rrf)
    old_hybrid = select_regulation_passages("q", ranked_rrf, bm25, 4,
                                            variant="off", hybrid_enabled=True)
    assert old_hybrid.context == rrf
    assert old_hybrid.citations is old_hybrid.context
    assert ranked_rrf.calls == [("q", 4)]


def test_a_intersects_by_id_and_keeps_bm25_order_and_scores():
    bm25 = FakeBM25()
    rrf = RankedRetriever([RetrievedPassage(bm25.passages[i], .03, "rrf")
                           for i in (2, 3)])
    a = select_regulation_passages("q", rrf, bm25, 6, variant="a", hybrid_enabled=True)
    assert _ids(a.context) == ["C", "D"]
    assert _ids(a.citations) == ["C"]
    assert a.bm25_overlap == 1 and a.bm25_candidates == 3
    assert a.citations[0].score == bm25.results[2].score
    _assert_subset(a)

    a6 = select_regulation_passages("q", rrf, bm25, 6, variant="a",
                                    hybrid_enabled=True, bm25_citation_limit=6)
    assert _ids(a6.citations) == ["C", "D"]
    _assert_subset(a6)


def test_empty_intersection_falls_back_as_a_whole_and_a2_uses_rrf_scores():
    bm25 = FakeBM25()
    rrf = RankedRetriever([RetrievedPassage(bm25.passages[3], .03, "rrf")])
    a = select_regulation_passages("q", rrf, bm25, 6, variant="a", hybrid_enabled=True)
    assert a.fallback_reason == "empty_intersection"
    assert _ids(a.context) == ["A", "B", "C", "D"]
    assert _ids(a.citations) == ["A", "B", "C"]
    _assert_subset(a)
    a2 = select_regulation_passages("q", rrf, bm25, 6, variant="a2", hybrid_enabled=True)
    assert _ids(a2.context) == _ids(a2.citations) == ["D"]
    assert a2.citations[0].score_kind == "rrf"
    _assert_subset(a2)


def test_a3_cites_entire_rrf_context_with_same_order_and_scores():
    bm25 = FakeBM25()
    rrf_results = [RetrievedPassage(item.passage, .03 - index * .001, "rrf")
                   for index, item in enumerate(reversed(bm25.results))]
    selected = select_regulation_passages(
        "q", RankedRetriever(rrf_results), bm25, 6,
        variant="a3", hybrid_enabled=True,
    )
    assert selected.context is selected.citations
    assert selected.citations == rrf_results
    assert _ids(selected.citations) == ["D", "C", "B", "A"]
    assert [item.score for item in selected.citations] == [item.score for item in rrf_results]
    assert all(item.score_kind == "rrf" for item in selected.citations)
    _assert_subset(selected)


def test_a3_off_and_missing_index_or_model_keep_bm25_fallback():
    bm25 = FakeBM25()
    off = select_regulation_passages(
        "q", RankedRetriever(bm25.results), bm25, 6,
        variant="a3", hybrid_enabled=False,
    )
    assert off.context is off.citations
    assert off.context == bm25.results
    assert off.variant == "off"
    with TemporaryDirectory() as folder:
        index = Path(folder) / "index.npz"
        for index_exists in (False, True):
            if index_exists:
                build_index(index, bm25.passages, FakeEmbedding())
            retriever = HybridRegulationRetriever(
                bm25, index, enabled=True, model_dir=Path(folder) / "absent")
            selected = select_regulation_passages(
                "q", retriever, bm25, 6, variant="a3", hybrid_enabled=True)
            assert selected.fallback_reason == "hybrid_unavailable"
            assert selected.context == bm25.results
            # A3 cites every passage the model reads, also in the BM25 fallback (skills review #6).
            assert selected.citations == bm25.results
            _assert_subset(selected)


def test_missing_index_and_model_fall_back_to_bm25_pair():
    bm25 = FakeBM25()
    with TemporaryDirectory() as folder:
        index = Path(folder) / "index.npz"
        for variant in ("a", "a2"):
            missing_index = HybridRegulationRetriever(bm25, index, enabled=True)
            selected = select_regulation_passages("q", missing_index, bm25, 6,
                                                  variant=variant, hybrid_enabled=True)
            assert selected.fallback_reason == "hybrid_unavailable"
            assert selected.context == bm25.results
            assert selected.citations == bm25.results[:3]
            _assert_subset(selected)

        build_index(index, bm25.passages, FakeEmbedding())
        missing_model = HybridRegulationRetriever(
            bm25, index, enabled=True, model_dir=Path(folder) / "absent")
        selected = select_regulation_passages("q", missing_model, bm25, 6,
                                              variant="a", hybrid_enabled=True)
        assert selected.fallback_reason == "hybrid_unavailable"
        assert selected.context == bm25.results
        assert selected.citations == bm25.results[:3]
        _assert_subset(selected)


def test_tool_and_service_use_same_selection_without_model_or_network(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "sample.md").write_text(
        "# Quy chế\n\n## Điểm\n\nĐiểm học phần được tính theo quy định hiện hành và thông báo của trường.\n\n"
        "## Học kỳ\n\nSinh viên theo dõi thông báo trong từng học kỳ và chương trình đào tạo.\n\n"
        "## Liên hệ\n\nSinh viên liên hệ đơn vị phụ trách để xác nhận thông tin cụ thể.\n",
        encoding="utf-8",
    )
    responses = []
    contexts = []
    for _ in range(2):  # the same service twice: answers are deterministic
        service = StudentAdvisoryService(AppSettings(
            root=tmp_path, input_dir=corpus, output_dir=tmp_path / "unused-output",
            graph_enabled=False,
            embedding_hybrid_enabled=True, regulations_context_variant="a",
        ))
        passages = service.linear.passages
        hybrid_results = [RetrievedPassage(item, .03 - i * .001, "rrf")
                          for i, item in enumerate(reversed(passages))]
        with patch.object(service.retriever, "search", return_value=hybrid_results), \
                patch.object(service, "_generate", return_value=("Đáp án giả", "fake")) as generate:
            responses.append(service.answer("điểm học phần", RetrievalMode.LINEAR))
            contexts.append(generate.call_args.args[1])
    assert responses[0].model_dump() == responses[1].model_dump()
    assert contexts[0] == contexts[1]
    for response, context in zip(responses, contexts):
        assert 0 < len(response.citations) <= 3
        normalized_context = " ".join(context.split())
        assert all(" ".join(citation.excerpt.split()) in normalized_context
                   for citation in response.citations)


def test_eval_scores_context_and_citations_as_separate_sets():
    bm25 = FakeBM25()
    selected = select_regulation_passages(
        "q", RankedRetriever([RetrievedPassage(bm25.passages[3], .03, "rrf"),
                              RetrievedPassage(bm25.passages[0], .02, "rrf")]),
        bm25, 6, variant="a", hybrid_enabled=True,
    )
    scores = score_selection({"acceptable_sources": ["D.md"],
                              "expected_sections": ["Mục"]}, selected)
    assert scores["context"]["source_hit"] == 1
    assert scores["citation"]["source_hit"] == 0
    assert scores["context"]["section_hit"] == scores["citation"]["section_hit"] == 1


def test_a3_tool_and_direct_service_share_six_rrf_citations(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "sample.md").write_text(
        "# Rules\n\n## One\n" + "First passage about registration. " * 12 + "\n\n"
        "## Two\n" + "Second passage about registration. " * 12 + "\n\n"
        "## Three\n" + "Third passage about registration. " * 12 + "\n",
        encoding="utf-8",
    )
    outputs = []
    for _ in range(2):  # the same service twice: answers are deterministic
        service = StudentAdvisoryService(AppSettings(
            root=tmp_path, input_dir=corpus, output_dir=tmp_path / "unused-output",
            graph_enabled=False,
            embedding_hybrid_enabled=True, regulations_context_variant="a3",
        ))
        hybrid_results = [RetrievedPassage(item, .03 - i * .001, "rrf")
                          for i, item in enumerate(reversed(service.linear.passages))]
        with patch.object(service.retriever, "search", return_value=hybrid_results), \
                patch.object(service, "_generate", return_value=("fake", "fake")) as generate:
            outputs.append((service.answer("registration", RetrievalMode.LINEAR),
                            generate.call_args.args[1], hybrid_results))
    assert outputs[0][0].model_dump() == outputs[1][0].model_dump()
    assert outputs[0][1] == outputs[1][1]
    for response, context, expected in outputs:
        assert [citation.id for citation in response.citations] == _ids(expected)
        assert [citation.score for citation in response.citations] == [item.score for item in expected]
        assert all(citation.retriever == "hybrid" for citation in response.citations)
        assert all(" ".join(citation.excerpt.split()) in " ".join(context.split())
                   for citation in response.citations)
