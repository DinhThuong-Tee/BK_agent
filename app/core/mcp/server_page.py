"""The app's side of the MCP server ``mcp_servers`` (đợt 2, docs/mcp_server_plan.md): what the MCP page shows of it,
its «Cho agent ngoài gọi» switches, and the drafts its drafting tools hand to the app.

- ``GET /v1/mcp/server``: its tools, read from their ``tool.yaml`` files (``server_link.manifests``, the files the
  server loads), and its state, read from the server itself at 127.0.0.1:8001 (``/readyz``: running or not, the tools
  it serves, those it left out and why). The tools are grouped by their ``switch`` (DECISIONS.md D6, D29).
- ``PUT /v1/mcp/server/switches/<group>``: one group's switch, in ``mcp_servers/switches.yaml``. It stops outside
  agents only; the app's own agent loop is never stopped by it (D22).
- ``POST /v1/mcp/server/drafts``: a drafting tool of the server (``approval: draft``, mcp_servers/core/forward.py)
  as one JSON-RPC ``tools/call``. The draft is made in a hidden session, waits for «Cho phép một lần» on the MCP page
  and answers with the receipt, exactly as the old MCP servers of the app did (``protocol.call_draft``); a group whose
  switch is off is refused before any draft (``protocol.NOT_ALLOWED``). It replaced ``POST /mcp/<server>`` of the old
  built-in servers, removed in đợt 2 (D30).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from app.core.http_guard import require_local_json, require_loopback_origin
from app.core.mcp import protocol, routes, server_link

router = APIRouter(tags=["mcp"])
ALWAYS = "Luôn gọi được"  # a tool without a switch (ping): no student data
UNKNOWN_GROUP = "Không có nhóm công tắc này."


class SwitchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external: bool


def _groups(names: set[str]) -> list[dict]:
    """The switch groups the tools name, with the title, description and state the page shows."""
    known = server_link.switch_groups()
    return [{"name": name, "title": str((known.get(name) or {}).get("title") or name),
             "description": str((known.get(name) or {}).get("description") or ""),
             "external": (known.get(name) or {}).get("external") is True} for name in sorted(names)]


def _tool(name: str, manifest: dict, served: set[str] | None) -> dict:
    drafts = manifest.get("approval") == "draft"
    return {"name": name, "full_name": f"mcp__{server_link.SERVER}__{name}", "title": manifest.get("title") or name,
            "description": " ".join(str(manifest.get("description") or "").split()),
            "skills": list(manifest.get("skills") or ()), "group": manifest.get("switch") or "",
            "runs": manifest.get("runs") or "local", "drafts": drafts, "read_only": not drafts,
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
            "groups": _groups({tool["group"] for tool in tools if tool["group"]}), "always": ALWAYS}


@router.put("/v1/mcp/server/switches/{group}", dependencies=[Depends(require_local_json)])
def put_switch(group: str, data: SwitchIn) -> dict:
    """«Cho agent ngoài gọi» for one group of the server's tools."""
    if group not in {manifest.get("switch") for manifest in server_link.manifests().values()}:
        raise HTTPException(404, UNKNOWN_GROUP)
    try:
        server_link.set_switch(group, data.external)
    except (KeyError, OSError):
        raise HTTPException(404, UNKNOWN_GROUP) from None
    return _groups({group})[0]


async def call_draft_tool(message: object, forward: protocol.Forward) -> dict:
    """One ``tools/call`` of a drafting tool of mcp_servers, answered as JSON-RPC (mcp_servers/core/forward.py reads
    it): the draft at ``POST /v1/drafts/<skill>/<tool>``, then the wait for the student on the MCP page."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or message.get("method") != "tools/call":
        return protocol.error(message.get("id") if isinstance(message, dict) else None, protocol.INVALID_REQUEST,
                              "Invalid Request")
    message_id, params = message.get("id"), message.get("params") or {}
    name = params.get("name") if isinstance(params, dict) else None
    manifest = server_link.manifests().get(name) if isinstance(name, str) else None
    if not manifest or manifest.get("approval") != "draft" or not manifest.get("skills"):
        return protocol.error(message_id, protocol.INVALID_PARAMS, f"Unknown tool: {name}")
    group = manifest.get("switch")
    if group and not server_link.switch_on(group):
        return protocol.error(message_id, protocol.NOT_ALLOWED,
                              f"Nhóm «{group}» chưa bật «Cho agent ngoài gọi» trên trang MCP của BK-Agent; sinh viên "
                              "bật ở đó thì agent ngoài mới gọi được.")
    arguments = params.get("arguments") or {}
    if not isinstance(arguments, dict):
        return protocol.result(message_id, protocol.tool_text("Đối số của tool phải là một object JSON.", failed=True))
    arguments = {key: value for key, value in arguments.items() if value is not None}
    path = f"/v1/drafts/{manifest['skills'][0]}/{name}"
    return await protocol.call_draft({"name": server_link.SERVER}, {"name": name, "method": "POST", "path": path},
                                     arguments, path, arguments, forward, message_id)


@router.post("/v1/mcp/server/drafts", dependencies=[Depends(require_local_json)], include_in_schema=False)
async def server_draft(request: Request) -> JSONResponse:
    try:
        message = protocol.parse(await request.body())
    except ValueError:
        return JSONResponse(protocol.error(None, protocol.PARSE_ERROR, "Parse error"), status_code=400)
    return JSONResponse(await call_draft_tool(message, routes.forwarder(request.app, request.url.port or 8000)))
