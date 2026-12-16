"""Read-only pages of the older SIS site ctt-sis.hust.edu.vn, in a tab of the QLĐT window (``QldtPortal`` inherits
``SisPagesMixin``, so ``run("course_marks")`` / ``run("program")`` go through its lock, timeout and window closing).

- ``_course_marks`` (/tiendo điểm): the marks per course and attempt, retakes included (``MARKS_URL``).
- ``_program`` (/tiendo chương trình): the courses of the student's training programme, grouped by course type, with
  the credits and letter of each course already studied (``PROGRAM_URL``).

The site has a sign-in of its own (not QLĐT's): without it the result is "authentication_required", or with
``wait_for_sign_in`` (seconds) the tab is brought forward and the page opened again each time the student is past
the sign-in. Nothing is clicked or typed; the tab is closed afterwards. A page without the expected table is
"mismatch" and nothing is read. URLs and scripts are the owner's (2026-12-09).
"""
from __future__ import annotations

import time
from urllib.parse import urlsplit

# The longest table: rows whose first cell is a term ("20231"), the first 8 cells.
MARKS_URL = "https://ctt-sis.hust.edu.vn/Students/StudentCourseMarks.aspx"
MARKS_SCRIPT = """() => {
    const clean = el => el.innerText.replace(/\\s+/g, ' ').trim();
    const toNum = s => { const n = Number(s); return s !== '' && Number.isFinite(n) ? n : null; };
    const table = [...document.querySelectorAll('table')].sort((a, b) => b.rows.length - a.rows.length)[0];
    if (!table) return {error: 'NO_TABLE', count: 0, records: []};
    const records = [];
    for (const row of table.rows) {
        const cells = [...row.cells].slice(0, 8).map(clean);
        if (!/^\\d{5}$/.test(cells[0] || '')) continue;
        const [semester, code, name, credits, classId, qt, exam, letter] = cells;
        records.push({semester, code, name, credits: toNum(credits), class_id: classId || null,
                      score_process: toNum(qt), score_exam: toNum(exam), letter: letter || null});
    }
    return {count: records.length, records};
}"""
# The table whose header row has a cell "Mã HP"; group rows "Mã loại HP: 7 (Count=1, Tổng TC: 6, Tổng đạt: )" and
# "Loại HP: Đồ án/Khóa luận Tốt nghiệp (Count=…)" set the group of the course rows under them. Beyond the owner's
# script: "Điểm số" and "Viện/Khoa" get keys, the group rows' own text is returned (``groups``, their counts and
# credits), and "Bắt buộc" is also read from the check box image of the grid when it has no <input>.
PROGRAM_URL = "https://ctt-sis.hust.edu.vn/Students/StudentProgram.aspx"
PROGRAM_SCRIPT = """() => {
    const clean = el => el.innerText.replace(/\\s+/g, ' ').trim();
    const KEY = {'Mã HP': 'code', 'Tên HP': 'name', 'Kỳ học': 'term', 'Bắt buộc': 'required',
                 'TC ĐT': 'credits_program', 'TC học': 'credits_taken', 'Mã HP học': 'replaces_code',
                 'Ghi chú loại HP': 'note', 'Điểm chữ': 'letter', 'Điểm số': 'score', 'Viện/Khoa': 'faculty'};
    const CODE_RE = /^[A-Z]{1,4}\\d{3,4}[A-Z]?$/;
    const headerCell = [...document.querySelectorAll('th, td')].find(c => clean(c) === 'Mã HP');
    if (!headerCell) return {error: 'NO_HEADER', count: 0, records: [], groups: []};
    const headerRow = headerCell.parentElement;
    const table = headerRow.closest('table');
    const headers = [...headerRow.cells].map(clean);
    const codeIdx = headers.indexOf('Mã HP');
    const reqIdx = headers.indexOf('Bắt buộc');
    let groupCode = null, groupName = null;
    const records = [], groups = [];
    for (const row of table.rows) {
        if (row.closest('table') !== table) continue;
        const cells = [...row.cells];
        const values = cells.map(clean);
        const groupHead = values.find(v => /^Mã loại HP:/.test(v));
        if (groupHead) {
            groupCode = groupHead.match(/^Mã loại HP:\\s*(\\S+)/)?.[1] ?? null;
            groupName = null;
            groups.push({level: 'code', code: groupCode, text: groupHead});
            continue;
        }
        const subHead = values.find(v => /^Loại HP:/.test(v));
        if (subHead) {
            groupName = subHead.replace(/^Loại HP:\\s*/, '').replace(/\\s*\\(Count=.*$/, '').trim();
            groups.push({level: 'type', code: groupCode, text: subHead});
            continue;
        }
        if (!CODE_RE.test(values[codeIdx] || '')) continue;
        const rec = {group_code: groupCode, group_name: groupName};
        headers.forEach((h, i) => { if (h) rec[KEY[h] || h] = values[i] ?? ''; });
        if (reqIdx >= 0) {
            const box = cells[reqIdx];
            const input = box?.querySelector('input[type=checkbox]');
            const classes = box ? [box, ...box.querySelectorAll('*')].map(e => String(e.className || '')).join(' ') : '';
            rec.required = input ? input.checked
                : /CheckBoxChecked/i.test(classes) ? true : /CheckBoxUnchecked/i.test(classes) ? false : null;
        }
        records.push(rec);
    }
    return {count: records.length, records, groups};
}"""


