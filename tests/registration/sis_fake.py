"""A pure-Python stand-in for the Playwright tab of ctt-sis "Đăng ký học phần" (CoursesRegister.aspx), modelled on the
owner's screenshot of 2026-12-15. Only the calls app/skill_runtime/academic_registration/sis_courses.py makes are
implemented: ``evaluate`` answers ``TABLE_SCRIPT`` and ``MARK_SCRIPT`` (marking what it finds, as the page script
does), and ``locator('[data-bk-mark="…"]')`` acts on the marked element. As on the real page, "Gửi đăng ký" sends the
WHOLE table; ``submissions`` records each press.
"""
from __future__ import annotations

from app.skill_runtime.academic_registration.sis_courses import MARK_SCRIPT, TABLE_SCRIPT

URL = "https://ctt-sis.hust.edu.vn/Students/CoursesRegister.aspx"
LOGIN = "https://ctt-sis.hust.edu.vn/Account/Login.aspx"


class Dialog:
    def __init__(self, message):
        self.message, self.accepted = message, False

    def accept(self):
        self.accepted = True


class Marked:
    def __init__(self, tab, mark):
        self.tab, self.mark = tab, mark

    def element(self):
        return self.tab.marks[self.mark]

    def fill(self, value):
        assert self.element()["kind"] == "field"
        self.tab.field = value

    def click(self):
        element = self.element()
        if element["kind"] == "box":
            self.tab.ticked ^= {element["code"]}
        else:
            self.tab._press(element["label"])


class Text:
    def __init__(self, found):
        self.found = found

    @property
    def first(self):
        return self

    def count(self):
        return 1 if self.found else 0

    def wait_for(self, state="visible", timeout=None):
        if not self.found:
            raise TimeoutError("wait_for timed out")

    def inner_text(self):
        return self.found


class FakeSisTab:
    def __init__(self, term="20262", rows=(), open_=True, signed_in=True, refuse=None, buttons=1, sign_in_after=None):
        self.url = URL if signed_in else LOGIN
        self.term, self.open, self.signed_in = term, open_, signed_in
        self.rows = [dict(row) for row in rows]  # the table as the server has it
        self.ticked, self.field = set(), ""
        self.refuse = refuse or {}  # code → the alert the page shows instead of adding it
        self.buttons = buttons  # how many visible "Đăng ký" buttons the page shows
        self.sign_in_after = sign_in_after  # the student is signed in after this many looks at the tab
        self.looks = 0
        self.notice = "" if open_ else f"không phải thời điểm đăng ký môn học của học kỳ {term}"
        self.handlers, self.dialogs, self.submissions, self.clicks = [], [], [], []
        self.marks = {}
        self.closed = self.front = False

    # --- tab API --------------------------------------------------------------------------
    def is_closed(self):
        return self.closed

    def close(self):
        self.closed = True

    def set_default_timeout(self, _):
        pass

    def bring_to_front(self):
        self.front = True

    def goto(self, url, **_):
        self.url = url if self.signed_in else LOGIN

    def wait_for_timeout(self, _):
        self.looks += 1
        if self.sign_in_after is not None and self.looks >= self.sign_in_after and not self.signed_in:
            self.signed_in = True
            self.url = "https://ctt-sis.hust.edu.vn/"  # the site's home page after the sign-in

    def once(self, event, handler):
        assert event == "dialog"
        self.handlers.append(handler)

    def evaluate(self, script, arg=None):
        if script == TABLE_SCRIPT:
            return {"rows": [dict(row) for row in self.rows]}
        assert script == MARK_SCRIPT
        return self._mark(arg)

    def locator(self, selector):
        if selector == "body":
            return Text(self.body())
        if selector == 'input[type="password"]:visible':
            return Text("") if self.signed_in else Text("x")
        if selector.startswith("[data-bk-mark="):
            return Marked(self, selector.split('"')[1])
        raise NotImplementedError(selector)

    def get_by_text(self, text, exact=False):
        return Text(self.body() if text in self.body() else "")

    # --- the page -------------------------------------------------------------------------
    def _mark(self, arg):
        kind, mark = arg["kind"], arg["mark"]
        self.marks.pop(mark, None)
        found = []
        if kind == "field":
            found = [{"kind": "field"}]
        elif kind == "button":
            labels = [label for label in ("Đăng ký", "Gửi đăng ký", "Xóa các HP chọn") if label in arg["labels"]]
            count = self.buttons if labels == ["Đăng ký"] else 1
            if arg.get("after_field") and count > 1:
                count = 1  # the page script keeps the "Đăng ký" right after the text box
            found = [{"kind": "button", "label": label} for label in labels for _ in range(count)]
        elif kind == "box":
            found = [{"kind": "box", "code": arg["code"]}] if any(row["code"] == arg["code"] for row in self.rows) else []
        if len(found) == 1:
            self.marks[mark] = found[0]
        return [{"disabled": not self.open, "checked": element.get("code") in self.ticked} for element in found]

    def body(self):
        lines = ["ĐĂNG KÝ HỌC PHẦN", f"Học kỳ: {self.term} Học chương trình: Khoa học Máy tính 2022", "Mã HP đăng ký:"]
        if self.notice:
            lines.append(self.notice)
        lines.append(f"Bảng đăng ký học phần kỳ {self.term} của sinh viên 20225098")
        lines.append("Mã HP\tTên lớp\tNgày đăng ký\tTT đăng ký\tSố TC")
        lines += ["\t".join((row["code"], row["name"], row["date"], row["status"], row["credits"])) for row in self.rows]
        if not self.rows:
            lines.append("Sinh viên chưa đăng ký HP nào trong kỳ này")
        lines.append(f"Tổng số TC đăng ký={sum(int(row['credits'] or 0) for row in self.rows)}")
        return "\n".join(lines)

    def _press(self, label):
        self.clicks.append(label)
        {"Đăng ký": self._add, "Gửi đăng ký": self._send, "Xóa các HP chọn": self._delete}[label]()

    def _dialog(self, message):
        dialog = Dialog(message)
        self.dialogs.append(dialog)
        if self.handlers:
            self.handlers.pop(0)(dialog)

    def _add(self):
        code = self.field.strip().upper()
        if code in self.refuse:
            self._dialog(self.refuse[code])
            return
        self.rows.append({"code": code, "name": f"Lớp {code}", "date": "15/12/2026", "status": "Chưa gửi", "credits": "3"})
        self.notice = f"Đã thêm học phần {code}"

    def _delete(self):
        self._dialog("Bạn có chắc muốn xóa các học phần đã chọn?")
        if self.dialogs[-1].accepted:
            self.rows = [row for row in self.rows if row["code"] not in self.ticked]
            self.ticked.clear()
            self.notice = "Đã xóa các học phần chọn"

    def _send(self):
        self.submissions.append([row["code"] for row in self.rows])
        for row in self.rows:
            row["status"] = "Đăng ký thành công"
        self.notice = "Gửi đăng ký thành công"


class Browser:
    """``_browser_page()`` of the portal: only its context's ``new_page`` is used."""
    def __init__(self, tab):
        self.context = self
        self.tab = tab

    def new_page(self):
        return self.tab
