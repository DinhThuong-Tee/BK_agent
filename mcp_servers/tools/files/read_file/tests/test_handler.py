"""The four tools of the sub-server ``files`` through the server's own way of running a tool: the folder is looked up at
each call, an outside agent gets nothing, and the server never writes. The rules themselves: tests/files/."""
from __future__ import annotations

from dataclasses import replace

import pytest

from mcp_servers.core.config import Config
from mcp_servers.core.errors import ErrorCode
from mcp_servers.core.executor import Executor
from mcp_servers.core.registry import load
from mcp_servers.services.work_folder import folder

CALLS = {"list_files": {}, "search_files": {"text": "một"}, "read_file": {"path": "a.md"},
         "draft_file_changes": {"summary": "x", "changes": [{"path": "a.md", "action": "delete"}]}}


@pytest.fixture
def executor():
    config = replace(Config(), strict=True)
    found = Executor(load(config), config)
    yield found
    found.close()


@pytest.fixture
def place(tmp_path):
    found = tmp_path / "mon-hoc"
    found.mkdir()
    (found / "a.md").write_text("một\nhai", encoding="utf-8")
    return found


def test_the_folder_is_read_again_at_each_call(executor, place):
    call = lambda name: executor.call(name, CALLS[name], trusted=True)
    assert call("read_file").error.code is ErrorCode.NOT_FOUND and "Cài đặt" in call("read_file").error.message
    folder.choose(place)
    assert call("read_file").structured == {"path": "a.md", "lines": "1-2/2", "text": "một\nhai"}
    assert call("list_files").structured["entries"][0]["path"] == "a.md"
    assert call("search_files").structured["lines"] == [{"path": "a.md", "line": 1, "text": "một"}]
    folder.clear()
    assert all(call(name).error.code is ErrorCode.NOT_FOUND for name in ("list_files", "search_files", "read_file"))


def test_an_outside_agent_gets_nothing_even_with_the_switch_on(executor, place):
    folder.choose(place)
    for name, arguments in CALLS.items():
        outcome = executor.call(name, arguments, trusted=False)
        assert outcome.error.code is ErrorCode.PERMISSION_DENIED and "mon-hoc" not in outcome.text(5000)


def test_the_server_never_writes(executor, place):
    folder.choose(place)
    assert executor.call("draft_file_changes", CALLS["draft_file_changes"], trusted=True).error.code is ErrorCode.PERMISSION_DENIED
    assert (place / "a.md").exists()


@pytest.mark.parametrize("path", ["../a.md", "C:\\Windows\\win.ini", "\\\\localhost\\c$\\x", "a.md:x", ".env", "NUL"])
def test_paths_outside_are_invalid(executor, place, path):
    folder.choose(place)
    assert executor.call("read_file", {"path": path}, trusted=True).error.code is ErrorCode.INVALID_INPUT
