"""A new tool folder from tools/_template (docs/mcp_server_plan.md, «Thêm tool»):

    .\\.venv\\Scripts\\python.exe -X utf8 -m mcp_servers.scripts.new_tool <tên_tool> --server <server con> --skill <id-skill> [--runs app]

writes tools/<server con>/<tên_tool>/ (tool.yaml, handler.py, __init__.py, tests/); the sub-server must be one of
mcp_servers/servers.yaml (add it there first, with its folder's __init__.py, for a new topic). Then fill the TODO lines of tool.yaml (the
description says when to use the tool and when not), write the handler, and run the tests. The new tool is ``data: owner``:
agents outside the app do not see it until its label says otherwise. An existing folder is never overwritten.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mcp_servers.core import switches
from mcp_servers.core.config import Config
from mcp_servers.core.registry import MAX_NAME, NAME, SKILL_ID

TEMPLATE = "_template"
FILES = {"tool.yaml.tmpl": "tool.yaml", "handler.py.tmpl": "handler.py", "tests/test_handler.py.tmpl": "tests/test_handler.py"}


def create(name: str, skills: list[str], runs: str = "local", tools_dir: Path | None = None,
           server: str = "system", servers_file: Path | None = None) -> Path:
    tools_dir = tools_dir or Config().tools_dir
    if server not in switches.servers(servers_file or Config().servers_file):
        raise ValueError(f"không có server con «{server}» trong servers.yaml")
    if not NAME.match(name) or len(name) > MAX_NAME:
        raise ValueError(f"tên tool «{name}» phải là snake_case, tối đa {MAX_NAME} ký tự, không có «__»")
    bad = [skill for skill in skills if not SKILL_ID.match(skill)]
    if bad:
        raise ValueError(f"id skill không hợp lệ: {', '.join(bad)}")
    if runs not in ("local", "app"):
        raise ValueError("runs phải là local hoặc app")
    folder = tools_dir / server / name
    if any(path.is_dir() for path in tools_dir.glob(f"*/{name}")):
        raise ValueError(f"đã có tool {name} ở một server con")
    if folder.exists():
        raise ValueError(f"đã có {folder}")
    values = {"name": name, "server": server, "title": name.replace("_", " ").capitalize(), "skills": ", ".join(skills),
              "skills_text": ", ".join(skills) or "TODO", "runs": runs}
    for source, target in FILES.items():
        text = (tools_dir / TEMPLATE / source).read_text(encoding="utf-8")
        for key, value in values.items():
            text = text.replace("{{" + key + "}}", value)
        path = folder / target
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    if not (folder.parent / "__init__.py").exists():
        (folder.parent / "__init__.py").write_text("", encoding="utf-8")
    for package in (folder, folder / "tests"):
        (package / "__init__.py").write_text("", encoding="utf-8")
    return folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tạo thư mục tool MCP mới từ tools/_template.")
    parser.add_argument("name")
    parser.add_argument("--server", required=True, help="server con (một khóa của mcp_servers/servers.yaml)")
    parser.add_argument("--skill", action="append", default=[], help="id skill dùng tool (lặp lại được)")
    parser.add_argument("--runs", choices=("local", "app"), default="local")
    args = parser.parse_args(argv)
    try:
        folder = create(args.name, args.skill, args.runs, server=args.server)
    except ValueError as failure:
        print(f"Lỗi: {failure}", file=sys.stderr)
        return 1
    print(f"Đã tạo {folder}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
