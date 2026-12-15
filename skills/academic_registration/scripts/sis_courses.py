"""Drive "Đăng ký học phần" on the older SIS site ctt-sis.hust.edu.vn (``COURSES_URL``), in a tab of the QLĐT window
(``QldtPortal`` inherits ``SisCoursesMixin``, so ``run("sis_courses", …)`` goes through its lock and timeout).

The page (owner's screenshot, 2026-12-15): a "Học kỳ" drop-down, the text box "Mã HP đăng ký:" with the button
"Đăng ký" (adds one course to the table), a red notice line (out of the registration period it reads "không phải thời
điểm đăng ký môn học của học kỳ 20262" and the buttons are disabled), the table "Bảng đăng ký học phần kỳ 20262 của
sinh viên …" (Mã HP, Tên lớp, Ngày đăng ký, TT đăng ký, Số TC, a check box per row), "Tổng số TC đăng ký=…", and the
buttons "Xóa các HP chọn" and "Gửi đăng ký".

"Gửi đăng ký" sends the whole table, not only the courses of this run. So before anything is typed or clicked the
table is read: when, after the change, it would hold a course that is neither in the draft nor in ``allowed`` (the
table the student already saw and confirmed), the run stops with "table_review" and the rows, and nothing on the page
has changed. The page's drop-down is never changed: a term other than the draft's is "wrong_term". The texts of
"TT đăng ký" and the page's notices are returned as the portal wrote them, never mapped to a meaning the app does not
know.

Elements are found by their visible texts, never by CSS selectors from a model: ``MARK_SCRIPT`` looks in the page for
the button whose text (or ``value``) is the label, whatever it is drawn with (``<input type=submit>``, ``<button>``, or
the ``<div>``/``<span>`` of a DevExpress button, which has no accessible role), the text box after "Mã HP đăng ký" and
a row's check box, marks it with ``data-bk-mark``, and Playwright clicks the marked element. One that is not found
exactly once stops the run, with the number found.

The site's sign-in is the student's: with ``wait_for_sign_in`` (seconds) the tab is brought forward and the run goes
on by itself once the student is past it (owner, 2026-12-15: no 'tiếp tục' needed); when the wait ends first the
window stays open and the result is "authentication_required". Every other end closes the window (``_sis_done``),
unless a class registration is waiting in it (``holding``).
"""
from __future__ import annotations

import re
import time
import unicodedata
from urllib.parse import urlsplit

