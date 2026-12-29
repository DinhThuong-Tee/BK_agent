"""Drive QLĐT "Đăng ký lớp học phần" in the student's own browser window: Chrome, or Edge on a computer without it.

Elements are found by the visible texts of the school's 2026 registration guide (menu "Học tập" →
"Đăng ký lớp học phần", tabs "Bước 1: Chọn lớp" / "Bước 2: Gửi đăng ký", search box "Mã lớp, mã học
phần", buttons "Xác nhận đăng ký" / "Xác nhận", column "KQ đăng ký"), never by CSS selectors from a
model. Any element that is not found exactly once stops the run with a description instead of a
guess. The run stops twice for the student: Office 365 sign-in, and the reCAPTCHA of the final
confirmation dialog, which the app never solves or bypasses.

Read-only operations share the window and its sign-in: ``_aggregate_result`` (/tiendo) and ``_my_timetable``
(/tkb qldt). They wait for the student to sign in and never click or type. ``_course_marks`` (/tiendo điểm) and
``_program`` (/tiendo chương trình) read the older site ctt-sis.hust.edu.vn, in a tab of the same window, with a sign-in
of its own (``sis_pages.py``, inherited). ``_sis_courses`` adds or removes courses on ctt-sis "Đăng ký học phần" and
presses "Gửi đăng ký" (``sis_courses.py``, inherited), after the student's «Cho phép một lần».

This window and its profile are the student's. An agent outside the app gets another one (``guest_portal.py``).
"""
from __future__ import annotations

import logging
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from urllib.parse import urlsplit

from app.core.paths import HOME, missing_part
from app.skill_runtime.academic_registration.sis_courses import SisCoursesMixin
from app.skill_runtime.academic_registration.sis_pages import SisPagesMixin

START_URL = "https://qldt.hust.edu.vn/students"
PROFILE = HOME / "data" / "hust-browser"
BROWSERS = ("chrome", "msedge")  # Playwright's names, in this order; every Windows comes with Edge
# Read by the transcript page /students/learn/personal-transcript; cookie-only, CORS allows qldt with credentials.
AGGREGATE_RESULT_URL = "https://student.hust.edu.vn/api/v1/academic-result/aggregate-result"
# The student's own timetable (menu "Học tập" → "Thời khoá biểu"), an Ant Design table; URL from the owner, 2026-12-09.
TIMETABLE_URL = "https://qldt.hust.edu.vn/students/learn/timetable"
TIMETABLE_ROW = "tr.ant-table-row"
TIMETABLE_READY = TIMETABLE_ROW + ", .ant-table-placeholder, .ant-empty"
# The table shows its "empty" box, at times without a spinner, until this API of the portal has answered, and the page
# calls it only after other services (7 s after opening, 2026-12-25; a fixed wait of 10 s still read 8 classes as none). So
# "no class" needs its answer, then TIMETABLE_SETTLE seconds without a row; no answer in TIMETABLE_WAIT is no reading.
TIMETABLE_API = "/timetables/student-timetable"
TIMETABLE_WAIT, TIMETABLE_SETTLE = 40, 3
# The table's leaf column titles (a grid over rowSpan/colSpan) and each row's cells as lines. Rows and titles inside
# the copies Ant Design draws for fixed columns are left out, so a class is read once.
TIMETABLE_SCRIPT = """() => {
    const clean = s => (s || '').replace(/[ \\t]+/g, ' ').trim();
    const copy = el => el.closest('.ant-table-fixed-left, .ant-table-fixed-right');
    const grid = [];
    [...document.querySelectorAll('thead tr')].filter(tr => !copy(tr)).forEach((tr, r) => {
        grid[r] = grid[r] || []; let c = 0;
        [...tr.children].forEach(th => {
            while (grid[r][c] !== undefined) c++;
            for (let i = 0; i < (th.rowSpan || 1); i++) for (let j = 0; j < (th.colSpan || 1); j++)
                (grid[r + i] = grid[r + i] || [])[c + j] = clean(th.innerText).replace(/\\s+/g, ' ');
            c += th.colSpan || 1;
        });
    });
    const rows = [...document.querySelectorAll('tr.ant-table-row')].filter(tr => !copy(tr)).map(tr =>
        [...tr.querySelectorAll(':scope > td')].map(td => td.innerText.split('\\n').map(clean).filter(Boolean)));
    const pages = document.querySelectorAll('.ant-pagination .ant-pagination-item').length;
    return {headers: grid[grid.length - 1] || [], rows: rows, paged: pages > 1};
}"""
MENU, ITEM = "Học tập", "Đăng ký lớp học phần"
HEADING = re.compile(r"Đăng ký lớp kỳ\s*(\d{5})")
STEP1, STEP2 = "Bước 1: Chọn lớp", "Bước 2: Gửi đăng ký"
SEARCH = "Mã lớp, mã học phần"
CONFIRM, FINAL, UNDO, CANCEL = "Xác nhận đăng ký", "Xác nhận", "Hủy thay đổi", "Hủy"
WARNING = re.compile(r"Trùng thời kh(?:oá|óa|oa)\s*biểu|Chưa chọn đủ các lớp|không đủ điều kiện|không thể đăng ký", re.I)
SUBMITTED = re.compile(r"gửi đăng ký lớp thành công", re.I)
RESULT_COLUMN = "KQ đăng ký"
RESULTS = {"Thành công": "registered", "Hết chỗ": "full", "Đã chọn": "not_submitted", "Yêu cầu hủy": "cancel_pending"}
CLASS_CODE = re.compile(r"\d{6}")


