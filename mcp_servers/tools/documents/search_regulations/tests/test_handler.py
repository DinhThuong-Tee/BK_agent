"""Tool search_regulations (runs: app): the app's POST /retrieval answer with the passages as text; never retried
(a GraphRAG search calls a paid model); found=false says the corpus is silent."""
from __future__ import annotations

import json

import httpx
import pytest

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.app_tools import executor

ANSWER = {"query": "đầu ra tiếng Anh", "found": True, "mode": "linear", "graph": False, "graph_message": None,
          "passages": [{"source": "kb_01_x__qd-1_01.md", "section": "Điều 5", "page": "https://ctt.hust.edu.vn/a",
                        "text": "Chuẩn đầu ra tiếng Anh…"},
                       {"source": "kb_01_x__qd-1_02.md", "section": "Điều 6", "page": None, "text": "Miễn…"}],
          "graph_summary": None, "citations": [], "seconds": 0.4}


def test_the_passages_come_back_with_their_sources() -> None:
    run, seen = executor(lambda request: httpx.Response(200, json=ANSWER))
    outcome = run.call("search_regulations", {"query": "đầu ra tiếng Anh"})
    assert outcome.error is None and {key: outcome.structured[key] for key in ANSWER} == ANSWER
    assert outcome.structured["text"] == ("[Nguồn: kb_01_x__qd-1_01.md | Điều 5 | Trang: https://ctt.hust.edu.vn/a]\n"
                                          "Chuẩn đầu ra tiếng Anh…\n\n[Nguồn: kb_01_x__qd-1_02.md | Điều 6]\nMiễn…")
    assert seen[0].method == "POST" and seen[0].url.path == "/retrieval"
    assert json.loads(seen[0].content) == {"query": "đầu ra tiếng Anh"}


def test_nothing_found_says_the_corpus_is_silent() -> None:
    run, _ = executor(lambda request: httpx.Response(200, json={**ANSWER, "found": False, "passages": []}))
    assert run.call("search_regulations", {"query": "x"}).structured["text"].startswith("Kho văn bản quy chế không có")


def test_a_failed_search_is_not_retried() -> None:
    run, seen = executor(lambda request: httpx.Response(503, text="busy"))
    assert run.call("search_regulations", {"query": "x"}).error.code.value == "UPSTREAM_ERROR" and len(seen) == 1


@pytest.mark.parametrize("arguments", [{}, {"query": ""}, {"query": "x" * 2001}, {"query": "x", "mode": "graph"}])
def test_bad_arguments_are_refused_by_the_schema_and_the_apps_model(arguments) -> None:
    from app.skill_runtime.student_qa.retrieval.api import RetrievalRequest

    run, seen = executor(lambda request: httpx.Response(200, json=ANSWER))
    assert run.call("search_regulations", arguments).error.code.value == "INVALID_INPUT" and seen == []
    with pytest.raises(ValueError):
        RetrievalRequest(**arguments)
    assert not list(load(Config()).get("search_regulations").inside.input_validator.iter_errors({"query": "x" * 2000}))
