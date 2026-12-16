"""The student's «Cho agent ngoài gọi» switches (docs/mcp_server_plan.md, R6; DECISIONS.md D6, D29).

A tool names in its tool.yaml (``switch``) the group whose switch lets an outside agent call it. The groups and their
state live in ``mcp_servers/switches.yaml`` (``Config.switch_file``; until đợt 2 each was the ``external`` of an old
MCP server of the app's MCP tab, whose names the groups keep). The MCP page of the app turns them on or off. While a
group is off the executor refuses the call (PERMISSION_DENIED) before the handler runs. The file is read at each call:
a change on the page counts at once. A group that cannot be read counts as off.
"""
from __future__ import annotations

from pathlib import Path

import yaml

HINT = ("Sinh viên bật «Cho agent ngoài gọi» cho nhóm {server} trên trang MCP của BK-Agent nếu muốn; không tự làm "
        "thay, không gọi lại trước khi sinh viên bật.")


def groups(path: Path) -> dict[str, dict]:
    """{group: {title, description, external}} of the switch file; {} when it cannot be read."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        return {}
    return {name: entry for name, entry in data.items() if isinstance(entry, dict)} if isinstance(data, dict) else {}


def is_on(path: Path, group: str) -> bool:
    return groups(path).get(group, {}).get("external") is True
