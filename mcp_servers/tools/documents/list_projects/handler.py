"""Tool ``list_projects`` (skill study-projects), ``runs: app``: the app's ``GET /v1/projects``, with a short text."""
from __future__ import annotations

from mcp_servers.core.errors import ErrorCode, ToolError

UPSTREAM_TIMEOUT_S = 25  # under timeout_s (30)


def run(arguments: dict, context) -> dict:
    answer = context.upstream.call("GET", "/v1/projects", timeout_s=UPSTREAM_TIMEOUT_S)
    if not isinstance(answer, dict) or not isinstance(answer.get("projects"), list):
        raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent trả lời không đúng dạng.")
    projects = answer["projects"]
    lines = [f"- {item.get('name')} (`{item.get('id')}`): {item.get('document_count', 0)} tài liệu" for item in projects]
    return {"projects": projects,
            "text": "Dự án học tập:\n" + "\n".join(lines) if lines else "Chưa có dự án học tập nào."}
