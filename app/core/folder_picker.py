"""Windows' folder dialog for the work folder (docs/work_folder.md). Only the desktop shell can open one: it registers
``ask`` when its window is there (desktop/shell.py). The page in the window calls the bridge's ``pick_folder``; a page in
the browser asks the server, which opens the same dialog in front of the app's window (work_folder_routes.py). Either way
the path comes from the dialog, never from the page."""
from __future__ import annotations

import logging
import threading
from typing import Callable

from mcp_servers.services.work_folder import folder

logger = logging.getLogger(__name__)
Ask = Callable[[], "str | None"]
NO_WINDOW = "Chỉ chọn được thư mục khi BK-Agent đang chạy dưới dạng app trên máy này."
OPEN_ALREADY = "Hộp thoại chọn thư mục đang mở trong cửa sổ BK-Agent."
FAILED = "Chưa mở được hộp thoại chọn thư mục. Bạn thử lại."

_ask: Ask | None = None
_open = threading.Lock()


class Unavailable(Exception):
    """No dialog can be opened now; the message says why."""


def register(ask: Ask | None) -> None:
    global _ask
    _ask = ask


def available() -> bool:
    return _ask is not None


def pick() -> dict[str, str]:
    """Open the dialog, wait for the student and keep what they chose: ``{path, error}``, both '' when they cancelled."""
    ask = _ask
    if ask is None:
        raise Unavailable(NO_WINDOW)
    if not _open.acquire(blocking=False):
        raise Unavailable(OPEN_ALREADY)
    try:
        path = ask()
        return {"path": folder.choose(path), "error": ""} if path else {"path": "", "error": ""}
    except ValueError as refused:
        return {"path": "", "error": str(refused)}
    except Exception:  # noqa: BLE001 - the window failed, or the setting could not be written
        logger.exception("folder dialog failed")
        return {"path": "", "error": FAILED}
    finally:
        _open.release()
