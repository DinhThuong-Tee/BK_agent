"""Tool read_memory (runs: app): the app's GET /v1/memory with the entries as text. Read only."""
from __future__ import annotations

import httpx

from mcp_servers.tests.app_tools import executor

ANSWER = {"enabled": True, "review_every": 10, "pending": [],
          "stores": {"user": {"entries": ["Học K68, ngành CNTT"], "usage": 20, "limit": 1375},
                     "memory": {"entries": [], "usage": 0, "limit": 2200}},
          "projects": [{"id": "p-1", "name": "Đồ án", "entries": ["Hạn nộp 20/12"], "usage": 14, "limit": 1000}]}


def test_the_memory_is_the_apps_with_a_text() -> None:
    run, seen = executor(lambda request: httpx.Response(200, json=ANSWER))
    result = run.call("read_memory", {}).structured
    assert {key: result[key] for key in ANSWER} == ANSWER
    assert result["text"] == ("USER.md (về sinh viên):\n- Học K68, ngành CNTT\nMEMORY.md (ghi chú của agent):\n"
                              "- (trống)\nDự án Đồ án:\n- Hạn nộp 20/12")
    assert seen[0].method == "GET" and seen[0].url.path == "/v1/memory"


def test_memory_turned_off_says_so() -> None:
    run, _ = executor(lambda request: httpx.Response(200, json={**ANSWER, "enabled": False}))
    assert run.call("read_memory", {}).structured["text"].startswith("Bộ nhớ đang tắt.")