logger = logging.getLogger(__name__)
RUN_TIMEOUT = 180  # seconds; Playwright's own waits are 8–30 s per step
SIGN_IN_WAIT = 120  # seconds a read-only operation waits for the student to sign in, inside RUN_TIMEOUT


READ_ONLY = {"aggregate_result", "my_timetable", "course_marks", "program"}
# Writes on ctt-sis in a tab of their own: they leave the QLĐT tab (and a class registration waiting in it) alone.
SIS_WRITES = {"sis_courses"}
# A registration step that ends with nothing left open in the window for the student.
REGISTRATION_DONE = {"finished", "confirmation_closed", "wrong_term"}


class PortalMismatch(Exception):
    """The page does not look like the guide at a step; nothing further is clicked."""


class NoBrowser(Exception):
    """Neither Chrome nor Edge is on this computer."""


class QldtPortal(SisPagesMixin, SisCoursesMixin):
    def __init__(self, start_url=START_URL, profile=PROFILE, headless=False, timeout_ms=8000):
        self.start_url, self.profile, self.headless, self.timeout_ms = start_url, profile, headless, timeout_ms
        # Sync Playwright objects must stay on the thread that created them.
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qldt-portal")
        self.playwright = self.context = self.page = None
        self.context_closed = False  # set by the browser when the student closes the window
        # One portal operation at a time across all chats. A read waits for the read before it (one question may ask
        # for two, at the same time); anything next to a registration step or other write is told to wait instead.
        self.busy = threading.Lock()
        self.writing = False  # the operation holding ``busy`` is not a read-only one
        # A registration step left the window waiting for the student (the confirmation dialog and its reCAPTCHA,
        # the sign-in, the classes ticked earlier): a read-only operation then leaves the window open.
        self.holding = False

    def _operate(self, operation, *args):
        """The operation, on the browser's thread. After a read-only one the whole window is closed (chủ dự án,
        2026-12-09: "đóng thì đóng hết"), unless the student is still to sign in there or a registration step is
        waiting in it."""
        status = None
        try:
            result = getattr(self, "_" + operation)(*args)
            status = (result or {}).get("status")
            return result
        finally:
            if operation in SIS_WRITES:
                pass
            elif operation not in READ_ONLY:
                self.holding = status not in REGISTRATION_DONE
            elif status != "authentication_required" and not self.holding:
                self._drop_browser()

    def run(self, operation, *args):
        queued = operation in READ_ONLY and not self.writing
        if not (self.busy.acquire(blocking=False) or queued and self.busy.acquire(timeout=RUN_TIMEOUT)):
            return {"status": "busy", "message": "Cổng QLĐT đang thực hiện một yêu cầu khác. Chưa gửi gì cho yêu cầu này; "
                                                 "hãy đợi một lát rồi nhắn 'tiếp tục'."}
        self.writing = operation not in READ_ONLY
        try:
            future = self.executor.submit(self._operate, operation, *args)
        except Exception:
            self.busy.release()
            raise
        # Released when the operation really ends, even after a timeout below (the browser thread keeps going).
        future.add_done_callback(lambda _: self.busy.release())
        try:
            return future.result(timeout=RUN_TIMEOUT)
        except FuturesTimeout:
            return {"status": "timeout", "message": f"Cổng QLĐT không phản hồi sau {RUN_TIMEOUT} giây. Kết quả chưa rõ: "
                                                    "hãy xem cột “KQ đăng ký” trên cổng trước khi thử lại."}
        except PortalMismatch as exc:
            return {"status": "mismatch", "message": str(exc)}
        except ImportError:
            return {"status": "unavailable", "message": missing_part("phần mở cổng của Trường", "Chạy pip install -r requirements.txt.")}
        except NoBrowser:
            return {"status": "unavailable", "message": "Máy này không có Chrome hay Edge nên chưa mở được cổng của Trường. "
                                                        "Cài một trong hai rồi thử lại."}
        except Exception:
            # Only the operation and the error: a page's text (marks, names) is never in a Playwright error.
            logger.warning("QLĐT %s failed", operation, exc_info=True)
            return {"status": "unavailable", "message": "Không mở được cổng QLĐT hoặc cửa sổ trình duyệt đã đóng. Chưa gửi gì; hãy thử lại."}

    # --- browser ------------------------------------------------------------------------------
    def _drop_browser(self):
        """Forget a browser the student closed, so the next run launches a new one (review F038)."""
        context, playwright = self.context, self.playwright
        self.playwright = self.context = self.page = None
        self.context_closed = False
        self.sis_tab = None
        for stop in (getattr(context, "close", None), getattr(playwright, "stop", None)):
            try:
                if stop:
                    stop()
            except Exception:
                pass

    def _browser_page(self):
        if self.context is not None and self.context_closed:
            self._drop_browser()
        try:
            return self._open_page()
        except Exception as exc:
            if self.context is None or not (self.context_closed or "closed" in str(exc).lower()):
                raise
            # The window was closed (Playwright's "Target page, context or browser has been closed"): start once more.
            self._drop_browser()
            return self._open_page()

    def _open_page(self):
        page = self._window()
        if not self._on_portal(page.url):
            page.goto(self.start_url, wait_until="domcontentloaded", timeout=30000)
        return page

    def _window(self):
        """The main tab of the window, launched when there is none yet; opens no address."""
        if self.context is None:
            from playwright.sync_api import sync_playwright
            self.playwright = sync_playwright().start()
            try:
                self.context = self._launch()
            except Exception:
                self.playwright.stop()
                self.playwright = None
                raise
            self.context_closed = False
            self.context.on("close", lambda _: setattr(self, "context_closed", True))
        if self.page is None or self.page.is_closed():
            self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
            self.page.set_default_timeout(self.timeout_ms)
        return self.page

    def _launch(self):
        """A visible window: the student signs in (Office 365, MFA) and ticks reCAPTCHA there. The browser's own sandbox
        stays on (Playwright turns it off by default, with a "--no-sandbox" warning bar)."""
        for browser in BROWSERS:
            profile = self._profile_of(browser)
            profile.mkdir(parents=True, exist_ok=True)
            try:
                return self.playwright.chromium.launch_persistent_context(
                    str(profile), channel=browser, headless=self.headless, chromium_sandbox=True)
            except Exception as error:
                if "is not found" not in str(error):  # Playwright's words for a browser that is not installed
                    raise
        raise NoBrowser

    def _profile_of(self, browser):
        """Two browsers cannot share a profile, and the student may install Chrome later."""
        return self.profile if browser == "chrome" else self.profile.with_name(f"{self.profile.name}-{browser}")

    def _on_portal(self, url):
        """Same site as the start page (or the Microsoft sign-in in between): never reload, which
        would close an open confirmation dialog."""
        here, start = urlsplit(url), urlsplit(self.start_url)
        if here.hostname == "login.microsoftonline.com":
            return True
        return here.scheme == start.scheme and (here.hostname or "").lower() == (start.hostname or "").lower()

    def _still_on_portal(self, page, what):
        """Right before a button that sends: the page must be the portal itself (not the sign-in, not a
        page a redirect or a link opened), or the click could land somewhere else."""
        here, start = urlsplit(page.url), urlsplit(self.start_url)
        if here.scheme != start.scheme or (here.hostname or "").lower() != (start.hostname or "").lower():
            raise PortalMismatch(f"Trang đang mở không còn là QLĐT ({here.hostname or page.url}) ngay trước {what}; app dừng lại, chưa gửi gì.")

    def _one(self, locator, what):
        # Single-page apps keep hidden copies of tabs and dialogs: only visible elements count.
        locator = locator.filter(visible=True)
        if locator.count() != 1:
            raise PortalMismatch(f"Không thấy đúng một {what} trên trang QLĐT; app dừng lại, chưa gửi gì.")
        return locator

    @staticmethod
    def _signed_in(page):
        if urlsplit(page.url).hostname == "login.microsoftonline.com" or page.locator('input[type="password"]:visible').count():
            return False
        return page.get_by_text(MENU, exact=True).filter(visible=True).count() > 0

    def _wait_for_sign_in(self, page, seconds, should_stop=None):
        """Bring the window forward and wait while the student signs in (Office 365, MFA); True once signed in.

        Only for read-only operations: nothing is clicked or typed. ``should_stop`` is checked every 2 s (Dừng)."""
        try:
            page.bring_to_front()
        except Exception:
            pass
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if should_stop is not None and should_stop():
                return False
            page.wait_for_timeout(2000)
            try:
                if self._signed_in(page):
                    return True
            except Exception:  # the page is between the sign-in and the portal: look again
                continue
        return False

    def _registration(self, page):
        heading = page.get_by_text(HEADING).filter(visible=True)
        if not heading.count():
            page.get_by_text(MENU, exact=True).filter(visible=True).first.click()
            self._one(page.get_by_text(ITEM, exact=True), f"mục “{ITEM}”").click()
            try:
                heading.first.wait_for(state="visible", timeout=15000)
            except Exception:
                raise PortalMismatch("Không mở được trang “Đăng ký lớp kỳ …”; có thể chưa đến đợt đăng ký.") from None
        return HEADING.search(heading.first.inner_text())[1]

    def _tab(self, page, name):
        self._one(page.get_by_text(name, exact=True), f"thẻ “{name}”").click()

    @staticmethod
    def _row(page, code):
        return page.get_by_role("row").filter(has=page.get_by_role("cell", name=code, exact=True)).filter(visible=True)

    @staticmethod
    def _status(cells):
        texts = [unicodedata.normalize("NFC", text).strip() for text in cells]
        return next((RESULTS[text] for text in texts if text in RESULTS), "unknown")

    def _results(self, page, codes):
        """Status of each class in the "Bước 2" table; a class shown on more than one row is "unknown"."""
        found = {}
        for code in codes:
            row = self._row(page, code)
            count = row.count()
            if count == 1:
                found[code] = self._status(row.get_by_role("cell").all_inner_texts())
            elif count > 1:
                found[code] = "unknown"
        return found

    def _pending(self, page):
        """Every class waiting in "Bước 2" ("Đã chọn" or "Yêu cầu hủy"): the final "Xác nhận" sends all of them,
        not only the classes of this run."""
        pending = {}
        for row in page.get_by_role("row").filter(visible=True).all():
            cells = row.get_by_role("cell").all_inner_texts()
            status = self._status(cells)
            code = next((text.strip() for text in cells if CLASS_CODE.fullmatch(text.strip())), None)
            if code and status in {"not_submitted", "cancel_pending"}:
                pending[code] = status
        return pending

    def _undo(self, page):
        """Press "Hủy thay đổi" (it lives in "Bước 1"); True when it was found and pressed."""
        undo = page.get_by_role("button", name=UNDO).filter(visible=True)
        if undo.count() != 1:
            step1 = page.get_by_text(STEP1, exact=True).filter(visible=True)
            if step1.count() == 1:
                step1.click()
            undo = page.get_by_role("button", name=UNDO).filter(visible=True)
        if undo.count() != 1:
            return False
        undo.click()
        return True

    def _strays(self, page, expected, operation):
        """Classes in "Bước 2" that the final "Xác nhận" would send although they are not in this draft."""
        wanted = "cancel_pending" if operation == "cancel" else "not_submitted"
        return sorted(code for code, status in self._pending(page).items() if code not in expected or status != wanted)

    def _stop(self, page, result):
        """Every stop after the app may have ticked something clears the ticks, so nothing waits in "Bước 2"."""
        result["undone"] = self._undo(page)
        return result

    def _notices(self, page):
        # Portal texts may be decomposed Unicode; compare in NFC.
        texts = page.locator("body").inner_text()
        return [line.strip() for line in unicodedata.normalize("NFC", texts).splitlines() if WARNING.search(line)]

    # --- operations ---------------------------------------------------------------------------
    def _signed_in_page(self, wait_for_sign_in=0, should_stop=None):
        """(page, None) once the student is signed in; (None, status) when not: "authentication_required", or
        "stopped" when Dừng ended the wait. Read-only operations only (nothing is clicked or typed)."""
        page = self._browser_page()
        if not self._signed_in(page):
            if not wait_for_sign_in:
                return None, "authentication_required"
            if not self._wait_for_sign_in(page, wait_for_sign_in, should_stop):
                stopped = should_stop is not None and should_stop()
                return None, "stopped" if stopped else "authentication_required"
        return page, None

    def _aggregate_result(self, wait_for_sign_in=0, should_stop=None):
        """Read only: the per-term summary behind "Bảng điểm cá nhân tổng hợp" (GPA, CPA, credits, warnings).

        The portal's own page calls this API with the student's cookies; the request is made from that page
        (``fetch`` with ``credentials: "include"``), so the app never reads, keeps or logs a cookie or token.
        Nothing on the page is clicked. With ``wait_for_sign_in`` (seconds) it waits for the student to sign in
        in the window and then goes on by itself."""
        page, status = self._signed_in_page(wait_for_sign_in, should_stop)
        if page is None:
            return {"status": status}
        got = page.evaluate("""async (url) => {
            try {
                const response = await fetch(url, {credentials: "include", headers: {Accept: "application/json"}});
                return {code: response.status, body: await response.text()};
            } catch (error) { return {code: 0, body: ""}; }
        }""", AGGREGATE_RESULT_URL)
        code = int((got or {}).get("code") or 0)
        if code in (401, 403):
            return {"status": "authentication_required"}
        if code != 200:
            return {"status": "unavailable", "code": code}
        return {"status": "finished", "body": got.get("body") or ""}

    def _my_timetable(self, wait_for_sign_in=0, should_stop=None):
        """Read only: the student's own table "Thời khoá biểu" (/students/learn/timetable), as its column titles and,
        per row, each cell's lines (app/skill_runtime/timetable_lookup/portal_timetable.py reads them).

        The page opens in a tab of its own, closed afterwards, so a registration dialog waiting for reCAPTCHA in the
        main tab stays open. Nothing is clicked or typed; the script only reads the table's text."""
        page, status = self._signed_in_page(wait_for_sign_in, should_stop)
        if page is None:
            return {"status": status}
        tab, answers = page.context.new_page(), []
        try:
            tab.set_default_timeout(self.timeout_ms)
            tab.on("response", lambda response: answers.append((time.monotonic(), response.status))
                   if urlsplit(response.url).path.endswith(TIMETABLE_API) and response.request.method == "GET" else None)
            tab.goto(TIMETABLE_URL, wait_until="domcontentloaded", timeout=30000)
            if urlsplit(tab.url).hostname == "login.microsoftonline.com":
                return {"status": "authentication_required"}
            try:
                tab.wait_for_selector(TIMETABLE_READY, state="attached", timeout=20000)
            except Exception:
                raise PortalMismatch("Không thấy bảng “Thời khoá biểu” trên QLĐT; app dừng lại, không đọc gì.") from None
            missing = self._wait_timetable(tab, answers)
            if missing:
                return {"status": missing}
            tab.wait_for_timeout(500)  # the rows of a table that is still filling in
            got = tab.evaluate(TIMETABLE_SCRIPT) or {}
        finally:
            try:
                tab.close()
            except Exception:
                pass
        return {"status": "finished", "headers": got.get("headers") or [], "rows": got.get("rows") or [],
                "paged": bool(got.get("paged"))}

    @staticmethod
    def _wait_timetable(tab, answers):
        """None once the table can be read: it has a row, or its API answered and no row followed. Else why not."""
        deadline = time.monotonic() + TIMETABLE_WAIT
        while not tab.locator(TIMETABLE_ROW).count():
            now = time.monotonic()
            if answers and now - answers[-1][0] >= TIMETABLE_SETTLE:
                code = answers[-1][1]
                return None if code == 200 else "authentication_required" if code in (401, 403) else "unavailable"
            if now >= deadline:
                return "timeout"
            tab.wait_for_timeout(250)
        return None

    def _prepare(self, codes, operation="register", term=None):
        """Tick (or mark for cancellation) the classes and open the final confirmation dialog.

        The final "Xác nhận" sends every class waiting in "Bước 2", so the dialog is opened only when exactly the
        classes of this draft are waiting; leftovers are cleared with "Hủy thay đổi" first, or the run stops."""
        page = self._browser_page()
        if not self._signed_in(page):
            return {"status": "authentication_required"}
        current = self._registration(page)
        if term and current != term:
            return {"status": "wrong_term", "term": current}
        self._tab(page, STEP2)
        self._wait_rows(page)
        if self._strays(page, set(codes), operation):
            undone = self._undo(page)
            self._tab(page, STEP2)
            self._wait_rows(page)
            strays = self._strays(page, set(codes), operation)
            if strays:
                return {"status": "stray_pending", "codes": strays, "undone": undone}
        before = self._results(page, codes)
        if operation == "cancel":
            for code in codes:
                if code not in before:  # the row may still be loading: wait before calling it "not registered"
                    try:
                        self._row(page, code).first.wait_for(state="visible", timeout=self.timeout_ms)
                    except Exception:
                        continue
            before = self._results(page, codes)
        try:
            return self._tick_and_open(page, codes, operation, before)
        except PortalMismatch:
            self._undo(page)
            raise

    def _wait_rows(self, page):
        """Give the "Bước 2" table time to load its rows (a student with no class has none, so this may time out)."""
        rows = page.get_by_role("row").filter(has=page.get_by_role("cell")).filter(visible=True)
        try:
            rows.first.wait_for(state="visible", timeout=self.timeout_ms)
        except Exception:
            pass

    def _tick_and_open(self, page, codes, operation, before):
        skipped = []
        if operation == "register":
            todo = [code for code in codes if before.get(code) != "registered"]
            if not todo:
                return {"status": "finished", "results": [{"code": code, "status": "already_registered"} for code in codes]}
            # A class that cannot be ticked (not found, full, or refused by the portal with a notice) is skipped and
            # the others go on (skill_specs REG-08); the student sees the skipped ones before ticking reCAPTCHA.
            # A notice comes after the box is ticked, so every tick is cleared with "Hủy thay đổi" and the round
            # starts again without that class. Only notices that appear after a tick count, in case the portal
            # keeps old ones on screen.
            while True:
                restart = False
                self._tab(page, STEP1)
                for code in todo:
                    if any(entry["code"] == code for entry in skipped):
                        continue
                    search = self._one(page.get_by_placeholder(SEARCH), f"ô tìm “{SEARCH}”")
                    search.fill(code)
                    search.press("Enter")
                    row = self._row(page, code)
                    try:
                        row.first.wait_for(state="visible", timeout=self.timeout_ms)
                    except Exception:
                        skipped.append({"code": code, "status": "not_found"})
                        continue
                    box = self._one(self._one(row, f"dòng lớp {code}").get_by_role("checkbox"), f"ô chọn của lớp {code}")
                    if box.is_checked():
                        continue
                    if not box.is_enabled():
                        skipped.append({"code": code, "status": "unavailable"})  # full, or not open to this student
                        continue
                    shown = self._notices(page)
                    box.check()
                    page.wait_for_timeout(700)
                    notices = self._notices(page)
                    for old in shown:
                        if old in notices:
                            notices.remove(old)
                    if notices:
                        skipped.append({"code": code, "status": "portal_warning", "messages": notices})
                        if not self._undo(page):
                            # The ticks cannot be cleared, so this class would be sent too: stop as before.
                            return {"status": "portal_warning", "code": code, "messages": notices, "undone": False,
                                    "skipped": skipped}
                        restart = True
                        break
                if not restart:
                    break
            todo = [code for code in todo if not any(entry["code"] == code for entry in skipped)]
            if not todo:
                first = skipped[0]
                return self._stop(page, {**first, "skipped": skipped})
            self._tab(page, STEP2)
            for code in todo:
                self._one(self._row(page, code), f"lớp {code} ở {STEP2}")
        else:
            unknown = [code for code in codes if before.get(code) == "unknown"]
            if unknown:
                raise PortalMismatch(f"Không đọc được trạng thái lớp {', '.join(unknown)} ở {STEP2}; app dừng lại, chưa gửi gì.")
            todo = [code for code in codes if before.get(code) in {"registered", "full", "cancel_pending"}]
            if not todo:
                return {"status": "finished", "results": [{"code": code, "status": "not_registered"} for code in codes]}
            for code in todo:
                if before.get(code) == "cancel_pending":
                    continue
                row = self._row(page, code)
                self._one(row.get_by_text(CANCEL, exact=True), f"nút “{CANCEL}” của lớp {code}").click()
                if "Yêu cầu hủy" not in row.inner_text():
                    raise PortalMismatch(f"Lớp {code} chưa chuyển sang “Yêu cầu hủy”.")
        strays = self._strays(page, set(todo), operation)
        if strays:
            return self._stop(page, {"status": "stray_pending", "codes": strays})
        self._still_on_portal(page, f"nút “{CONFIRM}”")
        self._one(page.get_by_role("button", name=CONFIRM), f"nút “{CONFIRM}”").click()
        review = page.get_by_role("dialog").get_by_role("button", name=CONFIRM)
        try:
            review.first.wait_for(state="visible", timeout=self.timeout_ms)
        except Exception:
            raise PortalMismatch("Không thấy cửa sổ xem lại đăng ký.") from None
        self._still_on_portal(page, f"nút “{CONFIRM}” trong cửa sổ xem lại")
        self._one(review, f"nút “{CONFIRM}” trong cửa sổ xem lại").click()
        final = page.get_by_role("dialog").get_by_role("button", name=FINAL, exact=True)
        try:
            final.first.wait_for(state="visible", timeout=self.timeout_ms)
        except Exception:
            raise PortalMismatch("Không thấy cửa sổ “Bạn chắc chắn muốn đăng ký?”.") from None
        return {"status": "captcha_required", "codes": todo, "skipped": skipped}

    def _read_back(self, page, codes, operation):
        """Results of "Bước 2" when the final dialog is gone: the student may have pressed "Xác nhận" themselves."""
        step2 = page.get_by_text(STEP2, exact=True).filter(visible=True)
        if step2.count() == 1:
            step2.click()
        self._wait_rows(page)
        found = self._results(page, codes)
        table_shown = page.get_by_role("columnheader", name=RESULT_COLUMN, exact=True).filter(visible=True).count() > 0
        if operation == "register":
            if any(found.get(code) in {"registered", "full"} for code in codes):
                return [{"code": code, "status": found.get(code) or "unknown"} for code in codes]
        elif table_shown and all(code not in found for code in codes):
            return [{"code": code, "status": "not_registered"} for code in codes]
        return None

    def _submit(self, codes, operation="register"):
        """After the student ticked reCAPTCHA: press "Xác nhận" and read "KQ đăng ký"."""
        page = self._browser_page()
        final = page.get_by_role("dialog").get_by_role("button", name=FINAL, exact=True)
        if final.count() != 1:
            results = self._read_back(page, codes, operation)
            if results is not None:
                return {"status": "finished", "results": results}
            self._undo(page)  # nothing was sent: clear the ticks so they cannot ride along with a later draft
            return {"status": "confirmation_closed"}
        tokens = page.locator('textarea[name="g-recaptcha-response"]').evaluate_all("nodes => nodes.map(node => node.value)")
        if not any(tokens):
            return {"status": "captcha_required", "codes": codes}
        self._still_on_portal(page, f"nút “{FINAL}”")
        final.click()
        try:
            page.get_by_text(SUBMITTED).first.wait_for(state="visible", timeout=15000)
            submitted = True
        except Exception:
            submitted = False  # the result column below still counts for registrations
        page.wait_for_timeout(500)
        step2 = page.get_by_text(STEP2, exact=True).filter(visible=True)
        if step2.count() == 1:
            step2.click()
        found = self._results(page, codes)
        # A cancelled class disappears from "KQ đăng ký". A missing row only proves the cancellation when the
        # portal confirmed the submission and the result table is actually on screen; otherwise it is unknown.
        table_shown = page.get_by_role("columnheader", name=RESULT_COLUMN, exact=True).filter(visible=True).count() > 0
        results = []
        for code in codes:
            status = found.get(code)
            if operation == "cancel":
                if status is None:
                    status = "cancelled" if submitted and table_shown else "unknown"
                elif status != "cancel_pending":
                    status = "unknown"
            results.append({"code": code, "status": status or "unknown"})
        return {"status": "finished", "results": results}

    def close(self):
        if self.context is None and self.playwright is None:
            return

        def shutdown():
            if self.context:
                self.context.close()
            if self.playwright:
                self.playwright.stop()
        self.executor.submit(shutdown).result(timeout=15)
        self.executor.shutdown(wait=False)
        self.context = self.playwright = self.page = self.sis_tab = None
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qldt-portal")


portal = QldtPortal()
