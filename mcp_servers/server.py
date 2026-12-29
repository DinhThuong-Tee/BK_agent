"""The MCP server process ``mcp_servers`` (docs/mcp_server_plan.md):

    .\\.venv\\Scripts\\python.exe -X utf8 -m mcp_servers.server            # HTTP, for every client
    .\\.venv\\Scripts\\python.exe -X utf8 -m mcp_servers.server --stdio    # one client that starts it (core/stdio)

serves on this computer only, at port 8001 when run from the repo (``core/config``):

- ``POST /mcp/<server>``: MCP over Streamable HTTP (``core/protocol``), for the tools of one topic sub-server
  (``servers.yaml``; owner, 2026-12-18); ``POST /mcp``: every tool. The answer is plain JSON, or an event stream when it
  takes longer than ``STREAM_AFTER_S`` (``_answered``). GET/DELETE answer 405 (no stream of the server's own, no session);
- ``POST /tools/<tool>``: each tool's own route (``endpoint`` in tool.yaml), the same executor as MCP;
- /healthz, /readyz, /metrics, /jobs/{id} (``api/``).

Only this machine may call it: the Host header must be the server's own address (no DNS rebinding) and an Origin, when
sent, must be this server's or the app's page. A call with the app's key (``X-BK-Agent-Key`` = ``MCP_APP_KEY``, given
only to the server the app starts) is the app's own agent loop: it gets every tool and the «Cho agent ngoài gọi» switches
do not stop it. Any other call, stdio included, is an agent outside the app: it never sees the tools on the student's data
and sends its own user's (core/registry.py ``data``; DECISIONS.md D32). A body over ``max_input_bytes`` (or over the largest
``max_input_bytes`` a tool.yaml asks for, plus the envelope) is refused before it is read. When
its port is taken the server says so on stderr and exits 1; it never picks another by itself.
"""
from __future__ import annotations

import asyncio
import hmac
import json
import socket
import sys
from contextlib import asynccontextmanager
from typing import AsyncIterator, Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

from mcp_servers.api import health, jobs, metrics
from mcp_servers.core import logging as mcp_logging
from mcp_servers.core import protocol, stdio
from mcp_servers.core.config import HOST, PORT, Config, from_env
from mcp_servers.core.errors import HTTP_STATUS
from mcp_servers.core.executor import Executor, UnknownTool
from mcp_servers.core.registry import Registry, RegistryError, Tool, load
from mcp_servers.core.upstream import AppClient

ENVELOPE_BYTES = 4096  # the JSON-RPC envelope around a tool's arguments
STREAM_AFTER_S = 10.0  # a call that takes longer is answered as an event stream…
KEEP_ALIVE_S = 10.0  # …with a comment line this often until the result is there

log = mcp_logging.get("server")


def _refused(status: int, message: str) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=status)


APP_KEY_HEADER = "x-bk-agent-key"


def trusted(request: Request, config: Config) -> bool:
    """The call carries the key the app passed this process (MCP_APP_KEY): the app's own agent loop."""
    sent = request.headers.get(APP_KEY_HEADER, "")
    return bool(config.app_key and sent) and hmac.compare_digest(sent.encode(), config.app_key.encode())


async def _answered(request: Request, reply: Awaitable[dict | None]) -> Response:
    """The JSON-RPC reply; for a client that accepts it, a slow one comes as an event stream that opens before the
    result is there. Claude Code gives up on a POST that has sent nothing for 60 s («The operation timed out», seen
    2026-12-25), and a portal read waits up to 130 s for its user to sign in; with the stream open it waits."""
    work = asyncio.ensure_future(reply)
    if "text/event-stream" in request.headers.get("accept", ""):
        await asyncio.wait({work}, timeout=STREAM_AFTER_S)
        if not work.done():
            return StreamingResponse(_events(work), media_type="text/event-stream", headers={"Cache-Control": "no-store"})
    value = await work
    return Response(status_code=202) if value is None else JSONResponse(value)


async def _events(work: asyncio.Future) -> AsyncIterator[str]:
    while not work.done():
        yield ": running\n\n"
        await asyncio.wait({work}, timeout=KEEP_ALIVE_S)
    yield f"event: message\ndata: {json.dumps(work.result(), ensure_ascii=False)}\n\n"


