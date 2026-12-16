"""Contract snapshot (bước 7 of docs/mcp_server_plan.md): what ``tools/list`` gives a client (names, descriptions,
schemas, annotations) equals ``snapshots/tools_list.json``. A deliberate change of a tool's contract regenerates it:

    $env:UPDATE_SNAPSHOT = "1"; .\\.venv\\Scripts\\python.exe -X utf8 -m pytest -q mcp_servers/tests/test_contract.py

and the diff of the snapshot shows the change in review (a renamed parameter or a narrower schema breaks clients)."""
from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path

from mcp_servers.core import protocol
from mcp_servers.core.config import Config
from mcp_servers.core.executor import Executor
from mcp_servers.core.registry import load

SNAPSHOT = Path(__file__).resolve().parent / "snapshots" / "tools_list.json"


def test_tools_list_equals_the_snapshot() -> None:
    config = replace(Config(), strict=True)
    executor = Executor(load(config), config)
    try:
        answer = protocol.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, executor)
    finally:
        executor.close()
    text = json.dumps(answer["result"], ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if os.environ.get("UPDATE_SNAPSHOT") == "1":
        SNAPSHOT.parent.mkdir(exist_ok=True)
        SNAPSHOT.write_text(text, encoding="utf-8", newline="\n")
    assert SNAPSHOT.is_file(), "chưa có snapshot: chạy với UPDATE_SNAPSHOT=1"
    assert SNAPSHOT.read_text(encoding="utf-8").replace("\r\n", "\n") == text, (
        "tools/list đổi so với snapshot: nếu cố ý, sinh lại bằng UPDATE_SNAPSHOT=1 và ghi vào nhật ký")


def test_every_tool_of_the_snapshot_is_served() -> None:
    names = {tool["name"] for tool in json.loads(SNAPSHOT.read_text(encoding="utf-8"))["tools"]}
    assert names == set(load(replace(Config(), strict=True)).names())
