"""One read of the work folder as a tool answers it: the folder looked up and checked now, a refusal as a ToolError."""
from __future__ import annotations

from typing import Callable

from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.services.work_folder import folder, inside

ASK_STUDENT = "Báo sinh viên đúng lý do này; app không nhận đường dẫn thư mục do chat hay model đưa."
OTHER_PATH = "Không thử đường khác tới cùng tệp đó; sửa tham số rồi gọi lại tối đa 1 lần."


def answer(read: Callable[..., dict], **arguments) -> dict:
    try:
        return read(folder.current(), **arguments)
    except folder.Unavailable as failure:
        raise ToolError(ErrorCode.NOT_FOUND, str(failure), ASK_STUDENT) from None
    except inside.Refused as failure:
        raise ToolError(ErrorCode.INVALID_INPUT, str(failure), OTHER_PATH) from None
