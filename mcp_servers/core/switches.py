"""The sub-servers and their «Cho agent ngoài gọi» switches (docs/mcp_server_plan.md S11–S14; DECISIONS.md D6, D29,
D31).

Each tool sits in the folder of one topic sub-server (``tools/<server>/<tool>/``); the sub-servers come with the app, in
``mcp_servers/servers.yaml`` (``Config.servers_file``: title, description). Their switches are the user's, in
``data/mcp-switches.json`` (``Config.switches_file``: ``{"timetable": true}``), written by the MCP page of the app. While a sub-server is off the executor refuses an outside agent's call of its tools
(PERMISSION_DENIED) before the handler runs, except a tool with ``always_callable`` (``ping``). On never opens the
student's data: which tools an outside agent gets at all is their ``data`` label (core/registry.py; D32). The file is read at each
call: a change on the page counts at once. A sub-server it does not name is off, and so is every one when it cannot
be read.
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

HINT = ("Sinh viên bật «Cho agent ngoài gọi» cho server con {server} trên trang MCP của BK-Agent nếu muốn; không tự "
        "làm thay, không gọi lại trước khi sinh viên bật.")


def servers(path: Path) -> dict[str, dict]:
    """{sub-server: {title, description}} of servers.yaml; {} when it cannot be read."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        return {}
    return {name: entry for name, entry in data.items() if isinstance(entry, dict)} if isinstance(data, dict) else {}


def is_on(path: Path, server: str) -> bool:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(found, dict) and found.get(server) is True
