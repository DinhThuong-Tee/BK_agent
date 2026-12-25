"""A client for MCP servers outside the app (docs/mcp_servers.md; owner, 2026-12-11): Streamable HTTP only, no sign-in.

``list_tools(url)`` reads a server's tools when the student adds or refreshes it on the MCP page. ``call_tool`` runs
one tool, and only ever after the student's «Cho phép một lần» for that very call in the chat (app/core/agent/
mcp_tools.py, runtime): the arguments leave this computer, and a server's «read only» label is its own word, so no
call is let through on it. Each request opens its own MCP session (initialize, notifications/initialized, the
request), follows no redirect, and reads at most ``MAX_BYTES``; an answer sent as server-sent events is read up to the
response with the request's id. Errors are ``RemoteError`` with a Vietnamese message that names no secret."""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

from app.core.mcp import remote_check
from app.core.mcp.catalog import remote_url

if TYPE_CHECKING:  # imported where a request is made: ~0.12 s of the desktop app's start otherwise (goal 18)
    import httpx

PROTOCOL_VERSION = "2025-06-18"
TIMEOUT = 30.0
MAX_BYTES = 2_000_000
MAX_RESULT_CHARS = 20_000  # of a tool's text for the agent (as protocol.MAX_RESULT_CHARS for the app's own tools)
MAX_PAGES = 5
ACCEPT = "application/json, text/event-stream"
CLIENT = {"name": "BK-Agent", "version": "0.2.0"}
TRANSPORT: httpx.BaseTransport | None = None  # tests put a fake server here (httpx.MockTransport)


class RemoteError(RuntimeError):
    """The server could not be reached or answered something that is not MCP."""


def _read(response: httpx.Response) -> bytes:
    body = b""
    for chunk in response.iter_bytes():
        body += chunk
        if len(body) > MAX_BYTES:
            raise RemoteError("MCP server trả về quá nhiều dữ liệu.")
    return body


def _message(body: bytes, kind: str, message_id: int) -> dict:
    """The JSON-RPC response with ``message_id``, from a JSON body or an event stream."""
    text = body.decode("utf-8", errors="replace")
    if "text/event-stream" in kind:
        candidates = []
        for block in text.replace("\r\n", "\n").split("\n\n"):
            data = "\n".join(line[5:].lstrip() for line in block.split("\n") if line.startswith("data:"))
            if data:
                candidates.append(data)
    else:
        candidates = [text]
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except ValueError:
            continue
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, dict) and item.get("id") == message_id and ("result" in item or "error" in item):
                return item
    raise RemoteError("MCP server không trả lời đúng giao thức MCP.")


class _Session:
    def __init__(self, url: str, transport: httpx.BaseTransport | None = None, timeout: float | None = None):
        import httpx

        self.url = remote_url(url)
        transport = transport or TRANSPORT
        if transport is None:  # a real connection: the name must not lead into the local network
            address = httpx.URL(self.url)
            refused = remote_check.resolved_refusal(address.host, address.port)
            if refused:
                raise RemoteError(refused)
        self.client = httpx.Client(timeout=TIMEOUT if timeout is None else timeout, follow_redirects=False, transport=transport)
        self.headers = {"Accept": ACCEPT, "Content-Type": "application/json"}
        self.next_id = 0

    def send(self, method: str, params: dict | None = None, notify: bool = False) -> dict | None:
        import httpx

        message: dict = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        if not notify:
            self.next_id += 1
            message["id"] = self.next_id
        try:
            with self.client.stream("POST", self.url, headers=self.headers, content=json.dumps(message)) as response:
                body = _read(response)
                if response.status_code >= 400 or (300 <= response.status_code < 400):
                    raise RemoteError(f"MCP server trả lỗi HTTP {response.status_code}.")
                session = response.headers.get("mcp-session-id")
                if session and "Mcp-Session-Id" not in self.headers:
                    self.headers["Mcp-Session-Id"] = session
                if notify:
                    return None
                return _message(body, response.headers.get("content-type", ""), message["id"])
        except httpx.HTTPError as failure:
            raise RemoteError(f"Không kết nối được MCP server ({type(failure).__name__}).") from None

    def open(self) -> dict:
        answer = self.send("initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {}, "clientInfo": CLIENT})
        if "error" in answer:
            raise RemoteError("MCP server từ chối kết nối: " + str(answer["error"].get("message", ""))[:200])
        self.headers["MCP-Protocol-Version"] = str((answer.get("result") or {}).get("protocolVersion") or PROTOCOL_VERSION)
        self.send("notifications/initialized", notify=True)
        return answer.get("result") or {}

    def close(self) -> None:
        self.client.close()


def list_tools(url: str, transport: httpx.BaseTransport | None = None, timeout: float | None = None) -> list[dict]:
    """The server's tools as ``tools/list`` gives them (every page, up to ``MAX_PAGES``); ``timeout`` of each request."""
    session = _Session(url, transport, timeout)
    try:
        session.open()
        tools, cursor = [], None
        for _ in range(MAX_PAGES):
            answer = session.send("tools/list", {"cursor": cursor} if cursor else {})
            if "error" in answer:
                raise RemoteError("MCP server không liệt kê được tool: " + str(answer["error"].get("message", ""))[:200])
            result = answer.get("result") or {}
            tools += [tool for tool in result.get("tools") or () if isinstance(tool, dict)]
            cursor = result.get("nextCursor")
            if not cursor:
                break
        return tools
    finally:
        session.close()


def call_tool(url: str, tool: str, arguments: dict, transport: httpx.BaseTransport | None = None) -> dict:
    """``{"text", "failed"}`` of one ``tools/call``: its text content (other content is named, not kept)."""
    session = _Session(url, transport)
    try:
        session.open()
        answer = session.send("tools/call", {"name": tool, "arguments": arguments})
    finally:
        session.close()
    if "error" in answer:
        return {"text": "MCP server báo lỗi: " + str(answer["error"].get("message", ""))[:500], "failed": True}
    result = answer.get("result") or {}
    parts = []
    for item in result.get("content") or ():
        if isinstance(item, dict) and item.get("type") == "text":
            parts.append(str(item.get("text", "")))
        elif isinstance(item, dict):
            parts.append(f"[{item.get('type', 'nội dung')} không hiện được ở đây]")
    if not parts and result.get("structuredContent") is not None:
        parts.append(json.dumps(result["structuredContent"], ensure_ascii=False))
    text = "\n".join(parts)
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + "\n… (đã cắt bớt)"
    return {"text": text, "failed": bool(result.get("isError"))}
