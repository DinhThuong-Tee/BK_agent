"""Fixes from the 18/11/2026 system review (reports/system_review_2026-11-18.md), student Q&A part."""
import json
import re
import subprocess
import threading
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import yaml

from app.contracts.regulations import RegulationSearchInput
from app.core import progress
from app.core.progress import reporting_to
from app.core.settings import AppSettings
from app.schemas import RetrievalMode
from app.skill_runtime.student_qa import service as service_module
from app.skill_runtime.student_qa.links import restore_links
from app.skill_runtime.student_qa.regulations import embedding_model, graphrag_adapter, retrieval
from app.skill_runtime.student_qa.regulations.embedding_index import build_index
from app.skill_runtime.student_qa.regulations.embedding_model import EmbeddingModelError, LocalE5Embedding
from app.skill_runtime.student_qa.regulations.hybrid_retrieval import HybridRegulationRetriever
from app.skill_runtime.student_qa.regulations.graphrag_adapter import MicrosoftGraphRAGAdapter, graph_child_env
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever, Passage, RetrievedPassage
from app.skill_runtime.student_qa.regulations.search import GRAPH_HEADER, RegulationsSearchTool, wants_form
from app.skill_runtime.student_qa.service import TRUNCATED_NOTE, StudentAdvisoryService

ROOT = Path(__file__).resolve().parents[2]


def corpus(tmp_path: Path) -> Path:
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "bao_luu.md").write_text(
        "# Bảo lưu\n\n## Thủ tục bảo lưu\n\nSinh viên xin bảo lưu kết quả học tập nộp đơn tại phòng 109 nhà C1.\n",
        encoding="utf-8")
    (folder / "hoc_phi.md").write_text(
        "# Học phí\n\n## Mức học phí\n\nHọc phí K68 được tính theo tín chỉ và thông báo mỗi học kỳ.\n",
        encoding="utf-8")
    return folder


def unit(first, second):
    vector = np.zeros(384, dtype=np.float32)
    vector[:2] = (first, second)
    return vector / np.linalg.norm(vector)


class FakeBM25:
    """BM25 stand-in: the given order, or nothing."""

    def __init__(self, sources, hits=True):
        self.passages = [Passage(source.split(".")[0], source, "Mục", source.split(".")[0], Counter(), set())
                         for source in sources]
        self.hits = hits

    def search(self, question, limit):
        return [RetrievedPassage(p, 10.0 - i) for i, p in enumerate(self.passages)][:limit] if self.hits else []


class FakeEmbedding:
    dimension = 384

    def __init__(self, vectors, query=(1, 0)):
        self.vectors, self.query, self.queries, self.loads = vectors, query, 0, 0

    def encode_passages(self, texts):
        return np.stack([unit(*self.vectors[text]) for text in texts])

    def encode_query(self, question):
        self.queries += 1
        return unit(*self.query)

    def _load(self):
        self.loads += 1


# --- F009: no word of the question in the regulations -> empty retrieval, no paid model call ----------------------
def test_hybrid_is_empty_when_bm25_finds_nothing(tmp_path):
    bm25 = FakeBM25(["kb_01_a.md", "kb_01_b.md"], hits=False)
    embedder = FakeEmbedding({"kb_01_a": (1, 0), "kb_01_b": (0, 1)})
    build_index(tmp_path / "i.npz", bm25.passages, embedder)
    hybrid = HybridRegulationRetriever(bm25, tmp_path / "i.npz", enabled=True, embedder=embedder)
    assert hybrid.search("xyzzy qwerty", 6) == []
    assert embedder.queries == 0


