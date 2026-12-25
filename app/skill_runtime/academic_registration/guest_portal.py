"""The university's portals read for the user of an agent outside the app (owner, 2026-12-25; mcp_servers/DECISIONS.md
D33): the same pages and scripts as ``qldt_portal``, in a Chrome window that has nothing of the student in it.

- Its own profile folder, new and empty for every read (``data/guest-browser/guest-…``), never ``data/hust-browser``, which
  keeps the student's sign-in. It is deleted when the read ends, whatever happened, so the next caller starts signed out.
- The window first says who is asking and for what (``ASK_PAGE``): whoever signs in there hands the figures of that
  account to the other program, so nothing opens before «Đồng ý». Closing the window is a refusal.
- Read only: the four operations of ``PAGES``. What they return goes to the caller and is kept nowhere: not in the
  30-minute readings the student's drafts use (``portal_marks._last``, ``portal_timetable._last``), not in the study
  profile, not in a log.

One guest at a time; the student's own window (``qldt_portal.portal``) is another Chrome and is not held up. The window
opens on this computer, where the server runs: an agent on another machine needs BK-Agent there.
"""
from __future__ import annotations

import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from app.core.settings import ROOT
from app.skill_runtime.academic_registration.qldt_portal import QldtPortal

GUEST_DIR = ROOT / "data" / "guest-browser"
WAIT = 130  # seconds for «Đồng ý» and the sign-in together, inside qldt_portal.RUN_TIMEOUT (180)
PAGES = {"aggregate_result": "bảng điểm tổng hợp từng học kỳ (GPA, CPA, tín chỉ, cảnh báo) trên QLĐT",
         "course_marks": "điểm từng môn trên ctt-sis",
         "program": "chương trình đào tạo và điểm các môn đã học trên ctt-sis",
         "my_timetable": "thời khóa biểu trên QLĐT"}
ASK_PAGE = """<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>BK-Agent: ứng dụng khác xin đọc cổng trường</title>
<style>:root{color-scheme:light dark}body{font:16px/1.6 system-ui,sans-serif;max-width:40rem;margin:12vh auto;padding:0 1.5rem}
button{font:inherit;padding:.6rem 1.1rem;margin:.5rem .5rem 0 0;cursor:pointer}</style></head><body>
<h1>Một ứng dụng khác xin đọc cổng trường</h1>
<p>Ứng dụng này không phải BK-Agent. Nó nhờ BK-Agent đọc <strong>%s</strong>.</p>
<p>Bạn đăng nhập tài khoản nào ở cửa sổ này thì số liệu của tài khoản đó được gửi cho ứng dụng kia. Nếu bạn không vừa yêu
cầu việc này ở một ứng dụng khác, hãy bấm «Từ chối».</p>
<p>Cửa sổ này không dùng phiên đăng nhập của BK-Agent. BK-Agent không giữ mật khẩu, phiên đăng nhập hay số liệu đọc được; đọc
xong cửa sổ tự đóng và xóa.</p>
<button id="yes">Đồng ý, tới trang đăng nhập</button><button id="no">Từ chối</button>
<script>for (const id of ['yes', 'no']) document.getElementById(id).onclick = () => { document.body.dataset.answer = id; };</script>
</body></html>"""

NOTES = {
    "declined": "Người dùng từ chối hoặc đã đóng cửa sổ, nên không có gì được đọc.",
    "unanswered": f"BK-Agent đã mở cửa sổ xin phép và chờ {WAIT} giây nhưng chưa ai bấm «Đồng ý», nên không có gì được đọc.",
    "authentication_required": f"BK-Agent đã mở trang đăng nhập và chờ tổng cộng {WAIT} giây nhưng chưa thấy đăng nhập xong. "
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
        deadline = time.monotonic() + WAIT
        try:
            answer = self._ask(PAGES[operation], deadline)
            if answer != "agreed":
                return {"status": answer}
            return getattr(self, "_" + operation)(max(1, int(deadline - time.monotonic())), lambda: self.context_closed)
        finally:
            self._drop_browser()
            _remove(self.profile)

    def _browser_page(self):
        return self._open_page()  # a window the user closed is a refusal: never opened again

    def _ask(self, what: str, deadline: float) -> str:
        """"agreed", "declined" (the button, or the window closed) or "unanswered"."""
        page = self._window()
        page.set_content(ASK_PAGE % what)
        page.bring_to_front()
        try:
            page.wait_for_function("() => document.body.dataset.answer", polling=300,
                                   timeout=max(1, int((deadline - time.monotonic()) * 1000)))
            return "agreed" if page.evaluate("() => document.body.dataset.answer") == "yes" else "declined"
        except Exception as failure:
            return "declined" if self.context_closed or "closed" in str(failure).lower() else "unanswered"


def _remove(folder: Path) -> None:
    for _ in range(6):  # Chrome lets go of its files a moment after it closes
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return
        time.sleep(0.5)


def read(operation: str) -> dict:
    """``operation`` of ``PAGES`` in a new guest window: its result as ``QldtPortal.run`` gives it."""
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
