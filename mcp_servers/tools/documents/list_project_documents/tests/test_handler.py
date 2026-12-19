"""Tool list_project_documents: tested with list_projects (mcp_servers/tools/documents/list_projects/tests/test_handler.py)."""
from __future__ import annotations

from mcp_servers.tests.app_tools import executor, read


def test_the_id_is_required() -> None:
    run, seen = executor(read({}))
    assert run.call("list_project_documents", {"project_id": ""}).error.code.value == "INVALID_INPUT" and seen == []
