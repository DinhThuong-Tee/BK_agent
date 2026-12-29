"""The ways a ``runs: app`` tool hands its work to the BK-Agent app (docs/mcp_server_plan.md, 4b).

- ``read_tool``: a read tool the app serves at ``POST /v1/tools/<skill id>/<tool>`` (app/core/mcp/skill_api.py). The
  app answers ``{"text", "data"}``; the tool's result is ``data`` with ``text`` filled in. A 409 (the tool refused its
  arguments, ``ToolRetry`` / ``ToolStop``) is INVALID_INPUT with the app's words.
- ``draft_tool``: a drafting tool. It goes to the app's ``POST /v1/mcp/server/drafts`` (one JSON-RPC
  ``tools/call``; app/core/mcp/server_page.py; until đợt 2 the old MCP endpoint ``POST /mcp/<server>``), so the
  draft, the wait for «Cho phép một lần» on the app's MCP page, the confirmation and the receipt are exactly the app's
  (app/core/mcp/protocol.py ``call_draft``). Nothing is written before the student approves there; a refusal or an
  expired wait is PERMISSION_DENIED with the app's text, nothing done. A draft writes to the student's calendar or
  registration, so only the app's own agent calls it (``data: owner``; DECISIONS.md D32): the request carries the app's
  key, and the app refuses one without it (PERMISSION_DENIED).
- ``guest_portal``: a school portal read for the user of an agent outside the app, who signs in to a new window
  (``POST /v1/guest-portal/<page>``; DECISIONS.md D33).

None is retried: a portal read and a draft are not idempotent.
"""
from __future__ import annotations

import json
import re

from mcp_servers.core.config import APP_URL
from mcp_servers.core.errors import ErrorCode, ToolError

REFUSED = re.compile(r"HTTP 4\d\d: (.*)", re.DOTALL)  # protocol.call_draft's words for a 4xx of /v1/drafts
# The start of the app's answer when the student declined or did not answer in time (protocol.DECLINED_TEXT);
# mcp_servers/tests/test_forward.py pins it against the app's own text.
DECLINED_START = "Sinh viên "
NOT_ALLOWED = -32001  # app/core/mcp/protocol.py: the call does not come from the app's own agent
APP_KEY_HEADER = "X-BK-Agent-Key"  # app/core/mcp/server_link.py HEADER
GUEST_TIMEOUT_S = 290  # the window's 180 s (qldt_portal.RUN_TIMEOUT) and its closing; under those tools' timeout_s (300)
DRAFTS_PATH = "/v1/mcp/server/drafts"  # app/core/mcp/server_page.py
APP_ONLY_HINT = "Người dùng nhờ BK-Agent làm việc này trong khung chat của app; không tự làm thay, không gọi lại."
APPROVAL_HINT = (f"Sinh viên duyệt trên trang MCP của BK-Agent ({APP_URL}/mcp). Không gọi lại khi sinh viên "
                 "chưa yêu cầu lại.")


def read_tool(context, skill_id: str, tool: str, arguments: dict, timeout_s: float) -> dict:
    answer = context.upstream.call("POST", f"/v1/tools/{skill_id}/{tool}", body=arguments, idempotent=False,
                                   timeout_s=timeout_s)
    if not isinstance(answer, dict):
        raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent trả lời không đúng dạng.")
    data = answer.get("data") if isinstance(answer.get("data"), dict) else {}
    return {**data, "text": str(answer.get("text") or data.get("text") or "")}


def guest_portal(context, page: str) -> dict:
    answer = context.upstream.call("POST", f"/v1/guest-portal/{page}", body={}, idempotent=False, timeout_s=GUEST_TIMEOUT_S)
    if not isinstance(answer, dict) or not answer.get("text"):
        raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent trả lời không đúng dạng.")
    return {"found": answer.get("found") is True, "text": str(answer["text"])}


def draft_tool(context, tool: str, arguments: dict, timeout_s: float) -> dict:
    message = {"jsonrpc": "2.0", "id": context.request_id, "method": "tools/call",
               "params": {"name": tool, "arguments": arguments}}
    answer = context.upstream.call("POST", DRAFTS_PATH, body=message, idempotent=False, timeout_s=timeout_s,
                                   headers={APP_KEY_HEADER: context.config.app_key or ""})
    if not isinstance(answer, dict):
        raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent trả lời không đúng dạng.")
    if "error" in answer:
        failure = answer["error"] or {}
        words = str(failure.get("message") or "Lỗi giao thức MCP.")
        if failure.get("code") == NOT_ALLOWED:
            raise ToolError(ErrorCode.PERMISSION_DENIED, words, APP_ONLY_HINT)
        raise ToolError(ErrorCode.UPSTREAM_ERROR, words)
    result = answer.get("result") or {}
    text = "\n".join(str(item.get("text", "")) for item in result.get("content") or [] if isinstance(item, dict))
    if result.get("isError"):
        if text.startswith(DECLINED_START):
            raise ToolError(ErrorCode.PERMISSION_DENIED, text, APPROVAL_HINT)
        refused = REFUSED.match(text)
        if refused:  # the drafting tool refused before any draft (ToolRetry / ToolStop, a 4xx of /v1/drafts)
            raise ToolError(ErrorCode.INVALID_INPUT, _detail(refused.group(1)))
        raise ToolError(ErrorCode.UPSTREAM_ERROR, text or "Không thực hiện được.")
    return {"text": text}


def _detail(body: str) -> str:
    try:
        detail = json.loads(body).get("detail")
    except (ValueError, AttributeError):
        return body[:500]
    return str(detail)[:500] if detail else body[:500]
