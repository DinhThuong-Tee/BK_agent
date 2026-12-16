"""MCP over stdio (``--stdio``, core/stdio.py): one JSON-RPC message per line in, one answer per line out, nothing
else on stdout."""
from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

from mcp_servers.core import protocol, stdio
from mcp_servers.core.executor import Executor
from mcp_servers.core.registry import load

ROOT = Path(__file__).resolve().parents[2]


def run_lines(config, lines: list[bytes], limit: int = 1000) -> list[dict]:
    executor = Executor(load(config, env={}), config)
    out = io.BytesIO()
    try:
        stdio.serve(executor, io.BytesIO(b"".join(lines)), out, limit)
    finally:
        executor.close()
    return [json.loads(line) for line in out.getvalue().splitlines()]


def message(method: str, params: dict | None = None, message_id: int | None = 1) -> bytes:
    data = {"jsonrpc": "2.0", "method": method}
    if message_id is not None:
        data["id"] = message_id
    if params is not None:
        data["params"] = params
    return json.dumps(data).encode() + b"\n"


def test_a_call_and_its_error_each_answer_one_line(config, add_tool) -> None:
    add_tool("echo")
    answers = run_lines(config, [
        message("initialize", {"protocolVersion": "2025-06-18"}),
        message("notifications/initialized", message_id=None),  # no answer
        b"\n",
        message("tools/call", {"name": "echo", "arguments": {"text": "chào"}}, 2),
        message("tools/call", {"name": "echo", "arguments": {"text": "x" * 51}}, 3),
        message("tools/list", None, 4),
    ])
    assert [answer["id"] for answer in answers] == [1, 2, 3, 4]
    assert answers[0]["result"]["serverInfo"]["name"] == "mcp_servers"
    assert answers[1]["result"]["structuredContent"]["echo"] == "chào"
    assert answers[2]["result"]["isError"] is True
    assert "error_code: INVALID_INPUT" in answers[2]["result"]["content"][0]["text"]
    assert [tool["name"] for tool in answers[3]["result"]["tools"]] == ["echo"]


def test_bad_lines_get_a_parse_error_and_the_server_goes_on(config, add_tool) -> None:
    add_tool("echo")
    answers = run_lines(config, [b"{not json\n", b"x" * 300 + b"\n", message("ping", {}, 7)], limit=100)
    assert answers[0]["error"]["code"] == protocol.PARSE_ERROR and answers[0]["id"] is None
    assert answers[1]["error"]["code"] == protocol.PARSE_ERROR and "100 byte" in answers[1]["error"]["message"]
    assert answers[2] == {"jsonrpc": "2.0", "id": 7, "result": {}}


def test_the_process_speaks_only_json_on_stdout() -> None:
    """The real server with its real tools: ping lists them, and logs never reach stdout."""
    lines = message("initialize", {"protocolVersion": "2025-06-18"}) + message(
        "tools/call", {"name": "ping", "arguments": {}}, 2) + message(
        "tools/call", {"name": "find_place", "arguments": {}}, 3)
    done = subprocess.run([sys.executable, "-X", "utf8", "-m", "mcp_servers.server", "--stdio"], input=lines,
                          capture_output=True, cwd=ROOT, timeout=120)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")[-2000:]
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    assert [answer["id"] for answer in answers] == [1, 2, 3]
    pong = answers[1]["result"]["structuredContent"]
    assert "find_place" in pong["tools"] and "ping" in pong["tools"]
    assert answers[2]["result"]["isError"] is True
    assert "error_code: INVALID_INPUT" in answers[2]["result"]["content"][0]["text"]


def test_an_unknown_argument_is_refused() -> None:
    done = subprocess.run([sys.executable, "-X", "utf8", "-m", "mcp_servers.server", "--port", "9"],
                          capture_output=True, cwd=ROOT, timeout=120)
    assert done.returncode == 2 and not done.stdout
