"""Helpers for the tests of ``runs: app`` tools: the real registry and executor, the app replaced by a fake transport
that records each request. The calls are those of the app's own agent (its key); ``trusted=False`` makes one of an agent
outside it."""
from __future__ import annotations

from dataclasses import replace

import httpx

from mcp_servers.core.config import Config
from mcp_servers.core.executor import Executor
from mcp_servers.core.registry import load
from mcp_servers.core.upstream import AppClient


class AppExecutor(Executor):
    def call(self, name, arguments, request_id=None, trusted=True):
        return super().call(name, arguments, request_id, trusted)


def executor(answer) -> tuple[Executor, list[httpx.Request]]:
    """An executor whose app answers each request with ``answer(request)``; the requests are recorded."""
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer(request)

    client = AppClient("http://127.0.0.1:8000", 5, transport=httpx.MockTransport(record), sleep=lambda seconds: None)
    config = replace(Config(), app_key="k" * 40)
    return AppExecutor(load(config), config, upstream=client), seen


def rpc(text: str, failed: bool = False):
    """The app's MCP endpoint answering a tools/call with ``text``."""
    return lambda request: httpx.Response(200, json={"jsonrpc": "2.0", "id": "x", "result": {
        "content": [{"type": "text", "text": text}], "isError": failed}})


def read(data: dict):
    """The app's /v1/tools route answering with ``data`` (its text as the render)."""
    return lambda request: httpx.Response(200, json={"text": data.get("text", ""), "data": data})
