"""Tool ``read_memory`` (the app's core), ``runs: app``: the app's ``GET /v1/memory`` (the Bộ nhớ page's read,
app/core/memory/routes.py). Read only: the memory is changed only on that page."""
from __future__ import annotations

from mcp_servers.core.errors import ErrorCode, ToolError

UPSTREAM_TIMEOUT_S = 25  # under timeout_s (30)
LABELS = {"user": "USER.md (về sinh viên)", "memory": "MEMORY.md (ghi chú của agent)"}


def run(arguments: dict, context) -> dict:
    answer = context.upstream.call("GET", "/v1/memory", timeout_s=UPSTREAM_TIMEOUT_S)
    if not isinstance(answer, dict) or not isinstance(answer.get("stores"), dict):
        raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent trả lời không đúng dạng.")
    lines = [] if answer.get("enabled", True) else ["Bộ nhớ đang tắt."]
    for target, store in answer["stores"].items():
        lines.append(f"{LABELS.get(target, target)}:")
        lines += [f"- {entry}" for entry in store.get("entries") or []] or ["- (trống)"]
    for project in answer.get("projects") or []:
        if project.get("entries"):
            lines.append(f"Dự án {project.get('name')}:")
            lines += [f"- {entry}" for entry in project["entries"]]
    return {**answer, "text": "\n".join(lines)}
