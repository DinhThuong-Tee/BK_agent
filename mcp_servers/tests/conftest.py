"""Fake tools in a temporary tools folder, loaded from their files (``tools_package=None``). A fake tool sits in the
sub-server ``test`` (``tools/test/<tool>/``) unless it names another, and is ``data: shared`` (any caller may call it;
test_outside.py checks the other labels); the temporary servers.yaml has ``test`` and
``other``, both with «Cho agent ngoài gọi» on, so calls from tests pass the switch (test_switches.py checks off)."""
from __future__ import annotations

import json
import textwrap
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from mcp_servers.core.config import Config

ECHO = """
def run(arguments, context):
    return {"echo": arguments.get("text", ""), "dry_run": context.dry_run}
"""


def manifest(tool: str, **changes) -> dict:
    data = {"name": tool, "description": f"Tool thử {tool}: trả lại chữ nhận được, chỉ dùng trong test.",
            "endpoint": {"method": "POST", "path": f"/tools/{tool}"},
            "inputSchema": {"type": "object", "properties": {"text": {"type": "string", "maxLength": 50}},
                            "additionalProperties": False},
            "outputSchema": {"type": "object", "properties": {"echo": {"type": "string"}}, "required": ["echo"]},
            "annotations": {"readOnlyHint": True}, "skills": ["wayfinding"], "timeout_s": 2,
            "data": "shared"}
    data.update(changes)
    return {key: value for key, value in data.items() if value is not None}


@pytest.fixture
def tools_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "tools"
    folder.mkdir()
    return folder


SERVERS = {"test": {"title": "Thử", "description": "Server con của test"},
           "other": {"title": "Khác", "description": "Server con thứ hai"}}


@pytest.fixture
def servers_file(tmp_path: Path) -> Path:
    path = tmp_path / "servers.yaml"
    path.write_text(yaml.safe_dump(SERVERS, allow_unicode=True), encoding="utf-8")
    return path


@pytest.fixture
def switches_file(tmp_path: Path) -> Path:
    path = tmp_path / "mcp-switches.json"
    path.write_text(json.dumps(dict.fromkeys(SERVERS, True)), encoding="utf-8")
    return path


@pytest.fixture
def config(tools_dir: Path, tmp_path: Path, servers_file: Path, switches_file: Path) -> Config:
    return replace(Config(), tools_dir=tools_dir, tools_package=None, allowed_hosts=("testserver",),
                   results_dir=tmp_path / "results", allowed_roots=(tmp_path / "data",), max_output_chars=500,
                   servers_file=servers_file, switches_file=switches_file)


@pytest.fixture
def add_tool(tools_dir: Path):
    def add(tool: str, code: str = ECHO, folder: str | None = None, raw_yaml: str | None = None, server: str = "test",
            **changes) -> Path:
        """Folder ``tools/<server>/<tool>`` (or ``folder`` for the tool's); ``changes`` override manifest fields, None
        removes one."""
        path = tools_dir / server / (folder or tool)
        path.mkdir(parents=True)
        text = raw_yaml if raw_yaml is not None else yaml.safe_dump(manifest(tool, **changes), allow_unicode=True)
        (path / "tool.yaml").write_text(text, encoding="utf-8")
        (path / "handler.py").write_text(textwrap.dedent(code), encoding="utf-8")
        return path
    return add
