"""One read of the computer's files as a tool answers it: the switch looked at now, a refusal as a ToolError."""
from __future__ import annotations

from typing import Callable

from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.services.computer_files import inside, places

ASK_STUDENT = "Báo sinh viên đúng lý do này; chỉ sinh viên bật được, không ai bật thay trong chat."
OTHER_PATH = "Không thử đường khác tới cùng tệp đó; sửa tham số rồi gọi lại tối đa 1 lần."


def answer(read: Callable[..., dict], **arguments) -> dict:
    try:
        places.check()
        return read(**arguments)
    except places.Unavailable as failure:
        raise ToolError(ErrorCode.NOT_FOUND, str(failure), ASK_STUDENT) from None
    except inside.Refused as failure:
        raise ToolError(ErrorCode.INVALID_INPUT, str(failure), OTHER_PATH) from None
