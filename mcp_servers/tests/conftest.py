"""Fake tools in a temporary tools folder, loaded from their files (``tools_package=None``)."""
from __future__ import annotations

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
            "annotations": {"readOnlyHint": True}, "skills": ["wayfinding"], "timeout_s": 2}
    data.update(changes)
    return {key: value for key, value in data.items() if value is not None}


@pytest.fixture
def tools_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "tools"
    folder.mkdir()
    return folder


@pytest.fixture
def config(tools_dir: Path, tmp_path: Path) -> Config:
    return replace(Config(), tools_dir=tools_dir, tools_package=None, allowed_hosts=("testserver",),
                   results_dir=tmp_path / "results", allowed_roots=(tmp_path / "data",), max_output_chars=500)


@pytest.fixture
def add_tool(tools_dir: Path):
    def add(tool: str, code: str = ECHO, folder: str | None = None, raw_yaml: str | None = None, **changes) -> Path:
        """Folder ``tool`` (or ``folder``); ``changes`` override manifest fields, None removes one."""
        path = tools_dir / (folder or tool)
        path.mkdir()
        text = raw_yaml if raw_yaml is not None else yaml.safe_dump(manifest(tool, **changes), allow_unicode=True)
        (path / "tool.yaml").write_text(text, encoding="utf-8")
        (path / "handler.py").write_text(textwrap.dedent(code), encoding="utf-8")
        return path
    return add
