"""R6 (DECISIONS.md D6): a tool runs for an outside agent only while the app's MCP server it names (``switch``) has
«Cho agent ngoài gọi» on, as the app's own MCP endpoints did; off, missing or unreadable is PERMISSION_DENIED before the
handler runs. Every served tool but ping names one."""
from __future__ import annotations

from dataclasses import replace

import pytest

from mcp_servers.core import switches
from mcp_servers.core.config import Config
from mcp_servers.core.executor import Executor
from mcp_servers.core.registry import load


@pytest.fixture
def servers(tmp_path):
    root = tmp_path / "servers"
    for name, text in {"on": "external: true\n", "off": "external: false\n", "remote": "external: true\nurl: https://x\n",
                       "broken": "external: [\n"}.items():
        (root / name).mkdir(parents=True)
        (root / name / "server.yaml").write_text(text, encoding="utf-8")
    return root


def test_the_switch_is_read_from_the_server_file(servers) -> None:
    assert switches.is_on(servers, "on") is True
    for name in ("off", "remote", "broken", "missing"):
        assert switches.is_on(servers, name) is False, name


@pytest.mark.parametrize("server, ok", [("on", True), ("off", False), ("broken", False)])
def test_a_call_runs_only_while_the_switch_is_on(config, add_tool, servers, tmp_path, server, ok) -> None:
    marker = tmp_path / "ran"
    add_tool("echo", switch=server, code=f"def run(a, c):\n    open({str(marker)!r}, 'w').close()\n    return {{'echo': 'x'}}\n")
    executor = Executor(load(replace(config, switch_root=servers), env={}), replace(config, switch_root=servers))
    outcome = executor.call("echo", {"text": "hi"})
    executor.close()
    assert outcome.ok is ok and marker.exists() is ok
    if not ok:
        assert outcome.error.code.value == "PERMISSION_DENIED" and server in outcome.error.hint


def test_a_tool_naming_an_unknown_server_is_left_out(config, add_tool, servers) -> None:
    add_tool("echo", switch="nope")
    registry = load(replace(config, switch_root=servers), env={})
    assert registry.get("echo") is None and "switch" in " ".join(registry.rejected["echo"])


def test_every_tool_but_ping_names_a_switch_of_the_repo() -> None:
    registry = load(replace(Config(), strict=True))
    assert {name for name, tool in registry.tools.items() if not tool.manifest.switch} == {"ping"}
    assert all(switches.is_on.__module__ and (Config().switch_root / tool.manifest.switch / "server.yaml").is_file()
               for tool in registry.tools.values() if tool.manifest.switch)


def test_the_apps_own_calls_pass_a_switch_that_is_off(config, add_tool, servers) -> None:
    """Bước 4h (owner, 2026-12-16): the app's agent loop calls with the key it gave the server it started
    (MCP_APP_KEY); the switch stops every other caller, a wrong or missing key included, and stdio never has the key."""
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from mcp_servers.core.config import from_env
    from mcp_servers.core.registry import load
    from mcp_servers.server import APP_KEY_HEADER, create_app

    key = "k" * 40
    add_tool("echo", switch="off")
    config = replace(config, app_key=key, switch_root=servers)
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "echo", "arguments": {}}}
    with TestClient(create_app(config, load(config, env={}))) as client:
        app_call = client.post("/mcp", json=message, headers={APP_KEY_HEADER: key}).json()["result"]
        assert app_call["isError"] is False
        assert client.post("/tools/echo", json={}, headers={APP_KEY_HEADER: key}).status_code == 200
        for headers in ({}, {APP_KEY_HEADER: "x" * 40}, {APP_KEY_HEADER: ""}):
            refused = client.post("/mcp", json=message, headers=headers).json()["result"]
            assert refused["isError"] is True and "PERMISSION_DENIED" in refused["content"][0]["text"]
            assert client.post("/tools/echo", json={}, headers=headers).status_code == 403
    assert from_env({"MCP_APP_KEY": key}).app_key == key
    assert from_env({"MCP_APP_KEY": "short"}).app_key is None and from_env({}).app_key is None
