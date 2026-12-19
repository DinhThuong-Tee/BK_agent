"""Tool ``ping``: the preflight of every skill (docs/mcp_server_plan.md, «Lớp 1»)."""
from __future__ import annotations

from mcp_servers.core.config import SERVER_NAME, VERSION


def run(arguments: dict, context) -> dict:
    registry = context.registry
    return {"server": SERVER_NAME, "version": VERSION, "tools": registry.names(), "servers": registry.servers(),
            "rejected": [{"tool": name, "reasons": list(reasons)} for name, reasons in sorted(registry.rejected.items())]}
