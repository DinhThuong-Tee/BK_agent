"""Tool get_source_document (runs: app): the app's GET /v1/sources/document as text, the cited passage marked; the
file name is checked as the app checks it before anything is asked."""
from __future__ import annotations

import httpx
import pytest

from mcp_servers.tests.app_tools import executor

DOCUMENT = {"source_id": "qd-1", "title": "QĐ 5445", "url": "https://ctt.hust.edu.vn/a", "verified": True, "focus": "p2",
            "anchor_url": None, "page": None, "before": 0, "after": 3,
            "passages": [{"id": "p1", "section": "Điều 4", "text": "A"}, {"id": "p2", "section": "Điều 5", "text": "B"}]}


def test_the_document_is_the_apps_with_the_cited_passage_marked() -> None:
    run, seen = executor(lambda request: httpx.Response(200, json=DOCUMENT))
    result = run.call("get_source_document", {"source": "kb_01_x__qd-1_01.md", "passage": "p2"}).structured
    assert {key: result[key] for key in DOCUMENT} == DOCUMENT
    assert result["text"] == "QĐ 5445\nhttps://ctt.hust.edu.vn/a\n\nĐiều 4\nA\n\n▶ Điều 5\nB\n\n(bỏ 3 đoạn ở sau)"
    assert seen[0].method == "GET" and seen[0].url.path == "/v1/sources/document"
    assert dict(seen[0].url.params) == {"source": "kb_01_x__qd-1_01.md", "passage": "p2"}


def test_an_unknown_document_is_not_found() -> None:
    run, _ = executor(lambda request: httpx.Response(404, json={"detail": "Không tìm thấy văn bản nguồn này."}))
    error = run.call("get_source_document", {"source": "kb_99.md"}).error
    assert error.code.value == "NOT_FOUND" and error.message == "Không tìm thấy văn bản nguồn này."


@pytest.mark.parametrize("arguments", [{}, {"source": "../.env"}, {"source": "kb_a/b.md"}, {"source": "kb_a.txt"},
                                       {"source": "kb_a.md", "passage": ""}, {"source": "kb_a.md", "x": 1}])
def test_names_the_app_would_refuse_are_refused_first(arguments) -> None:
    run, seen = executor(lambda request: httpx.Response(200, json=DOCUMENT))
    assert run.call("get_source_document", arguments).error.code.value == "INVALID_INPUT" and seen == []
