"""R6 (DECISIONS.md D6, D29, D31): a tool runs for an outside agent only while its topic sub-server (the folder
``tools/<server>/`` it sits in) has «Cho agent ngoài gọi» on in mcp_servers/servers.yaml; off, missing or unreadable is
PERMISSION_DENIED before the handler runs. Only ``always_callable`` (ping) passes a switch that is off. Each sub-server
is also its own MCP endpoint, ``/mcp/<server>``, with only its tools (owner, 2026-12-18)."""
from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from mcp_servers.core import switches
from mcp_servers.core.config import Config
from mcp_servers.core.executor import Executor
from mcp_servers.core.registry import load
from mcp_servers.server import create_app


@pytest.fixture
def servers(tmp_path):
    """A servers file. YAML 1.1 reads a bare on/off key as a boolean, so these are quoted, as yaml.safe_dump writes
    them."""
    bad = tmp_path / "bad.yaml"
    bad.write_text("'on': {title: On, external: true}\n'off': {title: Off, external: false}\n"
                   "text: {external: 'true'}\nbroken: [\n", encoding="utf-8")
    good = tmp_path / "good.yaml"
    good.write_text("'on': {title: On, external: true}\n'off': {title: Off, external: false}\nbroken: {external: 1}\n",
                    encoding="utf-8")
    return good


def test_the_switch_is_read_from_the_servers_file(servers, tmp_path) -> None:
    assert switches.is_on(servers, "on") is True
    for name in ("off", "broken", "missing"):
        assert switches.is_on(servers, name) is False, name
    unreadable = tmp_path / "bad.yaml"  # does not parse: every sub-server is off
    assert switches.servers(unreadable) == {} and switches.is_on(unreadable, "on") is False
    assert switches.is_on(tmp_path / "missing.yaml", "on") is False


@pytest.mark.parametrize("server, ok", [("on", True), ("off", False), ("broken", False)])
def test_a_call_runs_only_while_the_switch_is_on(config, add_tool, servers, tmp_path, server, ok) -> None:
    marker = tmp_path / "ran"
    add_tool("echo", server=server, code=f"def run(a, c):\n    open({str(marker)!r}, 'w').close()\n    return {{'echo': 'x'}}\n")
    config = replace(config, servers_file=servers)
    executor = Executor(load(config, env={}), config)
    outcome = executor.call("echo", {"text": "hi"})
    executor.close()
    assert outcome.ok is ok and marker.exists() is ok
    if not ok:
        assert outcome.error.code.value == "PERMISSION_DENIED" and server in outcome.error.hint


def test_always_callable_passes_a_switch_that_is_off(config, add_tool, servers) -> None:
    add_tool("echo", server="off", always_callable=True)
    config = replace(config, servers_file=servers)
    executor = Executor(load(config, env={}), config)
    assert executor.call("echo", {"text": "hi"}).ok is True
    executor.close()


def test_a_tool_in_a_folder_that_is_no_sub_server_is_left_out(config, add_tool, servers) -> None:
    add_tool("echo", server="nope")
    registry = load(replace(config, servers_file=servers), env={})
    assert registry.get("echo") is None and "không phải server con" in " ".join(registry.rejected["echo"])


def test_every_sub_server_of_the_repo_has_tools_and_a_switch() -> None:
    registry = load(replace(Config(), strict=True))
    known = switches.servers(Config().servers_file)
    assert set(registry.servers()) == set(known) == {"academic", "profile", "timetable", "calendar", "campus",
                                                      "documents", "system"}
    assert all(isinstance(entry.get("external"), bool) and entry.get("title") and entry.get("description")
               for entry in known.values())
    assert [name for name, tool in registry.tools.items() if tool.manifest.always_callable] == ["ping"]
    assert registry.get("ping").server == "system"


def rpc(client, path: str, method: str, params: dict | None = None, headers: dict | None = None) -> dict:
    return client.post(path, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
                       headers=headers or {}).json()


def test_each_sub_server_is_its_own_endpoint(config, add_tool) -> None:
    add_tool("echo")
    add_tool("near", server="other")
    with TestClient(create_app(config, load(config, env={}))) as client:
        assert [tool["name"] for tool in rpc(client, "/mcp/other", "tools/list")["result"]["tools"]] == ["near"]
        assert [tool["name"] for tool in rpc(client, "/mcp", "tools/list")["result"]["tools"]] == ["echo", "near"]
        init = rpc(client, "/mcp/other", "initialize", {"protocolVersion": "2025-06-18"})["result"]
        assert init["serverInfo"]["name"] == "other" and "near" in init["instructions"]
        assert "echo" not in init["instructions"]
        called = rpc(client, "/mcp/other", "tools/call", {"name": "near", "arguments": {"text": "a"}})["result"]
        assert called["isError"] is False
        elsewhere = rpc(client, "/mcp/other", "tools/call", {"name": "echo", "arguments": {}})
        assert elsewhere["error"]["code"] == -32602 and "server con test" in elsewhere["error"]["message"]
        assert client.post("/mcp/nowhere", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 404
        assert client.get("/mcp/other").status_code == 405


def test_the_apps_own_calls_pass_a_switch_that_is_off(config, add_tool, servers) -> None:
    """Bước 4h (owner, 2026-12-16): the app's agent loop calls with the key it gave the server it started
    (MCP_APP_KEY); the switch stops every other caller, a wrong or missing key included, and stdio never has the key."""
    from mcp_servers.core.config import from_env
    from mcp_servers.server import APP_KEY_HEADER

    key = "k" * 40
    add_tool("echo", server="off")
    config = replace(config, app_key=key, servers_file=servers)
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "echo", "arguments": {}}}
    with TestClient(create_app(config, load(config, env={}))) as client:
        for path in ("/mcp", "/mcp/off"):
            app_call = client.post(path, json=message, headers={APP_KEY_HEADER: key}).json()["result"]
            assert app_call["isError"] is False
        assert client.post("/tools/echo", json={}, headers={APP_KEY_HEADER: key}).status_code == 200
        for headers in ({}, {APP_KEY_HEADER: "x" * 40}, {APP_KEY_HEADER: ""}):
            for path in ("/mcp", "/mcp/off"):
                refused = client.post(path, json=message, headers=headers).json()["result"]
                assert refused["isError"] is True and "PERMISSION_DENIED" in refused["content"][0]["text"]
            assert client.post("/tools/echo", json={}, headers=headers).status_code == 403
    assert from_env({"MCP_APP_KEY": key}).app_key == key
    assert from_env({"MCP_APP_KEY": "short"}).app_key is None and from_env({}).app_key is None
