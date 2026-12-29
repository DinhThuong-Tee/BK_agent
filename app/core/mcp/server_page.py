"""The app's side of the MCP server ``mcp_servers`` (đợt 2, docs/mcp_server_plan.md): what the MCP page shows of it,
its topic sub-servers with their «Cho agent ngoài gọi» switches, and the drafts its drafting tools hand to the app.

- ``GET /v1/mcp/server``: its tools, read from their ``tool.yaml`` files (``server_link.manifests``, the files the
  server loads), and its state, read from the server itself at 127.0.0.1:8001 (``/readyz``: running or not, the tools
  it serves, those it left out and why). The tools are grouped by their sub-server (``mcp_servers/servers.yaml``,
  folder ``tools/<server>/``; owner, 2026-12-18), each with its own MCP address ``/mcp/<server>``.
- ``PUT /v1/mcp/server/switches/<server>``: one sub-server's switch, in ``data/mcp-switches.json``. It stops outside
  agents only; the app's own agent loop is never stopped by it (D22).
- ``POST /v1/mcp/server/drafts``: a drafting tool of the server (``approval: draft``, mcp_servers/core/forward.py)
  as one JSON-RPC ``tools/call``. The draft is made in a hidden session, waits for «Cho phép một lần» on the MCP page
  and answers with the receipt, exactly as the old MCP servers of the app did (``protocol.call_draft``). A draft is on the
  student's own calendar or registration, so only a call with the app's key makes one (owner, 2026-12-25; D32); any
  other is refused before any draft (``protocol.NOT_ALLOWED``), whatever the switches say. It replaced
  ``POST /mcp/<server>`` of the old built-in servers, removed in đợt 2 (D30).
"""
from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from app.core.http_guard import require_local_json, require_loopback_origin
from app.core.mcp import protocol, routes, server_link

router = APIRouter(tags=["mcp"])
UNKNOWN_SERVER = "Không có server con này."
NOT_SAVED = "Chưa lưu được công tắc vào ổ đĩa nên nó giữ như cũ; hãy thử lại."
APP_ONLY = "Tool này ghi vào lịch hay đăng ký của người dùng BK-Agent, chỉ agent của BK-Agent gọi được."


class SwitchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external: bool


def _servers(names: set[str]) -> list[dict]:
    """The sub-servers, in the order of ``servers.yaml`` (a folder the file lacks after them), with the title,
    description, switch and MCP address the page shows."""
    known = server_link.servers()
    order = [name for name in known if name in names] + sorted(names - set(known))
    return [{"name": name, "title": str((known.get(name) or {}).get("title") or name),
             "description": str((known.get(name) or {}).get("description") or ""),
             "external": server_link.switch_on(name),
             "url": f"{server_link.URL}/mcp/{name}"} for name in order]


def _outside(manifest: dict) -> str:
    """What an agent outside the app gets of the tool (mcp_servers/core/registry.py, ``data``): "shared" (as the app's
    agent), "arguments" (it sends its own user's data), "sign_in" (its user signs in to a new window) or "none"."""
    data = manifest.get("data")
    if data == "caller":
        return "sign_in" if (manifest.get("outside") or {}).get("sign_in") is True else "arguments"
    return "shared" if data == "shared" else "none"


def _tool(name: str, manifest: dict, served: set[str] | None) -> dict:
    drafts = manifest.get("approval") == "draft"
    return {"name": name, "full_name": f"mcp__{manifest['server']}__{name}", "title": manifest.get("title") or name,
            "description": " ".join(str(manifest.get("description") or "").split()),
            "skills": list(manifest.get("skills") or ()), "server": manifest["server"],
            "always": manifest.get("always_callable") is True, "outside": _outside(manifest),
            "outside_schema": (manifest.get("outside") or {}).get("inputSchema"),
            "runs": manifest.get("runs") or "local", "drafts": drafts, "read_only": not drafts,
            "version": str(manifest.get("version") or ""), "timeout_s": manifest.get("timeout_s"),
            "input_schema": manifest.get("inputSchema") or {}, "output_schema": manifest.get("outputSchema") or {},
            "served": None if served is None else name in served}


