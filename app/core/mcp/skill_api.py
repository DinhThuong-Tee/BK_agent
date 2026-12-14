"""The skills' reusable read code as an HTTP API: POST /v1/tools/<skill id>/<tool name> runs one ``Skill.api_tools``
entry with its arguments as the JSON body (owner, 2026-12-09: the skills' Python code that can be reused becomes MCP).
Each route is wrapped by an MCP tool in mcp_servers/<skill folder>/tools/<tool name>.yaml, so an agent calls the code
as ``mcp__<skill folder>__<tool name>``; the skill folder keeps only its code.

The routes only read (``registry.validate`` refuses a drafting tool) and say so in the OpenAPI schema
(``x-read-only``), so an MCP call needs no approval. A tool that needs the turn's context gets a fresh one: the time
now, an empty scratch and no goal. ``ToolRetry`` / ``ToolStop`` (what the tool refused) are a 409 with its message.
No ``from __future__ import annotations`` here: each route's body annotation is the tool's own model, read at runtime.
"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from starlette.concurrency import run_in_threadpool

from app.core.clock import now_local
from app.core.http_guard import require_local_json
from app.core.mcp import core_tools
from app.core.skills.api import AgentTool, Skill, ToolContext, ToolRetry, ToolStop
from skills import registry

PREFIX = "/v1/tools"
router = APIRouter(tags=["skill tools"])


def path_of(skill: Skill | None, tool: AgentTool) -> str:
    """POST path of a skill's tool, or of a core tool (``skill`` None, core_tools.py)."""
    return f"{PREFIX}/{skill.id if skill else core_tools.PATH_ID}/{tool.name}"


def run_tool(tool: AgentTool, arguments) -> dict:
    """``{"text", "data"}``: the text the agent loop would read (``render``, or the result's own ``text``) and the
    whole result as JSON."""
    try:
        if tool.uses_context:
            result = tool.run(arguments, ToolContext(now=now_local(), scratch={}, goal=""))
        else:
            result = tool.run(arguments)
    except (ToolRetry, ToolStop) as refused:
        raise HTTPException(409, str(refused) or "Tool không chạy được với tham số này.") from None
    text = tool.render(result) if isinstance(result, dict) else ""
    if not text and isinstance(result, dict):
        text = str(result.get("text") or "")
    return {"text": text, "data": jsonable_encoder(result)}


def _endpoint(tool: AgentTool):
    async def endpoint(arguments: tool.arguments) -> dict:  # type: ignore[valid-type]
        return await run_in_threadpool(run_tool, tool, arguments)

    endpoint.__name__ = f"tool_{tool.name}"
    endpoint.__doc__ = tool.description
    return endpoint


def served() -> tuple[tuple[Skill | None, AgentTool], ...]:
    """(skill, tool) of every API tool, the core's (skill None, server bk_agent) first."""
    return tuple((None, tool) for tool in core_tools.CORE_TOOLS) + registry.api_tools()


for _skill, _tool in served():
    _owner = _skill.id if _skill else core_tools.PATH_ID
    router.add_api_route(
        path_of(_skill, _tool), _endpoint(_tool), methods=["POST"], dependencies=[Depends(require_local_json)],
        summary=f"{_skill.name if _skill else 'BK-Agent'}: {_tool.name}",
        operation_id=f"tool_{_owner.replace('-', '_')}_{_tool.name}", openapi_extra={"x-read-only": True})