# --- F012: the postgraduate rule on the vector side ----------------------------------------------------------------
def test_postgraduate_chunk_is_demoted_on_the_vector_side_too(tmp_path):
    bm25 = FakeBM25(["kb_05_a.md", "kb_05_b.md", "kb_05_c.md", "kb_33_p.md"])
    embedder = FakeEmbedding({"kb_05_a": (.6, .8), "kb_05_b": (.56, .83), "kb_05_c": (.52, .85), "kb_33_p": (1, 0)})
    build_index(tmp_path / "i.npz", bm25.passages, embedder)
    hybrid = HybridRegulationRetriever(bm25, tmp_path / "i.npz", enabled=True, embedder=embedder)
    undergraduate = [item.passage.id for item in hybrid.search("điều kiện bảo lưu", 2)]
    postgraduate = [item.passage.id for item in hybrid.search("học viên thạc sĩ bảo lưu", 2)]
    assert "kb_33_p" not in undergraduate
    assert "kb_33_p" in postgraduate


# --- F035: a question never waits for another thread's load or rebuild ---------------------------------------------
def test_search_uses_bm25_while_the_index_is_loading(tmp_path):
    bm25 = FakeBM25(["kb_01_a.md", "kb_01_b.md"])
    embedder = FakeEmbedding({"kb_01_a": (1, 0), "kb_01_b": (0, 1)})
    build_index(tmp_path / "i.npz", bm25.passages, embedder)
    hybrid = HybridRegulationRetriever(bm25, tmp_path / "i.npz", enabled=True, embedder=embedder)
    with hybrid._lock:  # another thread is loading
        result = hybrid.search("q", 2)
    assert [item.score_kind for item in result] == ["bm25", "bm25"]
    assert {item.score_kind for item in hybrid.search("q", 2)} == {"rrf"}


# --- F034: warm loads the model itself and reports a broken one ----------------------------------------------------
def test_warm_loads_the_model_and_reports_a_broken_one(tmp_path):
    bm25 = FakeBM25(["kb_01_a.md"])
    embedder = FakeEmbedding({"kb_01_a": (1, 0)})
    build_index(tmp_path / "i.npz", bm25.passages, embedder)
    assert HybridRegulationRetriever(bm25, tmp_path / "i.npz", enabled=True, embedder=embedder).warm() is True
    assert embedder.loads == 1
    broken = FakeEmbedding({"kb_01_a": (1, 0)})
    broken._load = MagicMock(side_effect=EmbeddingModelError("missing"))
    assert HybridRegulationRetriever(bm25, tmp_path / "i.npz", enabled=True, embedder=broken).warm() is False


# --- F013: a failed model load is remembered; the 470 MB file is hashed once ---------------------------------------
def test_failed_model_load_is_remembered_and_hashed_once(tmp_path, monkeypatch):
    hashed = []
    monkeypatch.setattr(embedding_model, "verify_model_sha256", lambda path: hashed.append(path))
    monkeypatch.setattr("tokenizers.Tokenizer.from_file", MagicMock())

    class Fail(Exception):  # onnxruntime's own exception type, not a RuntimeError
        pass

    import onnxruntime
    session = MagicMock(side_effect=Fail("bad allocation"))
    monkeypatch.setattr(onnxruntime, "InferenceSession", session)
    model = LocalE5Embedding(tmp_path)
    for _ in range(3):
        with pytest.raises(EmbeddingModelError):
            model._load()
    assert len(hashed) == 1 and session.call_count == 1
    model._failed_at -= embedding_model.LOAD_RETRY_SECONDS + 1  # the wait is over: tried again, not re-hashed
    with pytest.raises(EmbeddingModelError):
        model._load()
    assert len(hashed) == 1 and session.call_count == 2


# --- F011: "đơn giá" and "dồn" are not form requests ---------------------------------------------------------------
@pytest.mark.parametrize("question", ["Đơn giá học phí mỗi tín chỉ là bao nhiêu?", "học phí bị dồn sang kỳ sau không",
                                      "don gia hoc phi k68"])
def test_unit_price_and_piling_up_are_not_form_requests(question):
    assert not wants_form(question)


