"""Tool ``get_source_document`` (skill student-qa), ``runs: app``: the app's ``GET /v1/sources/document``
(app/skill_runtime/student_qa/retrieval/sources.py), the document the chat's source panel shows. The file name is
checked by the schema as the app checks it (``kb_*.md``); an unknown one is the app's 404 (NOT_FOUND).
"""
from __future__ import annotations

from mcp_servers.core.errors import ErrorCode, ToolError

UPSTREAM_TIMEOUT_S = 25  # under timeout_s (30)


def run(arguments: dict, context) -> dict:
    query = {key: arguments[key] for key in ("source", "passage") if arguments.get(key)}
    answer = context.upstream.call("GET", "/v1/sources/document", query=query, timeout_s=UPSTREAM_TIMEOUT_S)
    if not isinstance(answer, dict) or not isinstance(answer.get("passages"), list):
        raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent trả lời không đúng dạng.")
    lines = [str(answer.get("title") or "")] + ([str(answer["url"])] if answer.get("url") else [])
    if answer.get("before"):
        lines.append(f"(bỏ {answer['before']} đoạn ở trước)")
    for item in answer["passages"]:
        mark = "▶ " if item.get("id") == answer.get("focus") else ""
        lines.append(f"\n{mark}{item.get('section', '')}\n{item.get('text', '')}")
    if answer.get("after"):
        lines.append(f"\n(bỏ {answer['after']} đoạn ở sau)")
    return {**answer, "text": "\n".join(lines)}
