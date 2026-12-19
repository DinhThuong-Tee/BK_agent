"""Tool ``list_skills`` (the app's core), ``runs: app``: the app's ``GET /v1/skills`` (the Skills page's list); it
also registers the bundled user skills in the app's database, so it stays the app's read."""
from __future__ import annotations

from mcp_servers.core.errors import ErrorCode, ToolError

UPSTREAM_TIMEOUT_S = 25  # under timeout_s (30)


def run(arguments: dict, context) -> dict:
    answer = context.upstream.call("GET", "/v1/skills", timeout_s=UPSTREAM_TIMEOUT_S)
    if not isinstance(answer, dict) or not isinstance(answer.get("skills"), list) \
            or not isinstance(answer.get("builtins"), list):
        raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent trả lời không đúng dạng.")
    lines = ["Skill có sẵn:"] + [f"- {item.get('name')} (`{item.get('id')}`)" for item in answer["builtins"]]
    if answer["skills"]:
        lines += ["Skill tải lên:"] + [f"- {item.get('name')} (`{item.get('id')}`): "
                                       + ("bật" if item.get("enabled") else "tắt") for item in answer["skills"]]
    return {**answer, "text": "\n".join(lines)}
