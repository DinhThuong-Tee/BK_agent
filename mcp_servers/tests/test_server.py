"""The HTTP app: MCP over POST /mcp, the tools' own routes over the same executor, health, metrics, jobs, and the
local-only guard. A tool with a bad manifest is left out and the server still serves the others."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from mcp_servers import server
from mcp_servers.core import protocol
from mcp_servers.core.registry import load
from mcp_servers.server import create_app


@pytest.fixture
def http(config, add_tool):
    add_tool("echo")
    add_tool("bad", name="other")
    with TestClient(create_app(config, load(config, env={}))) as client:
        yield client


def rpc(http, method, params=None, message_id=1):
    message = {"jsonrpc": "2.0", "id": message_id, "method": method}
    if params is not None:
        message["params"] = params
    return http.post("/mcp", json=message).json()


def test_initialize_gives_generated_instructions(http) -> None:
    answer = rpc(http, "initialize", {"protocolVersion": "2025-03-26"})["result"]
    assert answer["protocolVersion"] == "2025-03-26" and answer["serverInfo"]["name"] == "mcp_servers"
    line = "- echo: Tool thử echo: trả lại chữ nhận được, chỉ dùng trong test."
    assert line in answer["instructions"] and "Skill wayfinding" not in answer["instructions"]  # an agent outside the app
    executor = http.app.state.executor
    own = protocol.initialize(executor.registry, {}, trusted=True)["instructions"]
    assert f"Skill wayfinding:\n{line}" in own


def test_tools_list_hides_project_fields(http) -> None:
    tools = rpc(http, "tools/list")["result"]["tools"]
    assert [tool["name"] for tool in tools] == ["echo"]
    assert set(tools[0]) == {"name", "description", "inputSchema", "outputSchema", "annotations"}


def test_tools_call_and_http_route_agree(http) -> None:
    by_mcp = rpc(http, "tools/call", {"name": "echo", "arguments": {"text": "hi"}})["result"]
    by_http = http.post("/tools/echo", json={"text": "hi"}).json()
    assert by_mcp["structuredContent"] == by_http["result"] == {"echo": "hi", "dry_run": False}
    bad_mcp = rpc(http, "tools/call", {"name": "echo", "arguments": {"text": 1}})["result"]
    bad_http = http.post("/tools/echo", json={"text": 1})
    assert bad_mcp["isError"] is True and "INVALID_INPUT" in bad_mcp["content"][0]["text"]
    assert bad_http.status_code == 422 and bad_http.json()["error"]["error_code"] == "INVALID_INPUT"


def test_protocol_errors(http) -> None:
    assert rpc(http, "tools/call", {"name": "nope"})["error"]["code"] == -32602
    assert "bị loại" in rpc(http, "tools/call", {"name": "bad"})["error"]["message"]
    assert rpc(http, "tools/call", {"arguments": {}})["error"]["code"] == -32602
    assert rpc(http, "resources/list")["error"]["code"] == -32601
    assert http.post("/mcp", content=b"{nope").json()["error"]["code"] == -32700
    assert http.post("/mcp", json=[{"jsonrpc": "2.0", "id": 1, "method": "ping"}]).json()["error"]["code"] == -32600
    assert rpc(http, "ping") == {"jsonrpc": "2.0", "id": 1, "result": {}}


def test_notification_and_no_stream(http) -> None:
    assert http.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    assert http.get("/mcp").status_code == 405 and http.delete("/mcp").status_code == 405


SLOW = """
import time

def run(arguments, context):
    time.sleep(0.5)
    if arguments.get("text") == "lỗi":
        raise RuntimeError("hỏng")
    return {"echo": arguments.get("text", ""), "dry_run": False}
