"""The app's own MCP client (docs/mcp_plan.md M4): the agent loop reads the tools of mcp_servers/ and calls them
through ``protocol.handle`` in process (no socket), as the app's own agent (``external=False``: the «Cho agent ngoài
gọi» switch does not apply to it; owner, 2026-12-11).

The forward (a request to the app itself) comes from composition: app/main.py calls ``attach`` with
``routes.forwarder(app)``. ``servers()`` is every server of mcp_servers/: the built-in skills', the core's and the
ones the student added on the MCP page, wrapping the app's API or (``remote_url``) outside the app. ``call`` runs a
reading tool of the app's own servers with no question asked; ``call_approved`` runs a tool the student allowed for
this one call in the chat (a write tool of a server they made; app/core/agent/mcp_tools.py), straight to its endpoint
since the approval was given there, not on the MCP page. A drafting tool (``/v1/drafts/…``) never runs from here: in
the chat a draft ends at the chat's own card.

``servers()`` reads the folder again only when a YAML file under it changed (the loop asks once per step)."""
from __future__ import annotations

import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from app.core.mcp import catalog, endpoints, protocol

_forward: protocol.Forward | None = None
_cache: dict = {"stamp": None, "servers": ()}


def attach(forward: protocol.Forward | None) -> None:
    """Composition (app/main.py) gives the forward to the app itself; None detaches (tests)."""
    global _forward
    _forward = forward


def attached() -> bool:
    return _forward is not None


def _stamp() -> tuple:
    """Every YAML file under mcp_servers/ with its time and size: the catalogue changed when this did."""
    found = []
    for folder, _, files in os.walk(catalog.MCP_ROOT):
        for name in files:
            if name.endswith(".yaml"):
                info = os.stat(os.path.join(folder, name))
                found.append((folder, name, info.st_mtime_ns, info.st_size))
    return tuple(sorted(found))


def servers() -> tuple[dict, ...]:
    """Every server, as catalog.list_servers gives them."""
    stamp = _stamp()
    if stamp != _cache["stamp"]:
        _cache["servers"] = tuple(catalog.list_servers())
        _cache["stamp"] = stamp
    return _cache["servers"]


def reads(tool: dict) -> bool:
    """A tool that only reads: no approval, no draft (endpoints.Endpoint)."""
    endpoint = endpoints.Endpoint(tool["method"], tool["path"])
    return endpoint.read_only and not endpoint.drafts


def drafts(tool: dict) -> bool:
    return endpoints.Endpoint(tool["method"], tool["path"]).drafts


def _run(make: Callable[[], object]):
    """Run a coroutine to the end from synchronous code, in a thread of its own (the caller's may run a loop)."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(make())).result()


def call(server: str, tool: str, arguments: dict) -> dict:
    """``tools/call`` of one reading tool: ``{"text", "failed"}``. A tool that is not a reading one is refused here,
    before any request (the loop offers only reading ones)."""
    if _forward is None:
        raise RuntimeError("MCP client is not attached (app/main.py)")
    found = next((item for item in servers() if item["name"] == server), None)
    entry = next((item for item in found["tools"] if item["name"] == tool), None) if found else None
    if entry is None or not reads(entry):
        raise KeyError(f"{server}/{tool}")
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
    forward = _forward
    answer = _run(lambda: protocol.handle(server, message, forward, external=False)) or {}
    if "error" in answer:
        return {"text": str(answer["error"].get("message") or "Lỗi MCP."), "failed": True}
    value = answer.get("result") or {}
    text = "\n".join(item.get("text", "") for item in value.get("content") or () if item.get("type") == "text")
    return {"text": text, "failed": bool(value.get("isError"))}


def _entry(server: str, tool: str) -> dict:
    found = next((item for item in servers() if item["name"] == server and not item["remote_url"]), None)
    entry = next((item for item in found["tools"] if item["name"] == tool), None) if found else None
    if entry is None:
        raise KeyError(f"{server}/{tool}")
    return entry


def check(server: str, tool: str, arguments: dict) -> dict:
    """The arguments as the tool's params take them (catalog.CatalogError says what is wrong), before any approval."""
    return catalog.check_arguments(_entry(server, tool)["params"], arguments)


def call_approved(server: str, tool: str, arguments: dict) -> dict:
    """``{"text", "failed"}`` of a tool of the app's own servers the student allowed for this call in the chat."""
    if _forward is None:
        raise RuntimeError("MCP client is not attached (app/main.py)")
    entry = _entry(server, tool)
    if drafts(entry):
        raise KeyError(f"{server}/{tool}")  # drafts end at the chat's own card, never here
    url, query, body = endpoints.request_for(entry["method"], entry["path"], check(server, tool, arguments))
    forward = _forward
    status, text = _run(lambda: forward(entry["method"], url, query, body))
    if len(text) > protocol.MAX_RESULT_CHARS:
        text = text[:protocol.MAX_RESULT_CHARS] + "\n… (đã cắt bớt)"
    return {"text": text if status < 400 else f"HTTP {status}: {text}", "failed": status >= 400}
