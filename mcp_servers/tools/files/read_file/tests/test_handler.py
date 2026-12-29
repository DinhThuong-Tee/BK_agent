"""The five tools of the sub-server ``files`` through the server's own way of running a tool: the switch is looked at at
each call, an outside agent gets nothing, and the server never writes. The rules themselves: tests/files/."""
from __future__ import annotations

from dataclasses import replace

import pytest

from mcp_servers.core.config import Config
from mcp_servers.core.errors import ErrorCode
from mcp_servers.core.executor import Executor
from mcp_servers.core.registry import load
from mcp_servers.services.computer_files import places



def calls(place):
    here = places.real(place).replace("\\", "/")
    return {"list_files": {"folder": here}, "search_files": {"text": "một", "folder": here}, "read_file": {"path": f"{here}/a.md"},
            "edit_file_copy": {"summary": "x", "path": f"{here}/a.md", "edits": [{"old": "một", "new": "hai"}]},
            "draft_file_changes": {"summary": "x", "changes": [{"path": f"{here}/a.md", "action": "delete"}]}}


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


def test_the_switch_is_looked_at_at_each_call(executor, place):
    call = lambda name: executor.call(name, calls(place)[name], trusted=True)
    path = calls(place)["read_file"]["path"]
    assert call("read_file").error.code is ErrorCode.NOT_FOUND and "Cài đặt" in call("read_file").error.message
    places.switch(True)
    assert call("read_file").structured == {"path": path, "lines": "1-2/2", "text": "một\nhai"}
    assert call("list_files").structured["entries"][0]["path"] == path
    assert [(file["path"], file["lines"]) for file in call("search_files").structured["files"]] == [(path, [{"line": 1, "text": "một"}])]
    places.switch(False)
    assert all(call(name).error.code is ErrorCode.NOT_FOUND for name in ("list_files", "search_files", "read_file"))


def test_an_outside_agent_gets_nothing_even_with_the_switch_on(executor, place):
    places.switch(True)
    for name, arguments in calls(place).items():
        outcome = executor.call(name, arguments, trusted=False)
        assert outcome.error.code is ErrorCode.PERMISSION_DENIED and "mon-hoc" not in outcome.text(5000)


def test_the_server_never_writes(executor, place):
    places.switch(True)
    for name in ("draft_file_changes", "edit_file_copy"):
        assert executor.call(name, calls(place)[name], trusted=True).error.code is ErrorCode.PERMISSION_DENIED
    assert (place / "a.md").read_text(encoding="utf-8") == "một\nhai" and len(list(place.iterdir())) == 1


@pytest.mark.parametrize("path", ["a.md", "../a.md", "\\\\localhost\\c$\\x", "C:/a.md:x", "C:/x/.env", "C:/NUL", "C:/Windows.old/x"])
def test_paths_outside_are_invalid(executor, place, path):
    places.switch(True)
    assert executor.call("read_file", {"path": path}, trusted=True).error.code is ErrorCode.INVALID_INPUT
