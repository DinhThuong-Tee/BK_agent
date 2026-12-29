"""Tool ``draft_file_changes``. Its schema and words are here with the others of the sub-server; the work is the app's
(app/core/file_changes.py), after «Cho phép một lần» on the card in the chat that shows every change (agent/file_tools.py).
This server never touches the student's files, so a call that reaches it is refused."""
from __future__ import annotations

from mcp_servers.core.errors import ErrorCode, ToolError

IN_CHAT = "Chỉ đổi tên, chuyển, xóa tệp được trong khung chat của BK-Agent, sau khi sinh viên xem từng mục và bấm «Cho phép một lần»."


def run(arguments: dict, context) -> dict:
    raise ToolError(ErrorCode.PERMISSION_DENIED, IN_CHAT)