class SisPagesMixin:
    """``QldtPortal``'s read-only operations on ctt-sis; ``_browser_page`` and ``timeout_ms`` come from it."""

    @staticmethod
    def _sis_state(tab, url):
        """Where the tab is: "page" (``url`` itself), "site" (another page of ctt-sis past the sign-in), or "sign_in"
        (the Microsoft sign-in, a login page or form). A tab between two pages (the site's own redirect to the
        sign-in) cannot be asked and counts as "sign_in", never as an error."""
        try:
            here, want = urlsplit(tab.url), urlsplit(url)
            if (here.hostname or "").lower() != want.hostname or "login" in here.path.lower():
                return "sign_in"
            if tab.locator('input[type="password"]:visible').count():
                return "sign_in"
            return "page" if here.path.lower() == want.path.lower() else "site"
        except Exception:
            return "sign_in"

    @staticmethod
    def _sis_goto(tab, url):
        """Open ``url``; a navigation cut short by the site's redirect to the sign-in is not an error, a network
        error (the site cannot be reached) still is."""
        try:
            tab.goto(url, wait_until="domcontentloaded", timeout=30000)
        except Exception as exc:
            if "net::ERR_" in str(exc) and "net::ERR_ABORTED" not in str(exc):
                raise

    def _sis_read(self, url, script, missing, wait_for_sign_in=0, should_stop=None):
        """``script``'s result on ``url`` in a tab of its own, or a status dict ("authentication_required",
        "stopped", "mismatch" with ``missing`` when the page has no table or the script says so)."""
        page = self._browser_page()
        tab = page.context.new_page()
        try:
            tab.set_default_timeout(self.timeout_ms)
            self._sis_goto(tab, url)
            if self._sis_state(tab, url) != "page":
                if not wait_for_sign_in:
                    return {"status": "authentication_required"}
                try:
                    tab.bring_to_front()
                except Exception:
                    pass
                deadline = time.monotonic() + wait_for_sign_in
                while (state := self._sis_state(tab, url)) != "page":
                    if should_stop is not None and should_stop():
                        return {"status": "stopped"}
                    if time.monotonic() >= deadline:
                        return {"status": "authentication_required"}
                    if state == "site":  # past the sign-in, on another page of ctt-sis: open the page again
                        self._sis_goto(tab, url)
                    try:
                        tab.wait_for_timeout(2000)
                    except Exception:  # the tab is between pages: look again
                        time.sleep(2)
            try:
                tab.wait_for_selector("table", state="attached", timeout=20000)
            except Exception:
                return {"status": "mismatch", "message": missing}
            tab.wait_for_timeout(500)
            got = tab.evaluate(script) or {}
        finally:
            try:
                tab.close()
            except Exception:
                pass
        if got.get("error"):
            return {"status": "mismatch", "message": missing}
        return {"status": "finished", **got}

    def _course_marks(self, wait_for_sign_in=0, should_stop=None):
        """The records of ``MARKS_SCRIPT`` (app/skill_runtime/academic_progress/portal_marks.py reads them)."""
        got = self._sis_read(MARKS_URL, MARKS_SCRIPT, "Không thấy bảng điểm trên trang ctt-sis; app dừng lại, không "
                             "đọc gì.", wait_for_sign_in, should_stop)
        if got["status"] != "finished":
            return got
        return {"status": "finished", "records": got.get("records") or []}

    def _program(self, wait_for_sign_in=0, should_stop=None):
        """The records and group rows of ``PROGRAM_SCRIPT`` (app/skill_runtime/academic_progress/portal_program.py)."""
        got = self._sis_read(PROGRAM_URL, PROGRAM_SCRIPT, "Không thấy bảng chương trình đào tạo trên trang ctt-sis; "
                             "app dừng lại, không đọc gì.", wait_for_sign_in, should_stop)
        if got["status"] != "finished":
            return got
        return {"status": "finished", "records": got.get("records") or [], "groups": got.get("groups") or []}
