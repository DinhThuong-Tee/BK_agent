"""The JSON-RPC side of an MCP server (spec 2025-06-18, Streamable HTTP with plain JSON responses): ``initialize``,
``ping``, ``tools/list`` and ``tools/call``; ``resources/list`` / ``resources/read`` (a skill's server: its SKILL.md and
references/, read through the app's own skill-file API; the code the Skills page also shows is not served) and
``prompts/list`` / ``prompts/get`` (the /hoi command, as the tools to call; docs/mcp_plan.md M5). Written here rather than with
the ``mcp`` package: a server of wrapped endpoints needs no more, and the app gains no dependency
(docs/agent_main_path_plan.md D3).

``tools/call`` checks the arguments against the tool's params, waits for the student's approval when the endpoint
writes (``approvals``), then sends the request through ``forward`` (the app itself, in process). A failure of the
tool is a result with ``isError`` (the agent reads it); a malformed request is a JSON-RPC error.
"""
from __future__ import annotations

import json
from typing import Awaitable, Callable
from urllib.parse import quote

from app.core import desktop_events
from app.core.mcp import approvals, catalog, endpoints

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_RESULT_CHARS = 100_000
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS = -32700, -32600, -32601, -32602
NOT_ALLOWED = -32001  # the server's «Cho agent ngoài gọi» switch is off
RESOURCE_NOT_FOUND = -32002
RESOURCE_SCHEME = "bk-agent://skill/"  # bk-agent://skill/<skill id>/<path in its folder>
MIME = {".md": "text/markdown", ".json": "application/json", ".yaml": "application/yaml", ".yml": "application/yaml"}

# (method, url path, query, JSON body) -> (HTTP status, response text)
Forward = Callable[[str, str, dict, "dict | None"], Awaitable[tuple[int, str]]]