COURSES_URL = "https://ctt-sis.hust.edu.vn/Students/CoursesRegister.aspx"
FIELD_LABEL = "Mã HP đăng ký"
TERM = re.compile(r"Bảng đăng ký học phần kỳ\s*(\d{5})")
CLOSED = re.compile(r"không phải thời điểm đăng ký", re.I)
ADD, SEND, DELETE = ("Đăng ký",), ("Gửi đăng ký",), ("Xóa các HP chọn", "Xoá các HP chọn")
MARK = "data-bk-mark"
# The rows under the header row that has the cells "Mã HP" and "TT đăng ký", by the header's own column titles. A grid
# may draw its header in a table of its own, so the data rows are the later rows with as many cells as the header.
# The empty-table row ("Sinh viên chưa đăng ký HP nào…") and the total row have no course code.
TABLE_SCRIPT = """() => {
    const clean = el => (el.innerText || '').normalize('NFC').replace(/\\s+/g, ' ').trim();
    const CODE_RE = /^[A-Z]{1,4}\\d{3,4}[A-Z]?$/;
    const all = [...document.querySelectorAll('tr')];
    const header = all.find(tr => {
        const cells = [...tr.cells].map(clean);
        return cells.includes('Mã HP') && cells.includes('TT đăng ký');
    });
    if (!header) return {error: 'NO_TABLE', rows: []};
    const titles = [...header.cells].map(clean);
    const at = name => titles.indexOf(name);
    const rows = [], seen = new Set();
    for (const row of all.slice(all.indexOf(header) + 1)) {
        if (row.cells.length !== titles.length) continue;
        const values = [...row.cells].map(clean);
        const code = values[at('Mã HP')] || '';
        if (!CODE_RE.test(code) || seen.has(code)) continue;
        seen.add(code);
        rows.push({code, name: values[at('Tên lớp')] || '', date: values[at('Ngày đăng ký')] || '',
                   status: values[at('TT đăng ký')] || '', credits: values[at('Số TC')] || ''});
    }
    return {rows};
}"""
# arg = {kind: "button" | "field" | "box", labels: [...], code, after_field, mark}. Marks what it finds with
# data-bk-mark=<mark> (earlier marks of that name are cleared) and describes each: disabled, checked.
MARK_SCRIPT = """(arg) => {
    const norm = s => (s || '').normalize('NFC').replace(/\\s+/g, ' ').trim();
    const shown = el => {  // as Playwright clicks it: a box of real size, not hidden
        const box = el.getBoundingClientRect();
        return box.width > 0 && box.height > 0 && getComputedStyle(el).visibility !== 'hidden';
    };
    const disabled = el => !!(el.disabled || el.closest('[aria-disabled="true"], [disabled], [class*="Disabled"], [class*="disabled"]'));
    const checked = el => {
        if (el.matches('input')) return el.checked;
        if (el.getAttribute('aria-checked')) return el.getAttribute('aria-checked') === 'true';
        const cls = String(el.className || '');
        return /unchecked/i.test(cls) ? false : /checked/i.test(cls);
    };
    const innermost = list => list.filter(el => !list.some(other => other !== el && el.contains(other)));
    const field = () => {
        const label = [...document.querySelectorAll('body *')].find(el => shown(el)
            && [...el.childNodes].some(n => n.nodeType === 3 && norm(n.textContent).includes(arg.label)));
        if (!label) return [];
        const input = [...document.querySelectorAll('input')].find(i => shown(i) && (!i.type || i.type === 'text')
            && (label.compareDocumentPosition(i) & Node.DOCUMENT_POSITION_FOLLOWING));
        return input ? [input] : [];
    };
    document.querySelectorAll('[' + arg.attr + '="' + arg.mark + '"]').forEach(el => el.removeAttribute(arg.attr));
    let found = [];
    if (arg.kind === 'field') {
        found = field();
    } else if (arg.kind === 'button') {
        const text = el => norm(el.matches('input') ? el.value : el.innerText);
        found = innermost([...document.querySelectorAll('input[type=submit], input[type=button], button, a, [role=button], div, span, td')]
            .filter(el => shown(el) && arg.labels.includes(text(el))));
        if (arg.after_field && found.length > 1) {
            const input = field()[0];
            const next = input && found.find(el => input.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
            if (next) found = [next];
        }
    } else if (arg.kind === 'box') {
        const rows = innermost([...document.querySelectorAll('tr')].filter(tr => shown(tr)
            && [...tr.cells].some(td => norm(td.innerText) === arg.code)));
        const boxes = rows.length === 1 ? [...rows[0].querySelectorAll('input[type=checkbox], [role=checkbox]')].filter(shown) : [];
        found = boxes.length ? boxes : rows.length === 1
            ? innermost([...rows[0].querySelectorAll('[class*="heck"]')].filter(shown)) : [];
    }
    found.forEach(el => el.setAttribute(arg.attr, arg.mark));
    return found.map(el => ({disabled: disabled(el), checked: checked(el)}));
}"""
SETTLE_SECONDS = 10  # a click posts the page back (whole page or an update panel): wait until its text is still
SITE = "trang Đăng ký học phần của ctt-sis"


class SisMismatch(Exception):
    """The page does not look like the screenshot at a step; nothing further is clicked."""


