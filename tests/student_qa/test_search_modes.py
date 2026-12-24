"""The four search modes (docs/search_modes_plan.md): what each one searches, how local and global find their passages, and how
the GraphRAG CLI is called for them. No model is called: GraphRAG is a stand-in or a small child process."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from app.contracts.regulations import RegulationSearchInput
from app.core import progress
from app.core.settings import AppSettings
from app.schemas import GRAPH_LED_MODES, RetrievalMode
from app.skill_runtime.student_qa.regulations import graphrag_adapter
from app.skill_runtime.student_qa.regulations.graphrag_adapter import MicrosoftGraphRAGAdapter
from app.skill_runtime.student_qa.regulations.routing import QuestionRouter
from app.skill_runtime.student_qa.regulations.search import FALLBACK_REASON, graph_points
from app.skill_runtime.student_qa.service import GRAPH_LED_NOTES, StudentAdvisoryService

OVERVIEW = "Tổng quan các quy định về học bổng"
RELATION = "Mối quan hệ giữa cảnh báo học tập và học bổng"
ADAPTER = "app.skill_runtime.student_qa.regulations.graphrag_adapter"


class Graph:
    """Stands in for the adapter: records each (question, method) asked."""

    def __init__(self, text="Bản tổng hợp [Data: Reports (1)].", global_enabled=True):
        self.text, self.global_enabled, self.asked = text, global_enabled, []

    def query(self, question, method="local"):  # search.py passes the method for global only
        self.asked.append(method)
        return (self.text, None) if self.text else (None, MicrosoftGraphRAGAdapter.TIMED_OUT)


@pytest.fixture
def made(tmp_path):
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "kb_01.md").write_text("# Học bổng\nQuy định học bổng khuyến khích học tập và cảnh báo học tập.\n",
                                     encoding="utf-8")
    service = StudentAdvisoryService(AppSettings(input_dir=folder, output_dir=tmp_path / "out", graph_enabled=False,
                                                 embedding_hybrid_enabled=False))

    def build(graph):
        service.graph = service.regulations_tool.graph = graph
        return service

    return build


def search(service, question, mode=RetrievalMode.AUTO):
    return service.regulations_tool.search(RegulationSearchInput(query=question, mode=mode))


@pytest.mark.parametrize("question,method", [(RELATION, "local"), (OVERVIEW, "global")])
def test_local_and_global_are_answered_from_cited_passages(made, question, method):
    graph = Graph()
    service = made(graph)
    with patch.object(StudentAdvisoryService, "_generate", return_value=("Trả lời", "deepseek")) as generate:
        answer = service.answer(question, RetrievalMode.AUTO)
    asked, context = generate.call_args.args[:2]
    assert graph.asked == [method] and answer.retrieval.selected_mode.value == method
    assert asked == question + GRAPH_LED_NOTES[RetrievalMode(method)]
    assert context.index("[Nguồn: ") < context.index("Bản tổng hợp.") and "[Data:" not in context
    assert answer.answer == "Trả lời" and answer.citations and answer.retrieval.linear


@pytest.mark.parametrize("mode,cited", [(RetrievalMode.LOCAL, True), (RetrievalMode.GLOBAL, True),
                                        (RetrievalMode.HYBRID, False)])
def test_each_point_of_the_summary_brings_its_own_cited_passage(made, mode, cited):
    """The question matches kb_01 only; the summary's point on dormitories is backed by kb_02."""
    service = made(Graph("## Ký túc xá\n\n" + "Sinh viên nội trú ký túc xá đăng ký phòng ở theo từng năm. " * 2))
    (service.config.input_dir / "kb_02.md").write_text(
        "# Ký túc xá\nSinh viên nội trú ký túc xá đăng ký phòng ở theo năm.\n", encoding="utf-8")
    searched = search(service, "học bổng khuyến khích", mode)
    sources = [citation.source for citation in searched.citations]
    assert sources[0] == "kb_01.md" and ("kb_02.md" in sources) == cited
    assert len(sources) == len(set(citation.id for citation in searched.citations))
    assert all(f"[Nguồn: {source} |" in searched.context for source in sources)


def test_no_matching_passage_means_no_graph_query_and_no_answer(made):
    graph = Graph()
    answer = made(graph).answer("xyzzy", RetrievalMode.GLOBAL)
    assert graph.asked == [] and answer.generated_by == "no-retrieval" and not answer.retrieval.linear


def test_graph_points_keep_their_heading_and_drop_record_ids():
    body = "Mức học bổng loại C bằng tổng học phí các học phần tính điểm trung bình học kỳ"
    assert graph_points(f"# Tổng quan\n\n## Học bổng\n{body} [Data: Reports (1, 2)].\n\nNgắn.\n### Mức\n**{body}**") == [
        f"Học bổng {body}.", f"Mức {body}"]


@pytest.mark.parametrize("question", [RELATION, OVERVIEW])
def test_a_failed_graph_query_is_answered_from_the_passages(made, question):
    searched = search(made(Graph(text=None)), question)
    assert searched.retrieval.selected_mode is RetrievalMode.LINEAR
    assert searched.retrieval.selection_reason == FALLBACK_REASON
    assert searched.retrieval.linear and searched.citations and not searched.retrieval.graph


def test_hybrid_keeps_the_passages_and_asks_local(made):
    graph = Graph()
    searched = search(made(graph), "So sánh học bổng và cảnh báo học tập")
    assert graph.asked == ["local"] and searched.retrieval.linear and searched.retrieval.graph


