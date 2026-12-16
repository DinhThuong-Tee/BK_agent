"""Unaccented BM25, self-rebuilding vector index, and GraphRAG kept in a child process."""
import subprocess
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import numpy as np

from app.core.settings import AppSettings
from app.skill_runtime.student_qa.regulations.embedding_index import build_index, load_index
from app.skill_runtime.student_qa.regulations.hybrid_retrieval import HybridRegulationRetriever
from app.skill_runtime.student_qa.regulations.graphrag_adapter import MicrosoftGraphRAGAdapter
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever, Passage, RetrievedPassage
from app.skill_runtime.student_qa.service import StudentAdvisoryService


def corpus(tmp_path: Path) -> Path:
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "bao_luu.md").write_text(
        "# Bảo lưu\n\n## Thủ tục bảo lưu\n\nSinh viên xin bảo lưu kết quả học tập nộp đơn tại phòng 109 nhà C1.\n",
        encoding="utf-8")
    (folder / "ho_so.md").write_text(
        "# Hồ sơ\n\n## Hồ sơ nhập học\n\nHồ sơ bao gồm giấy báo, bản sao học bạ và ảnh; bao gồm cả lệ phí.\n",
        encoding="utf-8")
    (folder / "hoc_phi.md").write_text(
        "# Học phí\n\n## Mức học phí\n\nHọc phí K68 được tính theo tín chỉ và thông báo mỗi học kỳ.\n",
        encoding="utf-8")
    return folder


def test_unaccented_question_finds_the_accented_passage(tmp_path):
    retriever = LinearGraphRetriever(corpus(tmp_path))
    assert retriever.search("thu tuc xin bao luu nop o dau", 1)[0].passage.source == "bao_luu.md"
    assert retriever.search("hoc phi k68", 1)[0].passage.source == "hoc_phi.md"


def test_accented_question_keeps_exact_matching(tmp_path):
    retriever = LinearGraphRetriever(corpus(tmp_path))
    # Exact words: "bao gồm" is not "bảo lưu".
    assert retriever.search("Hồ sơ bao gồm những gì?", 1)[0].passage.source == "ho_so.md"
    assert retriever.search("Thủ tục bảo lưu", 1)[0].passage.source == "bao_luu.md"


def test_same_top_result_with_or_without_diacritics(tmp_path):
    retriever = LinearGraphRetriever(corpus(tmp_path))
    for accented, plain in (("Thủ tục bảo lưu nộp ở đâu", "thu tuc bao luu nop o dau"),
                            ("Mức học phí K68", "muc hoc phi k68")):
        assert retriever.search(accented, 1)[0].passage.id == retriever.search(plain, 1)[0].passage.id


def test_restore_diacritics_from_corpus_word_pairs(tmp_path):
    retriever = LinearGraphRetriever(corpus(tmp_path))
    assert retriever.restore_diacritics("thu tuc bao luu?") == "thủ tục bảo lưu?"
    assert retriever.restore_diacritics("ho so bao gom") == "hồ sơ bao gồm"      # pairs decide "bao"
    assert retriever.restore_diacritics("Thủ tục bảo lưu") == "Thủ tục bảo lưu"  # accented: untouched
    # Partly accented: only the bare word the corpus always writes with diacritics changes (skills review B).
    assert retriever.restore_diacritics("Thủ tục bảo luu") == "Thủ tục bảo lưu"
    assert retriever.restore_diacritics("Hồ sơ bao gồm") == "Hồ sơ bao gồm"      # "bao" is a word of its own


def test_search_tool_searches_with_restored_question(tmp_path):
    service = StudentAdvisoryService(AppSettings(root=tmp_path, input_dir=corpus(tmp_path),
                                                 output_dir=tmp_path / "out", graph_enabled=False))
    from app.contracts.regulations import RegulationSearchInput
    from app.schemas import RetrievalMode
    result = service.regulations_tool.search(RegulationSearchInput(query="thu tuc bao luu nop o dau",
                                                                   mode=RetrievalMode.LINEAR))
    assert result.citations[0].source == "bao_luu.md"


