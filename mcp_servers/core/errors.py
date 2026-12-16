"""Business errors of a tool call (docs/mcp_server_plan.md, «Lỗi»).

A tool that fails returns a result with ``isError: true`` whose text gives ``error_code``, ``message`` (for the
student and the agent, in Vietnamese) and ``hint`` (what the agent can do about it). A malformed JSON-RPC request or
an unknown tool is a protocol error instead (``protocol``). A stack trace never leaves the server: it goes to the
log on stderr.
"""
from __future__ import annotations

from enum import Enum


class ErrorCode(str, Enum):
    INVALID_INPUT = "INVALID_INPUT"
    NOT_FOUND = "NOT_FOUND"
    TIMEOUT = "TIMEOUT"
    UPSTREAM_ERROR = "UPSTREAM_ERROR"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    INTERNAL = "INTERNAL"


HINTS = {
    ErrorCode.INVALID_INPUT: "Sửa tham số theo inputSchema của tool rồi gọi lại tối đa 1 lần.",
    ErrorCode.NOT_FOUND: "Hỏi sinh viên thông tin đúng; không tự đoán.",
    ErrorCode.TIMEOUT: "Gọi lại 1 lần với phạm vi nhỏ hơn; vẫn hết giờ thì báo sinh viên.",
    ErrorCode.UPSTREAM_ERROR: "App BK-Agent hoặc dịch vụ phía sau đang lỗi; báo sinh viên nguyên văn, không tự suy đoán.",
    ErrorCode.PERMISSION_DENIED: "Không thử đường khác; báo sinh viên rằng thao tác này không được phép.",
    ErrorCode.INTERNAL: "Báo sinh viên lỗi nguyên văn kèm request_id; không tự viết code thay thế.",
}

HTTP_STATUS = {
    ErrorCode.INVALID_INPUT: 422,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.TIMEOUT: 504,
    ErrorCode.UPSTREAM_ERROR: 502,
    ErrorCode.PERMISSION_DENIED: 403,
    ErrorCode.INTERNAL: 500,
}


class ToolError(Exception):
    """Raised by a handler (or the executor) to end the call with a business error."""

    def __init__(self, code: ErrorCode, message: str, hint: str | None = None):
        super().__init__(message)
        self.code = ErrorCode(code)
        self.message = message
        self.hint = hint or HINTS[self.code]

    def as_dict(self) -> dict:
        return {"error_code": self.code.value, "message": self.message, "hint": self.hint}