@pytest.mark.parametrize("question", ["bạn có đơn bảo lưu không", "ban co don bao luu khong", "Nộp đơn xin thôi học"])
def test_form_requests_still_found(question):
    assert wants_form(question)


# --- F010: an unaccented earlier topic keeps its words in an accented follow-up search ------------------------------
def test_follow_up_restores_the_unaccented_earlier_topic(tmp_path):
    service = StudentAdvisoryService(AppSettings(root=tmp_path, input_dir=corpus(tmp_path),
                                                 output_dir=tmp_path / "out", graph_enabled=False))
    searched = []
    real = service.regulations_tool.search
    with patch.object(service.regulations_tool, "search", side_effect=lambda r: searched.append(r.query) or real(r)), \
         patch.object(service, "_generate", return_value=("ok", "deepseek")):
        response = service.answer("Còn K68 thì sao?", RetrievalMode.LINEAR, previous="thu tuc bao luu")
    assert "bảo lưu" in searched[0]
    assert response.citations[0].source == "bao_luu.md"


# --- F085: a pasted page is searched by its first words only ------------------------------------------------------
def test_long_question_is_capped(tmp_path):
    retriever = LinearGraphRetriever(corpus(tmp_path))
    head = " ".join(["bảo lưu"] * (retriever_cap := retrieval.MAX_QUERY_WORDS // 2))
    assert retriever_cap * 2 == retrieval.MAX_QUERY_WORDS
    assert retriever.search(head + " học phí" * 2000, 2) == retriever.search(head, 2)


# --- F046, F048, F087, F140, F083: the GraphRAG child process --------------------------------------------------------
def graph_adapter(tmp_path):
    output = tmp_path / "output"
    output.mkdir(exist_ok=True)
    (output / "entities.parquet").write_bytes(b"x")
    return MicrosoftGraphRAGAdapter(tmp_path, output, True)


ENGLISH = re.compile(r"\b(?:is|not|was|the|after|seconds|disabled|installed)\b")


def test_graph_failures_give_vietnamese_messages_and_never_raise(tmp_path):
    adapter = graph_adapter(tmp_path)
    messages = [MicrosoftGraphRAGAdapter(tmp_path, tmp_path / "o", False).query("q")[1],
                MicrosoftGraphRAGAdapter(tmp_path, tmp_path / "missing", True).query("q")[1]]
    with patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value=None):
        messages.append(adapter.query("q")[1])
    with patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value="graphrag"):
        for error in (subprocess.TimeoutExpired("graphrag", 45), FileNotFoundError("graphrag"), PermissionError()):
            with patch.object(graphrag_adapter, "_run_cancellable", side_effect=error):
                context, message = adapter.query("q")
            assert context is None
            messages.append(message)
    assert all(message and "GraphRAG" in message and not ENGLISH.search(message) for message in messages)
    assert graphrag_adapter._GRAPH_SLOTS._value == graphrag_adapter.GRAPH_MAX_CONCURRENT  # every slot given back


def test_graph_queries_are_bounded(tmp_path, monkeypatch):
    adapter = graph_adapter(tmp_path)
    monkeypatch.setattr(graphrag_adapter, "_GRAPH_SLOTS", threading.BoundedSemaphore(1))
    monkeypatch.setattr(graphrag_adapter, "GRAPH_QUEUE_SECONDS", 0.01)
    graphrag_adapter._GRAPH_SLOTS.acquire()  # one query is running
    with patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value="graphrag"), \
         patch.object(graphrag_adapter, "_run_cancellable") as run:
        assert adapter.query("q") == (None, MicrosoftGraphRAGAdapter.BUSY)
    run.assert_not_called()