class FakeBM25:
    def __init__(self, texts):
        self.passages = [Passage(text, text + ".md", "Mục", text, Counter(), set()) for text in texts]

    def search(self, question, limit):
        return [RetrievedPassage(passage, 1.0) for passage in self.passages[:limit]]


class FakeEmbedding:
    dimension = 384

    def encode_passages(self, texts):
        vectors = np.zeros((len(texts), 384), dtype=np.float32)
        vectors[:, 0] = 1
        return vectors

    def encode_query(self, question):
        vector = np.zeros(384, dtype=np.float32)
        vector[0] = 1
        return vector


def test_stale_index_rebuilds_itself_when_allowed(tmp_path):
    path = tmp_path / "index.npz"
    build_index(path, FakeBM25("AB").passages, FakeEmbedding())
    grown = FakeBM25("ABC")
    hybrid = HybridRegulationRetriever(grown, path, enabled=True, embedder=FakeEmbedding(), auto_build=True)
    # A question never waits for the rebuild (review F035): it gets BM25 while a background thread rebuilds.
    assert [item.score_kind for item in hybrid.search("q", 3)] == ["bm25"] * 3
    hybrid._rebuild_thread.join(30)
    assert [item.score_kind for item in hybrid.search("q", 3)] == ["rrf"] * 3
    assert load_index(path, grown.passages).ids == ("A", "B", "C")


def test_stale_index_without_auto_build_falls_back_and_leaves_the_file(tmp_path):
    path = tmp_path / "index.npz"
    build_index(path, FakeBM25("AB").passages, FakeEmbedding())
    before = path.read_bytes()
    hybrid = HybridRegulationRetriever(FakeBM25("ABC"), path, enabled=True, embedder=FakeEmbedding())
    assert hybrid.search("q", 3) == hybrid.bm25.search("q", 3)          # the BM25 result
    assert path.read_bytes() == before
    assert hybrid.warm() is False


def test_hybrid_is_always_on_and_only_the_real_corpus_may_rebuild(tmp_path):
    assert AppSettings().embedding_hybrid_enabled is True
    assert AppSettings().regulations_context_variant == "a3"
    config = AppSettings(root=tmp_path, input_dir=corpus(tmp_path), output_dir=tmp_path / "out",
                         graph_enabled=False)
    assert StudentAdvisoryService(config).retriever.auto_build is False
    real = StudentAdvisoryService(AppSettings(graph_enabled=False))
    assert real.retriever.enabled is True and real.retriever.auto_build is True


def test_test_corpora_never_touch_the_shared_index(tmp_path):
    shared = AppSettings().embedding_index_path
    stamp = shared.stat().st_mtime_ns if shared.exists() else None
    service = StudentAdvisoryService(AppSettings(root=tmp_path, input_dir=corpus(tmp_path),
                                                 output_dir=tmp_path / "out", graph_enabled=False))
    service.retriever.search("thu tuc bao luu", 3)
    assert (shared.stat().st_mtime_ns if shared.exists() else None) == stamp


def graph_adapter(tmp_path):
    output = tmp_path / "output"
    output.mkdir()
    (output / "entities.parquet").write_bytes(b"x")
    return MicrosoftGraphRAGAdapter(tmp_path, output, True)


def test_graph_query_runs_the_cli_in_a_child_process(tmp_path):
    adapter = graph_adapter(tmp_path)
    done = subprocess.CompletedProcess([], 0, stdout="Phòng 109 nhà C1\n", stderr="")
    with patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value="graphrag"), \
         patch("app.skill_runtime.student_qa.regulations.graphrag_adapter.subprocess.run", return_value=done) as run:
        assert adapter.query("bảo lưu nộp ở đâu") == ("Phòng 109 nhà C1", None)
    assert run.call_args.kwargs["timeout"] == 45
    assert adapter.warm() is False


def test_app_never_imports_graphrag_or_litellm():
    """Loaded in the app, litellm deadlocked the worker at exit and froze uvicorn --reload (16/11/2026)."""
    code = ("import sys; import app.main; from app.main import service; service.warm(); "
            "bad = [m for m in sys.modules if m.split('.')[0] in ('graphrag', 'litellm', 'graphrag_llm')]; "
            "print(bad); sys.exit(1 if bad else 0)")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stdout + result.stderr[-2000:]
