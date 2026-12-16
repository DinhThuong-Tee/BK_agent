"""HTTP side of the MCP tab: the management API the page uses (/v1/mcp/…) and the MCP endpoint itself
(POST /mcp/<server>, MCP Streamable HTTP with JSON responses). A tool's call reaches the app in process
(httpx ASGI transport), so it works whatever process listens on port 8000 and never leaves the machine.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from app.core.http_guard import require_local_json, require_loopback_origin, require_page_click
from app.core.mcp import approvals, catalog, drafts, endpoints, protocol, remote

router = APIRouter(tags=["mcp"])
FORWARD_TIMEOUT = 600.0  # a portal tool may wait for the sign-in in the Chrome window
NOT_FOUND = "Không có MCP server này."


def _server_or_404(name: str) -> dict:
    server = catalog.get_server(name)
    if server is None:
        raise HTTPException(404, NOT_FOUND)
    return server


def _with_url(request: Request, server: dict) -> dict:
    port = request.url.port or 8000
    return {**server, "url": f"http://127.0.0.1:{port}/mcp/{server['name']}",
            "tools": [{**tool, "read_only": endpoints.Endpoint(tool["method"], tool["path"]).read_only}
                      for tool in server["tools"]]}


@router.get("/v1/mcp/servers", dependencies=[Depends(require_loopback_origin)])
def list_servers(request: Request) -> dict:
    return {"servers": [_with_url(request, server) for server in catalog.list_servers()]}


@router.get("/v1/mcp/endpoints", dependencies=[Depends(require_loopback_origin)])
def list_endpoints(request: Request) -> dict:
    """The app's routes a tool may wrap, for the page's endpoint list."""
    return {"endpoints": [item.as_dict() for item in endpoints.available(request.app.openapi())]}


@router.post("/v1/mcp/servers", dependencies=[Depends(require_local_json)])
def create_server(request: Request, data: catalog.ServerIn) -> dict:
    """A server wrapping the app's API, or (``url``) a server outside the app, whose tools are read at once: a server
    that does not answer is kept, with ``refresh_error`` saying why (the student presses «Làm mới» later)."""
    try:
        server = catalog.create_server(data)
    except catalog.CatalogError as failure:
        raise HTTPException(400, str(failure)) from None
    if not server["remote_url"]:
        return _with_url(request, server)
    return _refreshed(request, server)


def _refreshed(request: Request, server: dict) -> dict:
    try:
        server = catalog.put_remote_tools(server["name"], remote.list_tools(server["remote_url"]))
    except remote.RemoteError as failure:
        return {**_with_url(request, server), "refresh_error": str(failure)}
    return {**_with_url(request, server), "refresh_error": None}


@router.post("/v1/mcp/servers/{name}/refresh", dependencies=[Depends(require_local_json)])
def refresh_server(request: Request, name: str) -> dict:
    """Read the tools of a server outside the app again (its ``tools/list``); the old list stays when it fails."""
    server = _server_or_404(name)
    if not server["remote_url"]:
        raise HTTPException(400, "Chỉ server bên ngoài mới đọc lại danh sách tool từ URL.")
    return _refreshed(request, server)


@router.put("/v1/mcp/servers/{name}", dependencies=[Depends(require_local_json)])
def update_server(request: Request, name: str, data: catalog.ServerUpdate) -> dict:
    try:
        return _with_url(request, catalog.update_server(name, data))
    except KeyError:
        raise HTTPException(404, NOT_FOUND) from None


@router.delete("/v1/mcp/servers/{name}", dependencies=[Depends(require_loopback_origin)])
def delete_server(name: str) -> dict:
    try:
        catalog.delete_server(name)
    except KeyError:
        raise HTTPException(404, NOT_FOUND) from None
    except catalog.BuiltinServer as failure:
        raise HTTPException(403, str(failure)) from None
    return {"deleted": name}


@router.put("/v1/mcp/servers/{name}/tools/{tool}", dependencies=[Depends(require_local_json)])
def put_tool(request: Request, name: str, tool: str, data: catalog.ToolIn) -> dict:
    _server_or_404(name)
    try:
        params = catalog.check_params(data.params)
        target = endpoints.resolve(request.app.openapi(), data.method, data.endpoint,
                                   [param["name"] for param in params if param["required"]])
        saved = catalog.put_tool(name, tool, data, target.path)
    except catalog.BuiltinServer as failure:
        raise HTTPException(403, str(failure)) from None
    except catalog.CatalogError as failure:
        raise HTTPException(400, str(failure)) from None
    return {**saved, "read_only": target.read_only}


@router.delete("/v1/mcp/servers/{name}/tools/{tool}", dependencies=[Depends(require_loopback_origin)])
def delete_tool(name: str, tool: str) -> dict:
    try:
        catalog.delete_tool(name, tool)
    except KeyError:
        raise HTTPException(404, "Không có tool này.") from None
    except catalog.BuiltinServer as failure:
        raise HTTPException(403, str(failure)) from None
    return {"deleted": catalog.full_name(name, tool)}


@router.get("/v1/mcp/calls", dependencies=[Depends(require_loopback_origin)])
def waiting_calls() -> dict:
    drafts.sweep()  # the page polls every 2 s: hidden sessions of calls nobody answered go here
    return {"calls": approvals.waiting(), "wait_seconds": approvals.WAIT_SECONDS}


def _decide(call_id: str, approve: bool) -> dict:
    try:
        return approvals.decide(call_id, approve)
    except KeyError:
        raise HTTPException(409, "Lời gọi này đã được trả lời hoặc đã hết hạn.") from None


def _draft_of(call_id: str) -> dict | None:
    try:
        return approvals.draft_of(call_id)
    except KeyError:
        raise HTTPException(409, "Lời gọi này đã được trả lời hoặc đã hết hạn.") from None


@router.post("/v1/mcp/calls/{call_id}/approve", dependencies=[Depends(require_page_click)])
def approve_call(call_id: str) -> dict:
    """«Cho phép một lần». A plain write call is let through; a draft is confirmed here, as the chat card's button
    confirms it (the TaskAgent checks it again, runs it, keeps the receipt), and the answer carries the receipt."""
    if _draft_of(call_id) is None:
        return _decide(call_id, True)
    try:
        call = approvals.start(call_id)
    except KeyError:
        raise HTTPException(409, "Lời gọi này đã được trả lời hoặc đã hết hạn.") from None
    return _run_step(call, drafts.confirm)


UNKNOWN = {"text": "Có lỗi khi thực hiện; kết quả chưa rõ. Hãy kiểm tra trên ứng dụng đích (lịch, cổng QLĐT) trước khi "
                   "thử lại; app không tự làm lại.", "status": "interrupted", "more": False}


def _run_step(call: approvals.Call, step) -> dict:
    try:
        outcome = step(call.draft)
    except Exception:  # noqa: BLE001 - the agent and the page are told the outcome is unknown, never "done"
        outcome = UNKNOWN
    return approvals.finish(call, {"text": outcome["text"], "status": outcome["status"]}, more=outcome["more"])


def _waiting_for_student(call_id: str) -> approvals.Call:
    try:
        return approvals.resume(call_id)
    except KeyError:
        raise HTTPException(409, "Lời gọi này không chờ «Tiếp tục» (đã xong, đã dừng hoặc hết hạn).") from None


@router.post("/v1/mcp/calls/{call_id}/continue", dependencies=[Depends(require_page_click)])
def continue_call(call_id: str) -> dict:
    """«Tiếp tục» after the student signed in to QLĐT or ticked reCAPTCHA: the next step of the confirmed task."""
    return _run_step(_waiting_for_student(call_id), drafts.resume)


@router.post("/v1/mcp/calls/{call_id}/stop", dependencies=[Depends(require_page_click)])
def stop_call(call_id: str) -> dict:
    """«Dừng»: the confirmed task is dropped (as "hủy" in the chat); what the portal already did stays."""
    call = _waiting_for_student(call_id)
    drafts.cancel(call.draft)
    return approvals.finish(call, {"text": STOPPED, "status": "cancelled"})


STOPPED = ("Sinh viên đã dừng việc này trên trang MCP; app không làm tiếp. Nếu hộp xác nhận trên cổng QLĐT còn mở, "
           "sinh viên bấm «Đóng» trên cổng; việc cổng đã ghi nhận trước đó vẫn giữ nguyên.")


@router.post("/v1/mcp/calls/{call_id}/decline", dependencies=[Depends(require_page_click)])
def decline_call(call_id: str) -> dict:
    draft = _draft_of(call_id)
    answer = _decide(call_id, False)
    if draft:
        drafts.cancel(draft)
    return answer


def forwarder(asgi_app, port: int = 8000) -> protocol.Forward:
    """Tool requests sent to the app itself in process (no socket); also for the app's own agent (external=False)."""

    async def forward(method: str, url: str, query: dict, body: dict | None) -> tuple[int, str]:
        import httpx  # here, not at the top: ~0.1 s off the desktop app's start (goal 18)

        transport = httpx.ASGITransport(app=asgi_app)
        async with httpx.AsyncClient(transport=transport, base_url=f"http://127.0.0.1:{port}",
                                     timeout=FORWARD_TIMEOUT) as client:
            response = await client.request(method, url, params=query or None, json=body)
        return response.status_code, response.text

    return forward


@router.post("/mcp/{name}", dependencies=[Depends(require_loopback_origin)], include_in_schema=False)
async def mcp_endpoint(request: Request, name: str) -> Response:
    """One JSON-RPC message of an MCP client (Claude Code: ``claude mcp add --transport http <name> <url>``)."""
    _server_or_404(name)
    try:
        message = protocol.parse(await request.body())
    except ValueError:
        return JSONResponse(protocol.error(None, protocol.PARSE_ERROR, "Parse error"), status_code=400)
    answer = await protocol.handle(name, message, forwarder(request.app, request.url.port or 8000), external=True)
    if answer is None:
        return Response(status_code=202)
    return JSONResponse(answer)


@router.get("/mcp/{name}", include_in_schema=False)
@router.delete("/mcp/{name}", include_in_schema=False)
def mcp_no_stream(name: str) -> Response:
    """No server-sent stream and no session to end: every answer comes in the POST's own response."""
    return Response(status_code=405, headers={"Allow": "POST"})
