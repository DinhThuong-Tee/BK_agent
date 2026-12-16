"""The student's «Cho agent ngoài gọi» switches (docs/mcp_server_plan.md, R6; DECISIONS.md D6).

A tool names in its tool.yaml (``switch``) the app's MCP server whose switch lets an outside agent call it: the same
server that served the tool before (mcp_servers/<server>/server.yaml, ``external``; the MCP page of the app turns it
on or off). While it is off the executor refuses the call (PERMISSION_DENIED) before the handler runs, so this server
shows an outside agent no more than the app's own MCP endpoints did. The file is read at each call: a change on the
page counts at once. A server that cannot be read counts as off.
"""
from __future__ import annotations

from pathlib import Path

import yaml

HINT = ("Sinh viên bật «Cho agent ngoài gọi» cho server {server} trên trang MCP của BK-Agent nếu muốn; không tự làm "
        "thay, không gọi lại trước khi sinh viên bật.")


def is_on(root: Path, server: str) -> bool:
    try:
        data = yaml.safe_load((root / server / "server.yaml").read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        return False
    return isinstance(data, dict) and data.get("external") is True and not data.get("url")
