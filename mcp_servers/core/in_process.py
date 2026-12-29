"""The server in the caller's own process, for tests and the agent eval (scripts/eval_agent_main_path.py): no socket,
never the real app or server.

``client(app, results_dir, app_key)`` is a TestClient of the server's own app (its real registry) whose ``runs: app``
tools reach ``app``, the BK-Agent FastAPI app of the same process, through a TestClient too. The app's link
(app/core/mcp/server_link.py) takes it with ``server_link.use``. The breaker never opens and retries do not sleep, so
one test's failing upstream does not leak into the next."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from mcp_servers.core.config import Config
from mcp_servers.core.forward import APP_KEY_HEADER
from mcp_servers.core.upstream import SERVER_HEADER, AppClient, Breaker
from mcp_servers.server import create_app


def client(app, results_dir: Path, app_key: str) -> TestClient:
    app_client = TestClient(app)

    def to_app(request: httpx.Request) -> httpx.Response:
        kept = {name: request.headers[name] for name in ("content-type", APP_KEY_HEADER, SERVER_HEADER) if name in request.headers}
        answer = app_client.request(request.method, request.url.raw_path.decode(), content=request.content or None,
                                    headers=kept)
        return httpx.Response(answer.status_code, headers={"content-type": answer.headers.get("content-type", "")},
                              content=answer.content)

    config = replace(Config(), allowed_hosts=("testserver",), results_dir=results_dir, app_key=app_key)
    upstream = AppClient(config.app_url, config.upstream_timeout_s, transport=httpx.MockTransport(to_app),
                         breaker=Breaker(failures=10**9), sleep=lambda seconds: None, app_key=app_key)
    return TestClient(create_app(config, upstream=upstream))
