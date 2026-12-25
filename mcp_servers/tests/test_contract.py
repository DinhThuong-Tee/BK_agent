"""Contract snapshots (bước 7 of docs/mcp_server_plan.md): what ``tools/list`` gives a client (names, descriptions,
schemas, annotations) equals ``snapshots/tools_list.json`` for the app's own agent and ``snapshots/tools_list_outside.json``
for any other (DECISIONS.md D32). A deliberate change of a tool's contract regenerates them:

    $env:UPDATE_SNAPSHOT = "1"; .\\.venv\\Scripts\\python.exe -X utf8 -m pytest -q mcp_servers/tests/test_contract.py

and the diff of the snapshot shows the change in review (a renamed parameter or a narrower schema breaks clients)."""
from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from mcp_servers.core import protocol
from mcp_servers.core.config import Config
from mcp_servers.core.executor import Executor
from mcp_servers.core.registry import load

SNAPSHOTS = Path(__file__).resolve().parent / "snapshots"
CALLERS = [("tools_list.json", True), ("tools_list_outside.json", False)]


@pytest.mark.parametrize("name, trusted", CALLERS)
def test_tools_list_equals_the_snapshot(name, trusted) -> None:
    snapshot = SNAPSHOTS / name
    config = replace(Config(), strict=True)
    executor = Executor(load(config), config)
    try:
        answer = protocol.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, executor, trusted)
    finally:
        executor.close()
    text = json.dumps(answer["result"], ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if os.environ.get("UPDATE_SNAPSHOT") == "1":
        SNAPSHOTS.mkdir(exist_ok=True)
        snapshot.write_text(text, encoding="utf-8", newline="\n")
    assert snapshot.is_file(), "chưa có snapshot: chạy với UPDATE_SNAPSHOT=1"
    assert snapshot.read_text(encoding="utf-8").replace("\r\n", "\n") == text, (
        "tools/list đổi so với snapshot: nếu cố ý, sinh lại bằng UPDATE_SNAPSHOT=1 và ghi vào nhật ký")


@pytest.mark.parametrize("name, trusted", CALLERS)
def test_every_tool_of_the_snapshot_is_served(name, trusted) -> None:
    names = {tool["name"] for tool in json.loads((SNAPSHOTS / name).read_text(encoding="utf-8"))["tools"]}
    assert names == set(load(replace(Config(), strict=True)).names(trusted))
