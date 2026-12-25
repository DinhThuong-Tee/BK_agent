"""MCP's JSON-RPC for the server ``mcp_servers`` (spec 2025-06-18, Streamable HTTP with plain JSON answers; also
accepts 2025-03-26 and 2024-11-05). Written here, not with the ``mcp`` package (owner, 2026-12-16: keep the app's own
protocol code, no new dependency).

- One endpoint per topic sub-server (``/mcp/<server>``: its tools only, owner 2026-12-18) and ``/mcp`` with every
  tool; ``server`` below is the sub-server, None for every tool.
- ``trusted`` is the app's own agent (its key). Every other caller gets the tools' outside face (core/registry.py
  ``Tool.face``): ``initialize`` and ``tools/list`` leave out the tools that work on the student's data, and the
  others show the description and input schema meant for it.
- ``initialize`` gives the server's ``instructions``, built from the registry (``instructions``), never by hand.
- ``tools/list`` gives each tool's name, title, description, input schema, output schema (not for an async tool: its
  call answers with a job id) and annotations; the manifest's ``endpoint`` and project fields stay inside.
- ``tools/call`` goes through ``Executor.call``. An unknown or left-out tool and bad params are JSON-RPC errors
  (-32602); a tool that fails is a result with ``isError: true``.
- A notification (no ``id``) gets no answer; a batch (a JSON array) is refused, as 2025-06-18 has none.
"""
from __future__ import annotations

import json

from mcp_servers.core.config import SERVER_NAME, VERSION
from mcp_servers.core.executor import Executor, UnknownTool
from mcp_servers.core.registry import Registry, Tool

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS = -32700, -32600, -32601, -32602
GENERAL = "Chung"


def error(message_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": message_id, "error": {"code": code, "message": message}}


def result(message_id, value: dict) -> dict:
    return {"jsonrpc": "2.0", "id": message_id, "result": value}


def summary(tool: Tool, trusted: bool = True) -> str:
    """The first sentence of a tool's description: one line of the instructions."""
    text = " ".join(tool.face(trusted).description.split())
    end = text.find(". ")
    return (text if end < 0 else text[:end + 1])[:200]


def outside_instructions(registry: Registry, server: str | None = None) -> str:
    """What an agent outside the app reads: the tools it may call, and that its user's data comes from it."""
    head = f"Server con {server} của BK-Agent {VERSION}" if server else f"Server MCP của BK-Agent {VERSION}"
    lines = [f"{head}: tra cứu và tính toán cho sinh viên Đại học Bách khoa Hà Nội. Server không đọc và không trả dữ "
             "liệu của người dùng BK-Agent. Tool nào cần lịch học, bảng điểm hay khoảng bận thì gửi dữ liệu của chính "
             "người dùng của bạn trong arguments theo inputSchema; server chỉ tính trên dữ liệu đó, không lưu lại. Tool đọc "
             "cổng của Trường mở một cửa sổ mới trên máy này để người dùng của bạn tự đăng nhập. Lỗi trả error_code, "
             "message, hint.", ""]
    return "\n".join(lines + [f"- {tool.name}: {summary(tool, False)}" for tool in registry.of(server, False)])


def instructions(registry: Registry, server: str | None = None, trusted: bool = True) -> str:
    """The instructions of the server (or of one sub-server), grouped by the skills that use each tool (a tool of no
    skill under «Chung»); for an outside agent, ``outside_instructions``."""
    if not trusted:
        return outside_instructions(registry, server)
    groups: dict[str, list[str]] = {}
    for tool in registry.of(server):
        line = f"- {tool.name}: {summary(tool)}"
        for skill in tool.manifest.skills or [GENERAL]:
            groups.setdefault(skill, []).append(line)
    head = (f"Server con {server} của {SERVER_NAME} {VERSION}" if server else f"Server {SERVER_NAME} {VERSION}")
    ping = ("Gọi `ping` (server con system) trước để biết tool nào đang có" if server and server != "system"
            else "Gọi `ping` trước để biết tool nào đang có")
    lines = [f"{head}: tool của các skill BK-Agent. {ping}; chỉ gọi tool theo bước của SKILL.md, không tự viết code thay "
             "thế. Lỗi trả error_code, message, hint."]
    for skill in sorted(groups, key=lambda name: (name == GENERAL, name)):
        lines += ["", f"Skill {skill}:" if skill != GENERAL else f"{GENERAL}:", *groups[skill]]
    return "\n".join(lines)


def tool_entry(tool: Tool, trusted: bool = True) -> dict:
    manifest, face = tool.manifest, tool.face(trusted)
    description = ("[Ngừng dùng] " if manifest.deprecated else "") + face.description.strip()
    entry: dict = {"name": manifest.name, "description": description, "inputSchema": face.input_schema}
    if manifest.title:
        entry["title"] = manifest.title
    if manifest.output_schema and not manifest.async_job:
        entry["outputSchema"] = manifest.output_schema
    annotations = manifest.annotations.model_dump(exclude_none=True)
    if annotations:
        entry["annotations"] = annotations
    return entry


def initialize(registry: Registry, params: object, server: str | None = None, trusted: bool = True) -> dict:
    asked = params.get("protocolVersion") if isinstance(params, dict) else None
    return {"protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": server or SERVER_NAME,
                           "title": f"BK-Agent MCP tools · {server}" if server else "BK-Agent MCP tools",
                           "version": VERSION},
            "instructions": instructions(registry, server, trusted)}


def call_tool(executor: Executor, params: object, message_id, trusted: bool = False, server: str | None = None) -> dict:
    if not isinstance(params, dict) or not isinstance(params.get("name"), str):
        return error(message_id, INVALID_PARAMS, "tools/call cần params.name")
    arguments = params.get("arguments", {})
    if not isinstance(arguments, dict):
        return error(message_id, INVALID_PARAMS, "params.arguments phải là object")
    tool = executor.registry.get(params["name"])
    if server and tool is not None and tool.server != server:
        return error(message_id, INVALID_PARAMS, f"Không có tool «{params['name']}» ở server con {server} "
                     f"(tool này ở server con {tool.server})")
    try:
        outcome = executor.call(params["name"], arguments, trusted=trusted)
    except UnknownTool as unknown:
        why = f" (bị loại khi nạp: {'; '.join(unknown.reasons)})" if unknown.reasons else ""
        return error(message_id, INVALID_PARAMS, f"Không có tool «{unknown.name}»{why}")
    return result(message_id, outcome.mcp_result(executor.config.max_output_chars))


def handle(message: object, executor: Executor, trusted: bool = False, server: str | None = None) -> dict | None:
    """One JSON-RPC message -> its answer, or None for a notification. ``trusted``: the app's own call (no switch, every
    tool); ``server``: the sub-server of the endpoint (None: ``/mcp``, every tool)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return error(message.get("id") if isinstance(message, dict) else None, INVALID_REQUEST, "Yêu cầu JSON-RPC 2.0 sai")
    if "id" not in message:
        return None
    message_id, method, params = message["id"], message["method"], message.get("params")
    if method == "initialize":
        return result(message_id, initialize(executor.registry, params, server, trusted))
    if method == "ping":
        return result(message_id, {})
    if method == "tools/list":
        return result(message_id, {"tools": [tool_entry(tool, trusted) for tool in executor.registry.of(server, trusted)]})
    if method == "tools/call":
        return call_tool(executor, params, message_id, trusted, server)
    return error(message_id, METHOD_NOT_FOUND, f"Không hỗ trợ {method}")


def parse(body: bytes) -> object:
    """The request body as JSON; raises ValueError (a parse error) when it is not."""
    return json.loads(body.decode("utf-8"))