def test_graph_child_gets_only_the_variables_it_needs(tmp_path, monkeypatch):
    (tmp_path / "settings.yaml").write_text("api_key: ${MY_GRAPH_KEY}\n", encoding="utf-8")
    monkeypatch.setenv("MY_GRAPH_KEY", "k1")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "secret")
    monkeypatch.setenv("CHAT_DATABASE_URL", "postgres://secret")
    env = graph_child_env(tmp_path)
    assert env["MY_GRAPH_KEY"] == "k1" and env["PYTHONUTF8"] == "1" and "PATH" in {k.upper() for k in env}
    assert "secret" not in json.dumps(env)
    adapter = graph_adapter(tmp_path)
    done = subprocess.CompletedProcess([], 0, stdout="ok\n", stderr="")
    with patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value="graphrag"), \
         patch.object(graphrag_adapter, "_run_cancellable", return_value=done) as run:
        adapter.query("q")
    assert "TELEGRAM_BOT_TOKEN" not in run.call_args.args[2]["env"]


def test_real_settings_keys_reach_the_graph_child():
    named = re.findall(r"\$\{(\w+)\}", (ROOT / "settings.yaml").read_text(encoding="utf-8"))
    with patch.dict("os.environ", {name: "x" for name in named}):
        env = {key.upper() for key in graph_child_env(ROOT)}
    assert {name.upper() for name in named} <= env


def test_hybrid_search_survives_a_graph_timeout(tmp_path):
    service = StudentAdvisoryService(AppSettings(root=tmp_path, input_dir=corpus(tmp_path),
                                                 output_dir=tmp_path / "output", graph_enabled=True))
    service.graph = graph_adapter(tmp_path)
    service.regulations_tool.graph = service.graph
    with patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value="graphrag"), \
         patch.object(graphrag_adapter, "_run_cancellable", side_effect=subprocess.TimeoutExpired("graphrag", 45)):
        result = service.regulations_tool.search(RegulationSearchInput(query="thủ tục bảo lưu",
                                                                       mode=RetrievalMode.HYBRID))
    assert result.retrieval.linear and not result.retrieval.graph
    assert result.retrieval.graph_message == MicrosoftGraphRAGAdapter.TIMED_OUT
    assert result.citations[0].source == "bao_luu.md"


# --- F128: the GraphRAG summary is marked unchecked and loses its record ids --------------------------------------
def test_graph_block_is_labelled_and_record_ids_removed(tmp_path):
    graph = SimpleNamespace(query=lambda q: ("Nộp tại phòng 109 [Data: Sources (15, 16); Entities (5, +more)].", None))
    tool = RegulationsSearchTool(LinearGraphRetriever(corpus(tmp_path)), graph)
    result = tool.search(RegulationSearchInput(query="thủ tục bảo lưu", mode=RetrievalMode.HYBRID))
    assert GRAPH_HEADER in result.context and "chưa đối chiếu" in GRAPH_HEADER
    assert "[Data:" not in result.context and "Nộp tại phòng 109." in result.context
    prompt = (ROOT / "prompts" / "local_search_system_prompt.txt").read_text(encoding="utf-8")
    assert "incorporating any relevant general knowledge" not in prompt


# --- F091: a link only in a passage header is restored ------------------------------------------------------------
def test_header_only_link_is_restored():
    url = "https://ctt.hust.edu.vn/Nguyen%20Quoc%20Dat/bieu-mau"
    context = f"[Nguồn: kb_17_x.md | Biểu mẫu | Trang: {url}]\nĐơn xin nghỉ học tạm thời."
    assert restore_links("Xem [trang](https://ctt.hust.edu.vn/Nguyen Quoc Dat/bieu-mau).", context) == \
        f"Xem [trang]({url})."