@router.get("/v1/mcp/server", dependencies=[Depends(require_loopback_origin)])
def server_state() -> dict:
    manifests = server_link.manifests()
    ready = server_link.readiness()
    served = set(ready.get("tools") or ()) if ready else None
    tools = [_tool(name, manifest, served) for name, manifest in sorted(manifests.items())]
    status = {"running": ready is not None, "ready": bool(ready and ready.get("ready")),
              "version": (ready or {}).get("version"), "served": len(served or ()),
              "rejected": list((ready or {}).get("rejected") or ()),
              "app_upstream": (ready or {}).get("app_upstream")}
    return {"name": server_link.SERVER, "url": f"{server_link.URL}/mcp", "status": status, "tools": tools,
            "servers": _servers({tool["server"] for tool in tools})}


@router.put("/v1/mcp/server/switches/{server}", dependencies=[Depends(require_local_json)])
def put_switch(server: str, data: SwitchIn) -> dict:
    """«Cho agent ngoài gọi» for one sub-server."""
    if server not in {manifest["server"] for manifest in server_link.manifests().values()}:
        raise HTTPException(404, UNKNOWN_SERVER)
    try:
        server_link.set_switch(server, data.external)
    except KeyError:
        raise HTTPException(404, UNKNOWN_SERVER) from None
    except OSError:
        raise HTTPException(500, NOT_SAVED) from None
    return _servers({server})[0]


async def call_draft_tool(message: object, forward: protocol.Forward) -> dict:
    """One ``tools/call`` of a drafting tool of mcp_servers, answered as JSON-RPC (mcp_servers/core/forward.py reads
    it): the draft at ``POST /v1/drafts/<skill>/<tool>``, then the wait for the student on the MCP page. The caller has
    checked that the message is the app's own (``server_draft``)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or message.get("method") != "tools/call":
        return protocol.error(message.get("id") if isinstance(message, dict) else None, protocol.INVALID_REQUEST,
                              "Invalid Request")
    message_id, params = message.get("id"), message.get("params") or {}
    name = params.get("name") if isinstance(params, dict) else None
    manifest = server_link.manifests().get(name) if isinstance(name, str) else None
    if not manifest or manifest.get("approval") != "draft" or not manifest.get("skills"):
        return protocol.error(message_id, protocol.INVALID_PARAMS, f"Unknown tool: {name}")
    server = manifest["server"]
    arguments = params.get("arguments") or {}
    if not isinstance(arguments, dict):
        return protocol.result(message_id, protocol.tool_text("Đối số của tool phải là một object JSON.", failed=True))
    arguments = {key: value for key, value in arguments.items() if value is not None}
    path = f"/v1/drafts/{manifest['skills'][0]}/{name}"
    return await protocol.call_draft({"name": server}, {"name": name, "method": "POST", "path": path},
                                     arguments, path, arguments, forward, message_id)


@router.post("/v1/mcp/server/drafts", dependencies=[Depends(require_local_json)], include_in_schema=False)
async def server_draft(request: Request) -> JSONResponse:
    try:
        message = protocol.parse(await request.body())
    except ValueError:
        return JSONResponse(protocol.error(None, protocol.PARSE_ERROR, "Parse error"), status_code=400)
    if not hmac.compare_digest(request.headers.get(server_link.HEADER, "").encode(), server_link.KEY.encode()):
        return JSONResponse(protocol.error(message.get("id") if isinstance(message, dict) else None,
                                           protocol.NOT_ALLOWED, APP_ONLY))
    return JSONResponse(await call_draft_tool(message, routes.forwarder(request.app, request.url.port or 8000)))