def test_global_switched_off_runs_as_hybrid(made):
    graph = Graph(global_enabled=False)
    searched = search(made(graph), OVERVIEW)
    assert graph.asked == ["local"] and searched.retrieval.selected_mode is RetrievalMode.HYBRID


@pytest.mark.parametrize("extra", [{"attachment": "Hạn nộp 12/12"}, {"steering": True}])
def test_a_turn_with_a_file_or_steering_is_answered_by_the_answer_model(made, extra):
    graph = Graph()
    service = made(graph)
    with patch.object(StudentAdvisoryService, "_generate", return_value=("Trả lời", "deepseek")):
        answer = service.answer(OVERVIEW, RetrievalMode.AUTO, **extra)
    assert graph.asked == ["local"] and answer.generated_by == "deepseek" and answer.citations


def adapter_in(tmp_path: Path, **options) -> MicrosoftGraphRAGAdapter:
    output = tmp_path / "output"
    output.mkdir()
    (output / "entities.parquet").write_bytes(b"")
    return MicrosoftGraphRAGAdapter(tmp_path, output, True, **options)


def test_global_is_asked_with_its_level_limit_and_no_fallback_model(tmp_path):
    adapter = adapter_in(tmp_path, global_level=1)
    failed = subprocess.CompletedProcess([], 1, "", "boom")
    with patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value="graphrag"), \
         patch(f"{ADAPTER}._run_cancellable", return_value=failed) as run:
        assert adapter.query("tổng quan", "global") == (None, MicrosoftGraphRAGAdapter.QUERY_FAILED)
    command, timeout, _ = run.call_args.args
    assert run.call_count == 1 and timeout == graphrag_adapter.GLOBAL_TIMEOUT_SECONDS
    assert command[command.index("--method") + 1] == "global"
    assert command[command.index("--community-level") + 1] == "1" and "--no-dynamic-selection" in command


def test_no_relevant_report_counts_as_no_answer(tmp_path):
    adapter = adapter_in(tmp_path)
    empty = subprocess.CompletedProcess([], 0, "I am sorry but I am unable to answer this question given the "
                                               "provided data.\n", "")
    with patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value="graphrag"), \
         patch(f"{ADAPTER}._run_cancellable", return_value=empty):
        assert adapter.query("tổng quan", "global") == (None, MicrosoftGraphRAGAdapter.QUERY_FAILED)


def test_stop_ends_the_child_process():
    turn = progress.Turn()
    turn.stop.set()
    started = []
    real = subprocess.Popen

    def popen(*args, **kwargs):
        started.append(real(*args, **kwargs))
        return started[0]

    with progress.reporting_to(lambda kind, payload: None, turn), \
         patch(f"{ADAPTER}.subprocess.Popen", side_effect=popen), pytest.raises(progress.Stopped):
        graphrag_adapter._run_cancellable([sys.executable, "-c", "import time; time.sleep(60)"], 60,
                                          {"text": True})
    assert started[0].wait(timeout=10) is not None


def test_a_child_past_the_limit_is_killed_and_reported():
    with pytest.raises(subprocess.TimeoutExpired):
        graphrag_adapter._run_cancellable([sys.executable, "-c", "import time; time.sleep(60)"], 0.1, {"text": True})


def test_every_option_of_a_global_query_exists_in_the_installed_cli(tmp_path):
    """A misspelt option fails only at run time (exit 2), and the stand-ins above accept anything."""
    executable = MicrosoftGraphRAGAdapter._executable()
    if not executable:
        pytest.skip("graphrag is not installed")
    listed = subprocess.run([executable, "query", "--help"], capture_output=True, text=True, encoding="utf-8",
                            errors="replace", env={**os.environ, "PYTHONUTF8": "1", "COLUMNS": "250"}, check=True).stdout
    with patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value="graphrag"), \
         patch(f"{ADAPTER}._run_cancellable", return_value=subprocess.CompletedProcess([], 0, "ok", "")) as run:
        adapter_in(tmp_path).query("tổng quan", "global")
    options = [part for part in run.call_args.args[0] if part.startswith("--") and part != "--"]
    assert [option for option in options if not re.search(rf"{option}(?![\w-])", listed)] == []


def test_router_on_the_overview_and_relationship_questions():
    """evals/regulations/search_modes.jsonl: a question worded with a keyword gets local or global; one worded
    otherwise is a known miss and stays in linear or hybrid."""
    path = Path(__file__).resolve().parents[2] / "evals/regulations/search_modes.jsonl"
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        mode = QuestionRouter().plan(row["question"], RetrievalMode.AUTO).mode
        if row["keyword"]:
            assert mode.value == row["intent"], row["id"]
        else:
            assert mode not in GRAPH_LED_MODES, row["id"]


def test_stop_ends_a_local_query_and_gives_its_slot_back(tmp_path):
    """The local query ran on, paid, after Dừng: only the global one could be ended (2026-12-25)."""
    adapter = adapter_in(tmp_path)
    turn = progress.Turn()
    turn.stop.set()
    started = []
    real = subprocess.Popen

    def popen(command, **options):
        started.append(real([sys.executable, "-c", "import time; time.sleep(60)"], **options))
        return started[0]

    with progress.reporting_to(lambda kind, payload: None, turn), \
         patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value="graphrag"), \
         patch(f"{ADAPTER}.subprocess.Popen", side_effect=popen), pytest.raises(progress.Stopped):
        adapter.query("mối liên hệ")
    assert started[0].wait(timeout=10) is not None
    assert graphrag_adapter._GRAPH_SLOTS._value == graphrag_adapter.GRAPH_MAX_CONCURRENT
