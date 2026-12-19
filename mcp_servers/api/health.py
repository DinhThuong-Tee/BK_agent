"""GET /healthz and GET /readyz.

/readyz answers 200 when at least one tool is served, else 503; either way it lists the tools left out with their
reasons (a bad manifest never stops the server: docs/mcp_server_plan.md, «Registry»).
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from mcp_servers.core.config import SERVER_NAME, VERSION

router = APIRouter()


@router.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "server": SERVER_NAME, "version": VERSION}


@router.get("/readyz")
def readyz(request: Request) -> JSONResponse:
    executor = request.app.state.executor
    registry = executor.registry
    body = {"ready": bool(registry.tools), "server": SERVER_NAME, "version": VERSION, "tools": registry.names(),
            "servers": registry.servers(),
            "rejected": [{"tool": name, "reasons": reasons} for name, reasons in sorted(registry.rejected.items())],
            "app_upstream": executor.upstream_state()}
    return JSONResponse(body, status_code=200 if registry.tools else 503)
