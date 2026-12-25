"""Tool ``ping``: the preflight of every skill (docs/mcp_server_plan.md, «Lớp 1»). An agent outside the app is told of
the tools it may call only."""
from __future__ import annotations

from mcp_servers.core.config import SERVER_NAME, VERSION


def run(arguments: dict, context) -> dict:
    registry = context.registry
    return {"server": SERVER_NAME, "version": VERSION, "tools": registry.names(context.trusted),
            "servers": registry.servers(context.trusted),
            "rejected": [{"tool": name, "reasons": list(reasons)} for name, reasons in sorted(registry.rejected.items())]}