class SisCoursesMixin:
    """``QldtPortal``'s operation on ctt-sis "Đăng ký học phần"; ``_browser_page``, ``_drop_browser``, ``holding``,
    ``timeout_ms``, ``_sis_state`` and ``_sis_goto`` come from it and ``SisPagesMixin``."""

    sis_tab = None

    # --- the page ---------------------------------------------------------------------------
    def _sis_course_tab(self):
        """The tab kept for this page (the student may be signing in there), or a new one."""
        tab = self.sis_tab
        try:
            if tab is not None and not tab.is_closed():
                return tab
        except Exception:
            pass
        tab = self._browser_page().context.new_page()
        tab.set_default_timeout(self.timeout_ms)
        self.sis_tab = tab
        return tab

    def _sis_done(self):
        """The run is over: close the tab, and the whole window unless a class registration waits in it."""
        tab, self.sis_tab = self.sis_tab, None
        try:
            if tab is not None:
                tab.close()
        except Exception:
            pass
        if not getattr(self, "holding", False):
            self._drop_browser()

    @staticmethod
    def _sis_text(tab):
        # Portal texts may be decomposed Unicode; compare in NFC.
        return unicodedata.normalize("NFC", tab.locator("body").inner_text())

    def _sis_rows(self, tab):
        got = tab.evaluate(TABLE_SCRIPT) or {}
        if got.get("error"):
            raise SisMismatch(f"Không thấy bảng “Bảng đăng ký học phần” trên {SITE}")
        return [{key: unicodedata.normalize("NFC", str(row.get(key) or "")) for key in ("code", "name", "date", "status", "credits")}
                for row in got.get("rows") or []]

    def _sis_mark(self, tab, what, mark, **arg):
        """The one element ``MARK_SCRIPT`` finds, as (locator, its description)."""
        found = tab.evaluate(MARK_SCRIPT, {"attr": MARK, "mark": mark, "labels": [], "label": FIELD_LABEL, **arg}) or []
        if len(found) != 1:
            raise SisMismatch(f"Không thấy đúng một {what} trên {SITE} (thấy {len(found)})")
        return tab.locator(f'[{MARK}="{mark}"]'), found[0]

    def _sis_button(self, tab, labels, after_field=False):
        what = f"nút “{labels[0]}”"
        button, info = self._sis_mark(tab, what, "button", kind="button", labels=list(labels), after_field=after_field)
        if info.get("disabled"):
            raise SisMismatch(f"{what[0].upper()}{what[1:]} đang bị khóa trên {SITE} (có thể chưa tới đợt đăng ký)")
        return button, what

    @staticmethod
    def _sis_here(tab, what):
        """Right before a click that changes the table: the tab must still be the page itself."""
        here, want = urlsplit(tab.url), urlsplit(COURSES_URL)
        if (here.hostname or "").lower() != want.hostname or here.path.lower() != want.path.lower():
            raise SisMismatch(f"Trang đang mở không còn là {SITE} ({here.hostname or tab.url}) ngay trước {what}")

    def _sis_click(self, tab, button, what, dialogs):
        """Click and wait for the post-back: (page text before, page text after). A dialog the click opens (a confirm
        or an alert) is accepted, since the student approved this step, and its text is kept: Playwright would
        otherwise dismiss it, which cancels."""
        def answer(dialog):
            dialogs.append(unicodedata.normalize("NFC", dialog.message or "").strip())
            try:
                dialog.accept()
            except Exception:
                pass
        before = self._sis_text(tab)
        self._sis_here(tab, what)
        tab.once("dialog", answer)
        button.click()
        return before, self._sis_settle(tab, before)

    def _sis_settle(self, tab, before):
        """The page's text once it has changed from ``before`` and stayed the same for one look (or after
        ``SETTLE_SECONDS``, when a click changes nothing on screen)."""
        deadline = time.monotonic() + SETTLE_SECONDS
        last = None
        while time.monotonic() < deadline:
            tab.wait_for_timeout(500)
            try:
                text = self._sis_text(tab)
            except Exception:  # between two pages of a whole-page post-back: look again
                continue
            if text != before and text == last:
                return text
            last = text
        return last if last is not None else before

    @staticmethod
    def _sis_notices(before, after, codes):
        """Lines that appeared with the click, without the table's own rows (those name a course code)."""
        old = set(before.splitlines())
        lines = []
        for line in after.splitlines():
            line = line.strip()
            if line and line not in old and not any(code in line for code in codes) and line not in lines:
                lines.append(line[:300])
        return lines[:5]

    # --- the operation ----------------------------------------------------------------------
    def _sis_open(self, wait_for_sign_in=0, should_stop=None):
        """(tab, None) on the page past the sign-in, or (None, result): "authentication_required" when the wait
        ends first, "stopped" when Dừng ends it. Nothing is typed or clicked while waiting."""
        tab = self._sis_course_tab()
        self._sis_goto(tab, COURSES_URL)
        if self._sis_state(tab, COURSES_URL) == "site":  # past the sign-in, on the site's home page: open it again
            self._sis_goto(tab, COURSES_URL)
        if self._sis_state(tab, COURSES_URL) != "page":
            try:
                tab.bring_to_front()
            except Exception:
                pass
            deadline = time.monotonic() + wait_for_sign_in
            while (state := self._sis_state(tab, COURSES_URL)) != "page":
                if should_stop is not None and should_stop():
                    return None, {"status": "stopped"}
                if time.monotonic() >= deadline:
                    return None, {"status": "authentication_required"}
                if state == "site":
                    self._sis_goto(tab, COURSES_URL)
                try:
                    tab.wait_for_timeout(2000)
                except Exception:  # the tab is between pages: look again
                    time.sleep(2)
        try:
            tab.get_by_text(FIELD_LABEL).first.wait_for(state="visible", timeout=20000)
        except Exception:
            raise SisMismatch(f"Không thấy ô “{FIELD_LABEL}” trên {SITE}") from None
        return tab, None

    def _sis_courses(self, codes, operation="register", term=None, allowed=(), wait_for_sign_in=0, should_stop=None):
        """Add (``register``) or remove (``cancel``) the courses ``codes`` in the table of "Đăng ký học phần", then
        press "Gửi đăng ký" and read the table again. Results per code, the portal's notices and the table."""
        try:
            tab, stopped = self._sis_open(wait_for_sign_in, should_stop)
            if stopped:
                if stopped["status"] == "stopped":
                    self._sis_done()
                return stopped
            result = self._sis_change(tab, list(codes), operation, term, set(allowed))
        except SisMismatch as exc:
            result = {"status": "mismatch", "message": f"{exc}; app dừng lại.", "touched": getattr(exc, "touched", [])}
        except Exception:
            self._sis_done()
            raise
        self._sis_done()
        return result

    def _sis_change(self, tab, codes, operation, term, allowed):
        text = self._sis_text(tab)
        shown = TERM.search(text)
        if not shown:
            raise SisMismatch(f"Không thấy dòng “Bảng đăng ký học phần kỳ …” trên {SITE}")
        shown_term = shown[1]
        closed = next((line.strip() for line in text.splitlines() if CLOSED.search(line)), None)
        if closed:
            return {"status": "closed", "term": shown_term, "message": closed}
        if term and shown_term != str(term):
            return {"status": "wrong_term", "term": shown_term}
        rows = self._sis_rows(tab)
        present = [row["code"] for row in rows]
        if operation == "cancel":
            todo = [code for code in codes if code in present]
            after = set(present) - set(todo)
        else:
            todo = [code for code in codes if code not in present]
            after = set(present) | set(todo)
        if not todo:
            label = "not_in_table" if operation == "cancel" else "already_in_table"
            return {"status": "finished", "sent": False, "term": shown_term, "rows": rows,
                    "results": [{"code": code, "status": label, "portal_status": self._status_of(rows, code)} for code in codes]}
        others = sorted(after - set(codes) - allowed)
        if others:
            # "Gửi đăng ký" would send these too: the student sees the table first; nothing was typed or clicked.
            return {"status": "table_review", "term": shown_term, "rows": rows, "codes": others}
        touched, notices, dialogs = [], [], []
        try:
            if operation == "cancel":
                self._sis_remove(tab, todo, present, touched, notices, dialogs)
            else:
                self._sis_add(tab, todo, present, touched, notices, dialogs)
            rows = self._sis_rows(tab)
            now = {row["code"] for row in rows}
            changed = [code for code in todo if (code not in now) == (operation == "cancel")]
            strays = sorted(now - set(codes) - allowed)
            if strays:
                # Another course appeared in the table meanwhile: "Gửi đăng ký" is not pressed.
                raise SisMismatch("Bảng đăng ký có học phần ngoài bản nháp (" + ", ".join(strays) + ") nên app không bấm “Gửi đăng ký”")
            if not changed:
                return {"status": "finished", "sent": False, "term": shown_term, "rows": rows, "notices": notices + dialogs,
                        "results": self._sis_results(codes, todo, rows, operation, sent=False)}
            send, what = self._sis_button(tab, SEND)
            before, after_text = self._sis_click(tab, send, what, dialogs)
            touched.append(SEND[0])
            notices += self._sis_notices(before, after_text, codes + present)
            rows = self._sis_rows(tab)
        except SisMismatch as exc:
            exc.touched = touched
            raise
        except Exception as exc:
            # A Playwright error mid-way (the page navigated, an element went away): say what was already done.
            # Only the error's type is kept, never its text.
            stop = SisMismatch(f"Lỗi khi thao tác trên {SITE} ({type(exc).__name__})")
            stop.touched = touched
            raise stop from None
        return {"status": "finished", "sent": True, "term": shown_term, "rows": rows, "notices": notices + dialogs,
                "results": self._sis_results(codes, todo, rows, operation, sent=True)}

    def _sis_add(self, tab, todo, present, touched, notices, dialogs):
        for code in todo:
            field, _ = self._sis_mark(tab, f"ô “{FIELD_LABEL}”", "field", kind="field")
            field.fill(code)
            add, what = self._sis_button(tab, ADD, after_field=True)
            before, after = self._sis_click(tab, add, what, dialogs)
            touched.append(code)
            notices += self._sis_notices(before, after, [*todo, *present])

    def _sis_remove(self, tab, todo, present, touched, notices, dialogs):
        for code in todo:
            box, info = self._sis_mark(tab, f"ô chọn của {code} trong bảng", "box", kind="box", code=code)
            if not info.get("checked"):
                box.click()
                if not self._sis_mark(tab, f"ô chọn của {code} trong bảng", "box", kind="box", code=code)[1].get("checked"):
                    raise SisMismatch(f"Ô chọn của {code} không chuyển sang đã tích")
        delete, what = self._sis_button(tab, DELETE)
        before, after = self._sis_click(tab, delete, what, dialogs)
        touched.extend(todo)
        notices += self._sis_notices(before, after, present)

    @staticmethod
    def _status_of(rows, code):
        return next((row["status"] for row in rows if row["code"] == code), "")

    def _sis_results(self, codes, todo, rows, operation, sent):
        now = {row["code"] for row in rows}
        results = []
        for code in codes:
            if code not in todo:
                status = "not_in_table" if operation == "cancel" else "already_in_table"
            elif operation == "cancel":
                status = "still_in_table" if code in now else ("removed" if sent else "removed_not_sent")
            else:
                status = ("in_table" if sent else "added_not_sent") if code in now else "not_added"
            results.append({"code": code, "status": status, "portal_status": self._status_of(rows, code)})
        return results
