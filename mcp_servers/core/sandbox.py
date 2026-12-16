"""Paths a tool argument may name: only inside the allowed folders (``Config.allowed_roots``).

A ``..`` part is refused before anything is resolved; then the path is resolved with its symlinks followed, and the
real place must still be inside an allowed folder, so a link pointing out of it is refused too. A relative path is
taken from the first allowed folder.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from mcp_servers.core.errors import ErrorCode, ToolError


def resolve(path: object, roots: Iterable[Path]) -> Path:
    if not isinstance(path, str) or not path.strip() or "\x00" in path:
        raise ToolError(ErrorCode.INVALID_INPUT, "Đường dẫn trống hoặc không hợp lệ.")
    raw = Path(path.strip())
    if ".." in raw.parts:
        raise ToolError(ErrorCode.PERMISSION_DENIED, "Đường dẫn không được chứa «..».")
    allowed = [Path(root).resolve() for root in roots]
    if not allowed:
        raise ToolError(ErrorCode.PERMISSION_DENIED, "Server không cho tool này đọc tệp nào.")
    real = (raw if raw.is_absolute() else allowed[0] / raw).resolve()
    if not any(real == root or real.is_relative_to(root) for root in allowed):
        raise ToolError(ErrorCode.PERMISSION_DENIED, "Đường dẫn nằm ngoài các thư mục được phép.",
                        "Chỉ dùng tệp trong thư mục dữ liệu của app; hỏi sinh viên đường dẫn đúng.")
    return real
