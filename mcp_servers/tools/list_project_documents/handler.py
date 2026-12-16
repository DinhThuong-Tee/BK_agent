"""Tool ``list_project_documents`` (skill study-projects), ``runs: app``: the app's
``GET /v1/projects/{project_id}/documents`` (ids and file names, no content); an unknown project is NOT_FOUND."""
from __future__ import annotations

from urllib.parse import quote

from mcp_servers.core.errors import ErrorCode, ToolError

UPSTREAM_TIMEOUT_S = 25  # under timeout_s (30)


def run(arguments: dict, context) -> dict:
    answer = context.upstream.call("GET", f"/v1/projects/{quote(arguments['project_id'], safe='')}/documents",
                                   timeout_s=UPSTREAM_TIMEOUT_S)
    if not isinstance(answer, dict) or not isinstance(answer.get("documents"), list):
        raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent trả lời không đúng dạng.")
    documents = answer["documents"]
    lines = [f"- {item.get('filename')} (`{item.get('id')}`)" for item in documents]
    return {"documents": documents,
            "text": "Tài liệu của dự án:\n" + "\n".join(lines) if lines else "Dự án chưa có tài liệu nào."}