# --- F092: the answer without a model -----------------------------------------------------------------------------
def test_grounded_fallback_hides_internal_codes_and_cuts_by_passage():
    passage = "Sinh viên nộp đơn tại phòng 109 nhà C1. " * 22  # ~900 characters
    context = "\n\n".join([
        "[Nguồn: kb_05_bao_luu__qd5445-2025_03.md | Điều 16 — Nghỉ học tạm thời | Trang: https://ctt.hust.edu.vn/a]\n"
        "> Nguồn: qd5445-2025; DA_DOI_CHIEU.\n" + passage,
        "[Nguồn: Tài liệu tổng hợp tham khảo (chưa đối chiếu với văn bản gốc của Trường) | Bảo lưu]\n" + passage,
        "[Nguồn: kb_05_x.md | Thôi học]\n" + passage,
        GRAPH_HEADER + "\nTổng hợp tự động.",
    ])
    text = StudentAdvisoryService._grounded_fallback(context)
    for internal in ("kb_", "[Nguồn:", "> Nguồn:", "qd5445-2025", "DA_DOI_CHIEU", "GraphRAG", "Thôi học"):
        assert internal not in text
    assert "**Điều 16 — Nghỉ học tạm thời** — [trang nguồn](https://ctt.hust.edu.vn/a)" in text
    assert "tài liệu tổng hợp tham khảo" in text
    assert text.count(passage.strip()) == 2  # two whole passages, the third left out rather than cut
    long_one = StudentAdvisoryService._grounded_fallback("[Nguồn: a.md | Mục]\n" + "từ " * 2000)
    assert long_one.endswith(" …") and len(long_one) < 2200 and "từ  " not in long_one


# --- F093: an answer stopped at the token limit says so -----------------------------------------------------------
def test_truncated_answer_gets_a_note(tmp_path):
    response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Phần đầu"),
                                                        finish_reason="length")], usage=None)
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_: response)))
    service = StudentAdvisoryService(AppSettings(input_dir=tmp_path, graph_enabled=False))
    with patch.object(service_module, "OpenAI", return_value=client), \
         patch.object(type(service.config), "deepseek_api_key", property(lambda _: "k")):
        assert service._ask_model("m", "p") == "Phần đầu" + TRUNCATED_NOTE


# --- F086: the stream is not re-cleaned on every chunk ------------------------------------------------------------
def test_long_stream_is_cleaned_a_bounded_number_of_times():
    pieces = ["Sinh viên nộp đơn. "[i % 19] for i in range(13_000)]
    chunks = [SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=p), finish_reason=None)],
                              usage=None) for p in pieces]
    seen = []
    with reporting_to(lambda kind, text: seen.append(text) if kind == "answer" else None):
        content, _, _ = StudentAdvisoryService._read_stream(chunks)
    assert content == "".join(pieces)
    assert 10 < len(seen) < 400
    assert all(len(a) <= len(b) for a, b in zip(seen, seen[1:]))


# --- F089: the prototype's in-memory checkpoint keeps only recent conversations -----------------------------------
def test_orchestrator_checkpoint_keeps_recent_threads(monkeypatch):
    from app.skill_runtime.student_qa import orchestrator
    monkeypatch.setattr(orchestrator, "MAX_THREADS", 2)
    monkeypatch.setattr(orchestrator, "_recent_threads", type(orchestrator._recent_threads)())
    saver = MagicMock()
    for thread in ("a", "b", "a", "c", "d"):
        orchestrator._remember_thread(saver, thread)
    assert [call.args[0] for call in saver.delete_thread.call_args_list] == ["b", "a"]


# --- F142: endpoint repair knows the reviewed aliases --------------------------------------------------------------
def test_missing_endpoints_uses_aliases():
    from app.skill_runtime.student_qa.indexing.json_graph_extraction import Graph, missing_endpoints
    graph = Graph.model_validate_json(json.dumps({
        "entities": [{"name": "Phòng Đào tạo", "type": "DON_VI", "description": "d"}],
        "relationships": [{"source": "Ban Đào tạo", "target": "Sinh viên", "relation": "R",
                           "description": "d", "weight": 5.0}]}))
    aliases = {"Ban Đào tạo": ["Phòng Đào tạo"]}
    assert missing_endpoints(graph, aliases) == ["SINH VIÊN"]
    assert "BAN ĐÀO TẠO" in missing_endpoints(graph)