def error(message_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": message_id, "error": {"code": code, "message": message}}


def result(message_id, value: dict) -> dict:
    return {"jsonrpc": "2.0", "id": message_id, "result": value}


def tool_text(text: str, failed: bool = False) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": failed}


def tool_entry(tool: dict) -> dict:
    """One tool as ``tools/list`` shows it: the name inside the server (the client adds ``mcp__<server>__``)."""
    read_only = endpoints.Endpoint(tool["method"], tool["path"]).read_only
    return {"name": tool["name"], "description": tool["description"], "inputSchema": tool["input_schema"],
            "annotations": {"readOnlyHint": read_only, "destructiveHint": not read_only, "openWorldHint": False,
                            "title": f"{tool['method']} {tool['path']}"}}


def initialize(server: dict, params: dict) -> dict:
    asked = params.get("protocolVersion") if isinstance(params, dict) else None
    version = asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
    instructions = server["description"] or server["title"]
    capabilities: dict = {"tools": {"listChanged": False}}
    if server.get("skill"):
        capabilities["resources"] = {"subscribe": False, "listChanged": False}
    if server.get("prompts"):
        capabilities["prompts"] = {"listChanged": False}
    return {"protocolVersion": version, "capabilities": capabilities,
            "serverInfo": {"name": f"bk-agent-{server['name']}", "title": server["title"], "version": "1.0.0"},
            "instructions": instructions}


FAILED_STATUSES = frozenset({"unavailable", "interrupted", "cancelled"})
NOT_CONTINUED = ("\n\nSinh viên chưa bấm «Tiếp tục» trên trang MCP trong 15 phút, nên app dừng ở bước trên; kết quả "
                 "cuối cùng xem trên cổng (cột «KQ đăng ký»). App không tự gửi lại.")
DECLINED_TEXT = "Sinh viên {why} lời gọi này trên trang MCP của BK-Agent; không có gì được {done}."


async def _approval(call: approvals.Call) -> str:
    desktop_events.turn_done(0.0, ({"type": "confirm_draft"},))  # a Windows notification when the window is hidden
    return await approvals.wait(call)


def _why(status: str) -> str:
    return "từ chối" if status == approvals.DECLINED else "không duyệt kịp thời hạn"


async def call_draft(server: dict, tool: dict, arguments: dict, url: str, body: dict | None, forward: Forward,
                     message_id) -> dict:
    """A drafting tool (docs/mcp_plan.md M3): draft (nothing is written), wait for «Cho phép một lần» with the draft's
    preview on the MCP page, and answer with the receipt of the confirmed draft. No draft (a question, a missing
    connection): its text, and nothing waits."""
    status, text = await forward("POST", url, {}, body)
    if status >= 400:
        return result(message_id, tool_text(f"HTTP {status}: {text}", failed=True))
    made = json.loads(text)
    draft = (made.get("data") or {}).get("draft")
    if not draft:
        return result(message_id, tool_text(made.get("text") or "Chưa lập được bản nháp; không có gì được thực hiện."))
    try:
        pending = approvals.ask(server["name"], tool["name"], tool["method"], tool["path"], arguments,
                                preview=made.get("text") or "", draft=draft)
    except approvals.TooMany:
        return result(message_id, tool_text("Đã có nhiều lời gọi đang chờ sinh viên duyệt; không lập thêm. Thử lại sau.", True))
    answer = await _approval(pending)
    if answer == approvals.EXPIRED and pending.outcome:  # approved, then left waiting for «Tiếp tục»
        return result(message_id, tool_text(pending.outcome.get("text", "") + NOT_CONTINUED, failed=True))
    if answer != approvals.APPROVED:
        return result(message_id, tool_text(DECLINED_TEXT.format(why=_why(answer), done="thực hiện"), failed=True))
    outcome = pending.outcome or {}
    # The receipt as the chat shows it; only a run that failed or whose outcome is unknown is an error (a saved
    # reminder whose Telegram is not connected yet says so, and is saved).
    failed = outcome.get("status") in FAILED_STATUSES
    return result(message_id, tool_text(outcome.get("text") or "Đã thực hiện.", failed=failed))


async def call_tool(server: dict, params: dict, forward: Forward, message_id) -> dict:
    name = params.get("name") if isinstance(params, dict) else None
    tool = next((item for item in server["tools"] if item["name"] == name), None)
    if tool is None:
        return error(message_id, INVALID_PARAMS, f"Unknown tool: {name}")
    try:
        arguments = catalog.check_arguments(tool["params"], params.get("arguments"))
        url, query, body = endpoints.request_for(tool["method"], tool["path"], arguments)
    except catalog.CatalogError as failure:
        return result(message_id, tool_text(str(failure), failed=True))
    endpoint = endpoints.Endpoint(tool["method"], tool["path"])
    if endpoint.drafts:
        return await call_draft(server, tool, arguments, url, body, forward, message_id)
    if not endpoint.read_only:
        try:
            pending = approvals.ask(server["name"], tool["name"], tool["method"], tool["path"], arguments)
        except approvals.TooMany:
            return result(message_id, tool_text("Đã có nhiều lời gọi đang chờ sinh viên duyệt; không gửi gì. Thử lại sau.", True))
        status = await _approval(pending)
        if status != approvals.APPROVED:
            return result(message_id, tool_text(DECLINED_TEXT.format(why=_why(status), done="gửi"), failed=True))
    status, text = await forward(tool["method"], url, query, body)
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + "\n… (đã cắt bớt)"
    return result(message_id, tool_text(text if status < 400 else f"HTTP {status}: {text}", failed=status >= 400))


def _mime(path: str) -> str:
    return next((kind for suffix, kind in MIME.items() if path.endswith(suffix)), "text/plain")


def _documentation(path: str) -> bool:
    """A resource is the skill's documentation only: SKILL.md and references/. The Skills page shows the whole folder,
    scripts/ included (owner, 2026-12-11); an MCP client is not given the code."""
    return path == "SKILL.md" or path.startswith("references/")


async def list_resources(server: dict, forward: Forward, message_id) -> dict:
    if not server.get("skill"):
        return result(message_id, {"resources": []})
    status, text = await forward("GET", f"/v1/skills/builtin/{quote(server['skill'])}/files", {}, None)
    if status >= 400:
        return error(message_id, RESOURCE_NOT_FOUND, f"Không đọc được thư mục skill {server['skill']}.")
    files = json.loads(text).get("files", [])
    return result(message_id, {"resources": [
        {"uri": f"{RESOURCE_SCHEME}{server['skill']}/{item['path']}", "name": item["path"],
         "title": f"{server['title']}: {item['path']}", "mimeType": _mime(item["path"]), "size": item.get("size")}
        for item in files if item.get("text", True) and _documentation(str(item["path"]))]})


async def read_resource(server: dict, params: dict, forward: Forward, message_id) -> dict:
    uri = params.get("uri") if isinstance(params, dict) else None
    prefix = f"{RESOURCE_SCHEME}{server.get('skill')}/"
    if not server.get("skill") or not isinstance(uri, str) or not uri.startswith(prefix) or ".." in uri:
        return error(message_id, RESOURCE_NOT_FOUND, f"Resource not found: {uri}")
    path = uri[len(prefix):]
    if not _documentation(path):
        return error(message_id, RESOURCE_NOT_FOUND, f"Resource not found: {uri}")
    status, text = await forward("GET", f"/v1/skills/builtin/{quote(server['skill'])}/files/{quote(path)}", {}, None)
    if status >= 400:
        return error(message_id, RESOURCE_NOT_FOUND, f"Resource not found: {uri}")
    return result(message_id, {"contents": [{"uri": uri, "mimeType": _mime(path), "text": json.loads(text)["content"]}]})


def prompt_entry(prompt: dict) -> dict:
    return {"name": prompt["name"], "description": prompt["description"], "arguments": prompt["arguments"]}


def get_prompt(server: dict, params: dict, message_id) -> dict:
    name = params.get("name") if isinstance(params, dict) else None
    prompt = next((item for item in server["prompts"] if item["name"] == name), None)
    if prompt is None:
        return error(message_id, INVALID_PARAMS, f"Unknown prompt: {name}")
    try:
        text = catalog.fill_prompt(prompt, params.get("arguments"))
    except catalog.CatalogError as failure:
        return error(message_id, INVALID_PARAMS, str(failure))
    return result(message_id, {"description": prompt["description"],
                               "messages": [{"role": "user", "content": {"type": "text", "text": text}}]})


async def handle(server_name: str, message: object, forward: Forward, external: bool = False) -> dict | None:
    """The response to one JSON-RPC message, or None for a notification (the HTTP layer answers 202).

    ``external``: the message came over HTTP from an agent other than the app's own; it lists or calls tools only when
    the server's «Cho agent ngoài gọi» switch is on (owner, 2026-12-11: off by default for servers with personal data).
    """
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return error(message.get("id") if isinstance(message, dict) else None, INVALID_REQUEST, "Invalid Request")
    method, message_id, params = message["method"], message.get("id"), message.get("params") or {}
    if "id" not in message:
        return None  # notifications/initialized, notifications/cancelled …
    server = catalog.get_server(server_name)
    if server is None:
        return error(message_id, INVALID_PARAMS, f"Unknown MCP server: {server_name}")
    if method == "initialize":
        return result(message_id, initialize(server, params))
    if method == "ping":
        return result(message_id, {})
    if external and not server["external"] and method in ("tools/list", "tools/call"):
        return error(message_id, NOT_ALLOWED, f"MCP server «{server_name}» chưa bật «Cho agent ngoài gọi» trên trang MCP "
                                              "của BK-Agent; sinh viên bật ở đó thì agent ngoài mới gọi được.")
    if method == "tools/list":
        return result(message_id, {"tools": [tool_entry(tool) for tool in server["tools"]]})
    if method == "tools/call":
        return await call_tool(server, params, forward, message_id)
    # Resources and prompts are the skill's documentation and the /hoi wording: no student data, so they are
    # served whatever the «Cho agent ngoài gọi» switch says (a prompt names tools the switch may still refuse).
    if method == "resources/list":
        return await list_resources(server, forward, message_id)
    if method == "resources/read":
        return await read_resource(server, params, forward, message_id)
    if method == "resources/templates/list":
        return result(message_id, {"resourceTemplates": []})
    if method == "prompts/list":
        return result(message_id, {"prompts": [prompt_entry(prompt) for prompt in server["prompts"]]})
    if method == "prompts/get":
        return get_prompt(server, params, message_id)
    return error(message_id, METHOD_NOT_FOUND, f"Method not found: {method}")


def parse(body: bytes) -> object:
    """The request body as JSON; raises ValueError."""
    return json.loads(body.decode("utf-8"))
