"""The app's link to the MCP server mcp_servers (app/core/mcp/server_link.py; docs/mcp_server_plan.md bước 4h).
tests/conftest.py puts the server in this process; nothing here opens the real port."""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

from app.core import address
from app.core.mcp import server_link

ROOT = Path(__file__).resolve().parents[2]


def test_manifests_are_the_servers_tool_folders():
    found = server_link.manifests()
    folders = {path.parent.name: path.parent.parent.name for path in (ROOT / "mcp_servers" / "tools").glob("*/*/tool.yaml")
               if not path.parent.parent.name.startswith("_")}
    assert set(found) == set(folders) and "ping" in found
    assert all(found[name]["server"] == server for name, server in folders.items())
    assert server_link.server_names() == set(folders.values()) == set(server_link.servers())
    assert server_link.manifests() is found  # read again only when a file changes


def test_a_call_gives_the_structured_result_or_the_error_code():
    done = server_link.call("school_week", {"day": "2026-12-16"})
    assert not done["failed"] and isinstance(done["data"], dict)
    refused = server_link.call("school_week", {"day": "2026-02-30"})
    assert refused["failed"] and refused["code"] == "INVALID_INPUT" and refused["text"]
    assert server_link.call("no_such_tool", {})["failed"]


def test_the_key_is_long_and_random_per_start():
    assert len(server_link.KEY) >= 32


class FakeProcess:
    pid = 4242

    def __init__(self):
        self.ended = False

    def poll(self):
        return 0 if self.ended else None

    def terminate(self):
        self.ended = True

    def wait(self, timeout=None):
        return 0


def test_start_hands_the_key_to_the_server_it_opens_and_stop_ends_it(monkeypatch):
    opened = []

    def popen(command, **options):
        opened.append((command, options))
        return FakeProcess()

    monkeypatch.setattr(server_link.address, "port_free", lambda port: True)
    monkeypatch.setattr(server_link.subprocess, "Popen", popen)
    monkeypatch.setattr(server_link.win_job, "tie", lambda process, label: None)
    monkeypatch.setitem(server_link._state, "process", None)
    assert server_link.start()
    command, options = opened[0]
    assert command[-2:] == ["-m", "mcp_servers.server"] and options["env"]["MCP_APP_KEY"] == server_link.KEY
    assert options["env"]["BK_AGENT_PORT"] == "8000" and options["env"]["BK_AGENT_MCP_PORT"] == "8001"
    process = server_link._state["process"]
    assert server_link.start() and len(opened) == 1  # already open
    server_link.stop()
    assert process.ended and server_link._state["process"] is None


def test_a_busy_port_is_left_alone(monkeypatch):
    def popen(*args, **kwargs):
        raise AssertionError("no second server")

    monkeypatch.setattr(server_link.address, "port_free", lambda port: False)
    monkeypatch.setattr(server_link.subprocess, "Popen", popen)
    monkeypatch.setitem(server_link._state, "process", None)
    assert server_link.start() is False


def test_a_server_that_ends_by_itself_is_opened_again_but_not_for_ever(monkeypatch):
    opened = []

    def popen(*args, **kwargs):
        opened.append(FakeProcess())
        return opened[-1]

    monkeypatch.setattr(server_link.address, "port_free", lambda port: True)
    monkeypatch.setattr(server_link.subprocess, "Popen", popen)
    monkeypatch.setattr(server_link.win_job, "tie", lambda process, label: None)
    monkeypatch.setattr(server_link, "_opened_again", [])
    monkeypatch.setitem(server_link._state, "process", None)
    server_link.keep_open()
    assert not opened  # the app never opened one: run_local, tests
    server_link.start()
    server_link.keep_open()
    assert len(opened) == 1  # it runs
    for _ in range(server_link.AGAIN + 2):
        opened[-1].ended = True
        server_link.keep_open()
    assert len(opened) == 1 + server_link.AGAIN
    monkeypatch.setattr(server_link, "readiness", lambda: {"ready": True})
    assert server_link.restart() and len(opened) == 2 + server_link.AGAIN  # the button still does
    server_link.stop()


def test_the_button_opens_it_again_while_the_old_one_still_has_the_port(monkeypatch):
    """A real process with a real port: closing its job only asks Windows to end it."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    listen = f"import socket, time; s = socket.create_server(('127.0.0.1', {port})); time.sleep(60)"
    real = subprocess.Popen
    monkeypatch.setattr(server_link.subprocess, "Popen", lambda command, **options: real([sys.executable, "-c", listen]))
    monkeypatch.setattr(server_link.address, "mcp_port", lambda: port)
    monkeypatch.setattr(server_link, "readiness", lambda: None if address.port_free(port) else {"ready": True})
    monkeypatch.setitem(server_link._state, "process", None)
    try:
        assert server_link.start()
        first = server_link._state["process"]
        while address.port_free(port):
            time.sleep(0.05)
        assert server_link.restart()
        assert first.poll() is not None and server_link._state["process"].poll() is None
    finally:
        server_link.stop()
