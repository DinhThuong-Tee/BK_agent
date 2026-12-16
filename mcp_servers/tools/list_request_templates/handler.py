"""Tool ``list_request_templates`` (skill student-requests), ``runs: app``: the app's ``GET /v1/student-requests``
(app/skill_runtime/student_requests/student_requests.py), the templates the chat's form card shows. Read only: no tool of
this server drafts or sends mail; mail goes only through the app's «Xác nhận gửi» (mail_send.py).
"""
from __future__ import annotations

from mcp_servers.core.errors import ErrorCode, ToolError

UPSTREAM_TIMEOUT_S = 25  # under timeout_s (30)


def run(arguments: dict, context) -> dict:
    answer = context.upstream.call("GET", "/v1/student-requests", timeout_s=UPSTREAM_TIMEOUT_S)
    if not isinstance(answer, dict) or not isinstance(answer.get("templates"), list):
        raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent trả lời không đúng dạng.")
    templates = answer["templates"]
    lines = []
    for item in templates:
        where = item.get("recipient_email") or item.get("submit_at") or item.get("form_url") or ""
        lines.append(f"- {item.get('title')} (`{item.get('id')}`)" + (f": {where}" if where else ""))
    return {"templates": templates,
            "text": "Mẫu đơn/email:\n" + "\n".join(lines) if lines else "Chưa có mẫu đơn/email nào dùng được."}