"""
BOTH = {"accept": "application/json, text/event-stream"}  # what an MCP client sends


@pytest.fixture
def slow(config, add_tool, monkeypatch):
    monkeypatch.setattr(server, "STREAM_AFTER_S", 0.1)
    monkeypatch.setattr(server, "KEEP_ALIVE_S", 0.1)
    add_tool("slow", code=SLOW)
    with TestClient(create_app(config, load(config, env={}))) as client:
        yield client


def slow_call(http, text, **options):
    return http.post("/mcp", json={"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                                   "params": {"name": "slow", "arguments": {"text": text}}}, **options)


@pytest.mark.parametrize("text, failed", [("chữ có dấu\nhai dòng", False), ("lỗi", True)])
def test_a_slow_call_opens_a_stream_and_ends_with_the_result(slow, text, failed) -> None:
    """Claude Code gives up after 60 s without a byte; the stream opens at once and says it is alive."""
    answer = slow_call(slow, text, headers=BOTH)
    assert answer.status_code == 200 and answer.headers["content-type"].startswith("text/event-stream")
    *waiting, last = answer.text.strip().split("\n\n")
    assert len(waiting) >= 2 and set(waiting) == {": running"}
    event, data = last.split("\n")
    reply = json.loads(data.removeprefix("data: "))
    assert event == "event: message" and reply["id"] == 7 and reply["result"]["isError"] is failed
    if not failed:
        assert reply["result"]["structuredContent"]["echo"] == text


def test_plain_json_for_a_quick_call_and_for_a_client_without_streams(slow, http) -> None:
    quick = http.post("/mcp", headers=BOTH, json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert quick.headers["content-type"].startswith("application/json")
    assert slow_call(slow, "x").json()["result"]["structuredContent"]["echo"] == "x"  # the app's own client: Accept */*


def test_only_local_callers(http) -> None:
    assert http.post("/mcp", headers={"host": "evil.example"}, json={}).status_code == 403
    assert http.post("/mcp", headers={"origin": "https://evil.example"}, json={}).status_code == 403
    allowed = http.post("/mcp", headers={"origin": "http://127.0.0.1:8000"},
                        json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert allowed.status_code == 200


def test_body_size_limit(http, config) -> None:
    big = b'{"text": "' + b"x" * config.max_input_bytes + b'"}'
    assert http.post("/tools/echo", content=big).status_code == 413
    assert http.post("/mcp", content=big).status_code == 413


def test_the_body_limit_follows_the_largest_tool(config, add_tool) -> None:
    add_tool("echo", inputSchema={"type": "object", "additionalProperties": False, "properties": {"text": {"type": "string"}}}, max_input_bytes=config.max_input_bytes * 2)
    with TestClient(create_app(config, load(config, env={}))) as client:
        fits = {"text": "x" * int(config.max_input_bytes * 1.5)}
        assert client.post("/tools/echo", json=fits).status_code == 200
        message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "echo", "arguments": fits}}
        assert client.post("/mcp", json=message).json()["result"]["isError"] is False
        too_big = b'{"text": "' + b"x" * (config.max_input_bytes * 2 + 4096) + b'"}'
        assert client.post("/tools/echo", content=too_big).status_code == 413


def test_health_ready_metrics(http) -> None:
    assert http.get("/healthz").json()["status"] == "ok"
    ready = http.get("/readyz")
    assert ready.status_code == 200 and ready.json()["tools"] == ["echo"]
    assert ready.json()["rejected"][0]["tool"] == "bad" and ready.json()["app_upstream"] == "unused"
    http.post("/tools/echo", json={})
    assert 'mcp_tool_calls_total{tool="echo",status="ok"} 1' in http.get("/metrics").text
    assert http.get("/jobs/unknown").status_code == 404


def test_no_tool_is_not_ready(config) -> None:
    with TestClient(create_app(config, load(config, env={}))) as client:
        assert client.get("/readyz").status_code == 503


def test_async_tool_answers_202(config, add_tool) -> None:
    add_tool("later", async_job=True, outputSchema=None)
    with TestClient(create_app(config, load(config, env={}))) as client:
        answer = client.post("/tools/later", json={"text": "a"})
        assert answer.status_code == 202
        job_id = answer.json()["result"]["job_id"]
        listed = rpc(client, "tools/list")["result"]["tools"][0]
        assert "outputSchema" not in listed
        for _ in range(50):
            job = client.get(f"/jobs/{job_id}").json()
            if job["status"] == "done":
                break
        assert job["result"]["result"]["echo"] == "a"
