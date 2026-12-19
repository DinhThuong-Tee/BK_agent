"""Tool ``get_project`` (skill study-projects), ``runs: app``: the app's ``GET /v1/projects/{project_id}``; an unknown
project is its 404 (NOT_FOUND). The id is checked by the schema before it goes into the path."""
from __future__ import annotations

from urllib.parse import quote

from mcp_servers.core.errors import ErrorCode, ToolError

UPSTREAM_TIMEOUT_S = 25  # under timeout_s (30)
LABELS = (("subject", "Môn"), ("level", "Trình độ"), ("student_goal", "Mục tiêu"), ("deadlines", "Hạn"),
          ("custom_instructions", "Hướng dẫn riêng"), ("student_notes", "Ghi chú"))


def run(arguments: dict, context) -> dict:
    answer = context.upstream.call("GET", f"/v1/projects/{quote(arguments['project_id'], safe='')}",
                                   timeout_s=UPSTREAM_TIMEOUT_S)
    if not isinstance(answer, dict) or "id" not in answer:
        raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent trả lời không đúng dạng.")
    lines = [f"Dự án {answer.get('name')} (`{answer['id']}`)"]
    lines += [f"- {label}: {answer[key]}" for key, label in LABELS if answer.get(key)]
    return {**answer, "text": "\n".join(lines)}
