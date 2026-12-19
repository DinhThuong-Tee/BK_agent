"""Tool ping: names the server, the tools served and the ones left out."""
from __future__ import annotations

from types import SimpleNamespace

from mcp_servers.core.registry import Registry
from mcp_servers.tools.system.ping import handler


def test_ping_lists_served_and_rejected_tools() -> None:
    registry = Registry(tools={"b": SimpleNamespace(server="system"), "a": SimpleNamespace(server="campus")},
                        rejected={"bad": ["thiếu tool.yaml"]})
    answer = handler.run({}, SimpleNamespace(registry=registry))
    assert answer == {"server": "mcp_servers", "version": answer["version"], "tools": ["a", "b"],
                      "servers": {"campus": ["a"], "system": ["b"]},
                      "rejected": [{"tool": "bad", "reasons": ["thiếu tool.yaml"]}]}