def _tool_route(tool: Tool) -> Callable[[Request], Awaitable[Response]]:
    async def call(request: Request) -> Response:
        executor: Executor = request.app.state.executor
        body = await request.body()
        try:
            arguments = protocol.parse(body) if body.strip() else {}
        except ValueError:
            return _refused(400, "Thân yêu cầu phải là JSON.")
        try:
            outcome = await run_in_threadpool(executor.call, tool.name, arguments, None,
                                              trusted(request, executor.config))
        except UnknownTool:
            return _refused(404, f"Không có tool «{tool.name}».")
        if outcome.job_id:
            return JSONResponse(outcome.http_body(), status_code=202)
        status = 200 if outcome.ok else HTTP_STATUS[outcome.error.code]
        return JSONResponse(outcome.http_body(), status_code=status)

    call.__name__ = f"tool_{tool.name}"
    return call


def create_app(config: Config | None = None, registry: Registry | None = None,
               upstream: AppClient | None = None) -> FastAPI:
    config = config or from_env()
    registry = registry if registry is not None else load(config)
    executor = Executor(registry, config, upstream)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        executor.close()

    app = FastAPI(title="BK-Agent MCP tools", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.executor = executor

    # The largest body a tool may need (its arguments plus the JSON-RPC envelope); each tool's own limit is the
    # executor's to check.
    body_limit = body_limit_of(config, registry)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.headers.get("host", "") not in config.allowed_hosts:
            return _refused(403, "Host không được phép.")
        origin = request.headers.get("origin")
        if origin and origin not in config.allowed_origins:
            return _refused(403, "Origin không được phép.")
        length = request.headers.get("content-length")
        if length and (not length.isdigit() or int(length) > body_limit):
            return _refused(413, f"Thân yêu cầu quá {body_limit} byte.")
        return await call_next(request)

    async def answer(request: Request, server: str | None) -> Response:
        body = await request.body()
        if len(body) > body_limit:
            return _refused(413, f"Thân yêu cầu quá {body_limit} byte.")
        try:
            message = protocol.parse(body)
        except (ValueError, UnicodeDecodeError):
            return JSONResponse(protocol.error(None, protocol.PARSE_ERROR, "JSON không hợp lệ"))
        return await _answered(request, run_in_threadpool(protocol.handle, message, executor, trusted(request, config),
                                                          server))

    @app.post("/mcp")
    async def mcp(request: Request) -> Response:
        return await answer(request, None)

    @app.post("/mcp/{server}")
    async def mcp_server(server: str, request: Request) -> Response:
        if server not in registry.servers():
            return _refused(404, f"Không có server con «{server}».")
        return await answer(request, server)

    @app.api_route("/mcp", methods=["GET", "DELETE"])
    @app.api_route("/mcp/{server}", methods=["GET", "DELETE"])
    def mcp_no_stream() -> Response:
        return Response(status_code=405, headers={"Allow": "POST"})

    for tool in registry.tools.values():
        endpoint = tool.manifest.endpoint
        app.add_api_route(endpoint.path, _tool_route(tool), methods=[endpoint.method], include_in_schema=False)
    for module in (health, metrics, jobs):
        app.include_router(module.router)
    return app


def port_free(host: str = HOST, port: int = PORT) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True


def body_limit_of(config: Config, registry: Registry) -> int:
    """The largest message a client may send: the server's limit, or a tool's own limit plus the envelope."""
    return max([config.max_input_bytes, *(tool.max_input_bytes + ENVELOPE_BYTES for tool in registry.tools.values()
                                          if tool.max_input_bytes)])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    mcp_logging.setup()
    config = from_env()
    try:
        registry = load(config)
    except RegistryError as failure:  # strict mode (CI): a bad tool stops the start
        log.error("%s", failure)
        return 2
    if argv == ["--stdio"]:
        executor = Executor(registry, config)
        try:
            stdio.serve(executor, sys.stdin.buffer, sys.stdout.buffer, body_limit_of(config, registry))
        finally:
            executor.close()
        return 0
    if argv:
        log.error("Tham số lạ %s: chỉ có --stdio.", argv)
        return 2
    if not port_free():
        log.error("Cổng %s:%s đang bận nên server MCP không mở được.", HOST, PORT)
        return 1
    import uvicorn  # only to serve; tests build the app without it

    uvicorn.run(create_app(config, registry), host=HOST, port=PORT, log_config=None, access_log=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