# --- F139: GraphRAG models name their endpoint and read the variables the app reads -------------------------------
def test_every_graphrag_model_has_an_api_base_and_uppercase_variables():
    text = (ROOT / "settings.yaml").read_text(encoding="utf-8")
    config = yaml.safe_load(text)
    models = {**config["completion_models"], **config["embedding_models"]}
    assert models and all(model.get("api_base") for model in models.values())
    assert all(name.isupper() for name in re.findall(r"\$\{(\w+)\}", text))


# --- F130, F145: eval cases point at sources that are still in input/ ----------------------------------------------
# golden hoc-phi-dau-moi and real pk004 were re-pointed to hd-thu-tuc-ban-dao-tao-2026 / hd-lien-he-don-vi-2026
# (the S042/S033/S014 contact sections are superseded in rebuild_input.REVIEWED_SUPERSEDED); no exceptions remain.
def test_eval_sources_exist_in_the_corpus():
    from scripts.source_refs import hit, reference
    passages = LinearGraphRetriever(ROOT / "input").passages
    found = [reference(p.source, p.section, p.text) for p in passages]
    missing = []
    paths = [ROOT / "evals" / "corpus_questions.jsonl", *sorted((ROOT / "evals" / "regulations").glob("*.jsonl"))]
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            case = json.loads(line)
            for expected in case.get("acceptable_sources", []) + case.get("expected_sources", []) + case.get("expected", []):
                if not any(hit(expected, item) for item in found):
                    missing.append((path.name, case["id"], expected))
    assert missing == []


def test_a_grade_number_lifts_the_table_whose_range_holds_it(tmp_path):
    # "CPA 1,7" is answered by a grading table ("1,0-1,99 ... Yếu") under a title that never says "xếp loại".
    from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
    filler = " ".join(["điểm trung bình tích lũy xếp loại học lực"] * 6)
    (tmp_path / "kb_a__guide_01.md").write_text(f"# A\n\n## Hướng dẫn cổng\n\n{filler} trên cổng thông tin.\n",
                                               encoding="utf-8")
    (tmp_path / "kb_b__rule_01.md").write_text(
        "# B\n\n## Điều 12: Đánh giá kết quả học tập\n\nXếp loại học lực theo điểm trung bình tích lũy: "
        "1,0-1,99 Yếu; 2,0-2,49 Trung bình; 2,5-3,19 Khá.\n", encoding="utf-8")
    retriever = LinearGraphRetriever(tmp_path)
    question = "Điểm trung bình tích lũy 1,7 thì xếp loại học lực gì?"
    assert retriever.search(question, 1)[0].passage.source == "kb_b__rule_01.md"
    # Without a number in the question, ranking is plain BM25.
    assert retriever.search("Điểm trung bình tích lũy xếp loại học lực thế nào?", 1)[0].passage.source == "kb_a__guide_01.md"


def test_a_three_decimal_grade_meets_the_range_it_rounds_into(tmp_path):
    # "2,5-3,19" then "3,2-3,59": 3,195 falls between the written bounds and must still meet a table.
    from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
    filler = " ".join(["điểm trung bình tích lũy tốt nghiệp loại"] * 6)
    (tmp_path / "kb_a__guide_01.md").write_text(f"# A\n\n## Hướng dẫn\n\n{filler}.\n", encoding="utf-8")
    (tmp_path / "kb_b__rule_01.md").write_text(
        "# B\n\n## Điều 15: Hạng tốt nghiệp\n\nĐiểm trung bình tích lũy 2,5-3,19 Khá; 3,2-3,59 Giỏi.\n", encoding="utf-8")
    retriever = LinearGraphRetriever(tmp_path)
    assert retriever.search("Điểm trung bình tích lũy 3,195 thì tốt nghiệp loại gì?", 1)[0].passage.source == "kb_b__rule_01.md"
