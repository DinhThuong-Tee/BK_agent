"""Tool ``edit_file_copy``. Its schema and words are here with the others of the sub-server; the work is the app's
(app/core/file_copies.py), which keeps the copy and shows it in the chat. A call that reaches this server is refused."""
from __future__ import annotations

from mcp_servers.core.errors import ErrorCode, ToolError

IN_CHAT = "Chỉ làm được bản sửa trong khung chat của BK-Agent, nơi sinh viên xem rồi mới tải về."


def run(arguments: dict, context) -> dict:
    raise ToolError(ErrorCode.PERMISSION_DENIED, IN_CHAT)
