"""The university's portals read for the user of an agent outside the app (owner, 2026-12-25; mcp_servers/DECISIONS.md
D33): the same pages and scripts as ``qldt_portal``, in a browser window that has nothing of the student in it.

- Its own profile folder, new and empty for every read (``data/guest-browser/guest-…``), never ``data/hust-browser``, which
  keeps the student's sign-in. It is deleted when the read ends, whatever happened, so the next caller starts signed out.
- It opens on the university's own sign-in page, with no question of BK-Agent's before it (owner, 2026-12-25: the portal is
  a public site, signing in there is the user's consent). Closing the window is a refusal.
- Read only: the four operations of ``READS``. What they return goes to the caller and is kept nowhere: not in the
  30-minute readings the student's drafts use (``portal_marks._last``, ``portal_timetable._last``), not in the study
  profile, not in a log.

One guest at a time; the student's own window (``qldt_portal.portal``) is another browser and is not held up. The window
opens on this computer, where the server runs: an agent on another machine needs BK-Agent there.
"""
from __future__ import annotations

import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from app.core.paths import HOME
from app.skill_runtime.academic_registration.qldt_portal import QldtPortal

GUEST_DIR = HOME / "data" / "guest-browser"
WAIT = 130  # seconds for the sign-in, inside qldt_portal.RUN_TIMEOUT (180)
# The portal class can also register and drop classes: a guest never reaches those.
READS = frozenset({"aggregate_result", "course_marks", "program", "my_timetable"})

NOTES = {
    "declined": "Người dùng đã đóng cửa sổ đăng nhập, nên không có gì được đọc.",
    "authentication_required": f"BK-Agent đã mở trang đăng nhập và chờ {WAIT} giây nhưng chưa thấy đăng nhập xong. "
                               "Người dùng đăng nhập trong cửa sổ đó, không gửi mật khẩu cho agent; gọi lại khi họ sẵn sàng.",
    "busy": "BK-Agent đang đọc cổng trường cho một lời gọi khác từ bên ngoài. Gọi lại sau ít phút.",
    "timeout": "Cổng trường không phản hồi kịp nên chưa đọc được.",
    "mismatch": "Trang của cổng trường không có bảng cần đọc, nên không đọc gì.",
    "data": "Cổng trường trả dữ liệu không đúng dạng đã biết, nên không dùng.",
}
UNREADABLE = "Chưa đọc được cổng trường (không mở được trang, hoặc cửa sổ đã đóng)."

_turn = threading.Lock()


class GuestPortal(QldtPortal):
    """One read in a window of its own; the profile folder goes with it."""

    def _operate(self, operation, *args):
        try:
            return getattr(self, "_" + operation)(WAIT, lambda: self.context_closed)
        except Exception as failure:
            if self.context_closed or "has been closed" in str(failure):  # Playwright's words for a closed window
                return {"status": "declined"}
            raise
        finally:
            self._drop_browser()
            _remove(self.profile)

    def _browser_page(self):
        return self._open_page()  # a window the user closed is a refusal: never opened again

    def _profile_of(self, browser):
        return self.profile  # new for this read, so only one browser ever uses it


def _remove(folder: Path) -> None:
    for _ in range(6):  # the browser lets go of its files a moment after it closes
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return
        time.sleep(0.5)


def read(operation: str) -> dict:
    """``operation`` of ``READS`` in a new guest window: its result as ``QldtPortal.run`` gives it."""
    if operation not in READS:
        raise ValueError(operation)
    if not _turn.acquire(blocking=False):
        return {"status": "busy"}
    try:
        GUEST_DIR.mkdir(parents=True, exist_ok=True)
        for left in GUEST_DIR.glob("guest-*"):  # of a run the app did not live to finish
            shutil.rmtree(left, ignore_errors=True)
        portal = GuestPortal(profile=Path(tempfile.mkdtemp(prefix="guest-", dir=GUEST_DIR)))
        try:
            return portal.run(operation)
        finally:
            portal.executor.shutdown(wait=False)
    finally:
        _turn.release()


def answer(operation: str, show: Callable[[dict], str]) -> dict:
    """``{"found", "status", "text"}`` of one read; ``show`` turns a finished result into the text, a ValueError
    (``PortalData``) meaning the page is not the one it knows."""
    result = read(operation)
    status = result.get("status") or "unavailable"
    if status == "stopped":  # the window was closed during the sign-in
        status = "declined"
    if status == "finished":
        try:
            return {"found": True, "status": status, "text": show(result)}
        except ValueError:
            status = "data"
    return {"found": False, "status": status, "text": NOTES.get(status, UNREADABLE)}
