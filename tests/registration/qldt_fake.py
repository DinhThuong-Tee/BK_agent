"""A pure-Python stand-in for the Playwright page of QLĐT, modelled on tests/fixtures/qldt_mock.html.

No browser, no network: only the locator calls app/skill_runtime/academic_registration/qldt_portal.py makes are
implemented, so the portal flow is tested on machines without Chrome. As in the HTML mock, the final
"Xác nhận" submits EVERY class in "Đã chọn" and EVERY class in "Yêu cầu hủy", not only the classes the app
ticked in this run; ``submissions`` records what each press really sent.
"""
from __future__ import annotations

import re


class FakeTimeout(Exception):
    pass


class Node:
    def __init__(self, role=None, text="", name=None, visible=True, children=(), **attrs):
        self.role, self.text, self.visible_flag = role, text, visible
        self.name = name if name is not None else text
        self.children = list(children)
        self.attrs = attrs

    def descendants(self):
        for child in self.children:
            yield child
            yield from child.descendants()

    def full_text(self):
        parts = [self.text] if self.text else []
        parts += [child.full_text() for child in self.children if child.attrs.get("_shown", True)]
        return "\n".join(part for part in parts if part)


def _name_match(node_name, wanted, exact):
    if wanted is None:
        return True
    if exact:
        return node_name == wanted
    return wanted.casefold() in (node_name or "").casefold()


def _text_match(node, wanted, exact):
    if not node.text:
        return False
    if isinstance(wanted, re.Pattern):
        return bool(wanted.search(node.text))
    return node.text == wanted if exact else wanted.casefold() in node.text.casefold()


class Locator:
    def __init__(self, page, resolve):
        self.page, self.resolve = page, resolve

    def _nodes(self):
        return self.resolve()

    # --- composition ---
    def filter(self, visible=None, has=None):
        def resolve():
            nodes = self._nodes()
            if visible is not None:
                nodes = [n for n in nodes if self.page.is_visible(n) == visible]
            if has is not None:
                inner = {id(n) for n in has._nodes()}
                nodes = [n for n in nodes if any(id(d) in inner for d in n.descendants())]
            return nodes
        return Locator(self.page, resolve)

    @property
    def first(self):
        return Locator(self.page, lambda: self._nodes()[:1])

    def all(self):
        return [Locator(self.page, lambda node=node: [node]) for node in self._nodes()]

    def get_by_role(self, role, name=None, exact=False):
        return Locator(self.page, lambda: [d for n in self._nodes() for d in n.descendants()
                                           if d.role == role and self.page.is_visible(d) and _name_match(d.name, name, exact)])

    def get_by_text(self, text, exact=False):
        return Locator(self.page, lambda: [d for n in self._nodes() for d in n.descendants() if _text_match(d, text, exact)])

    # --- queries ---
    def count(self):
        return len(self._nodes())

    def _single(self):
        nodes = self._nodes()
        if len(nodes) != 1:
            raise RuntimeError(f"strict mode violation: {len(nodes)} elements")
        return nodes[0]

    def wait_for(self, state="visible", timeout=None):
        for _ in range(2):
            if any(self.page.is_visible(n) for n in self._nodes()):
                return
            self.page.advance(timeout or 1000)
        raise FakeTimeout("wait_for timed out")

    def inner_text(self):
        return self._single().full_text()

    def all_inner_texts(self):
        return [n.full_text() for n in self._nodes()]

    def is_checked(self):
        return bool(self._single().attrs.get("checked"))

    def is_enabled(self):
        return not self._single().attrs.get("disabled")

    def evaluate_all(self, _script):
        return [n.attrs.get("value", "") for n in self._nodes()]

    # --- actions ---
    def click(self):
        node = self._single()
        handler = node.attrs.get("on_click")
        if handler:
            handler()
        self.page.version += 1

    def check(self):
        node = self._single()
        handler = node.attrs.get("on_check")
        if handler:
            handler()
        self.page.version += 1

    def fill(self, value):
        self.page.search_value = value
        self.page.version += 1

    def press(self, key):
        if key == "Enter":
            self.page.search_results = [c for c in self.page.classes
                                        if c["code"] == self.page.search_value or c["course"] == self.page.search_value]
        self.page.version += 1


class FakeQldtPage:
    def __init__(self, term="20261", step2_delay_ms=0):
        self.url = "https://qldt.hust.edu.vn/students"
        self.term = term
        self.classes = [
            {"code": "760816", "course": "EE6868", "kind": "TN"}, {"code": "162559", "course": "EE6868", "kind": "LT+BT"},
            {"code": "162558", "course": "IT3083", "kind": "LT+BT"}, {"code": "760814", "course": "EE6868", "kind": "TN", "full": True},
            {"code": "166087", "course": "FL1134", "kind": "LT+BT"}]
        self.checked, self.cancel = set(), set()
        self.result = {"100001": "Thành công"}
        self.study_open = self.reg_open = False
        self.tab = 1
        self.review = self.final = False
        self.captcha_value = ""
        self.toasts = []
        self.search_value, self.search_results = "", []
        self.version = 0
        self.clock_ms = 0
        self.step2_delay_ms = step2_delay_ms
        self.step2_ready_at = 0
        self.submissions = []  # what each final "Xác nhận" really sent

    # --- page API used by qldt_portal ---
    def is_closed(self):
        return False

    def set_default_timeout(self, _):
        pass

    def goto(self, *_a, **_k):
        pass

    def wait_for_timeout(self, ms):
        self.advance(ms)

    def advance(self, ms):
        self.clock_ms += ms
        self.version += 1

    def locator(self, selector):
        if selector == 'input[type="password"]:visible':
            return Locator(self, lambda: [])
        if selector == 'textarea[name="g-recaptcha-response"]':
            return Locator(self, lambda: [n for n in self.root().descendants() if n.attrs.get("recaptcha")])
        if selector == "body":
            return Locator(self, lambda: [self.root()])
        raise NotImplementedError(selector)

    def get_by_text(self, text, exact=False):
        return Locator(self, lambda: [n for n in self.root().descendants() if _text_match(n, text, exact)])

    def get_by_role(self, role, name=None, exact=False):
        return Locator(self, lambda: [n for n in self.root().descendants() if n.role == role and self.is_visible(n) and _name_match(n.name, name, exact)])

    def get_by_placeholder(self, text):
        return Locator(self, lambda: [n for n in self.root().descendants() if n.attrs.get("placeholder") == text])

    def is_visible(self, node):
        return node.attrs.get("_shown", True)

    # --- helpers for the scenario scripts ---
    def tick_recaptcha(self):
        self.captcha_value = "human-token"
        self.version += 1

    def student_presses_final(self):
        """The student presses "Xác nhận" in the Chrome window themselves."""
        self._final_ok()

    # --- the mock's behaviour ---
    def _final_ok(self):
        if not self.captcha_value:
            return
        sent = {"register": sorted(self.checked), "cancel": sorted(self.cancel)}
        self.submissions.append(sent)
        for code in self.checked:
            self.result[code] = "Thành công"
        for code in self.cancel:
            self.result.pop(code, None)
        self.checked.clear(); self.cancel.clear()
        self.final = False
        self.captcha_value = ""
        self.toasts.append("Xác nhận gửi đăng ký lớp thành công!")

    def _cached_root(self):
        if getattr(self, "_root_version", None) != self.version:
            self._root = self._render()
            self._root_version = self.version
        return self._root

    root = _cached_root

    def _render(self):
        def shown(node, flag):
            node.attrs["_shown"] = flag
            for d in node.descendants():
                d.attrs["_shown"] = flag and d.attrs.get("_shown", True)
            return node

        def click(fn):
            return {"on_click": fn}

        def set_(attr, value):
            return lambda: setattr(self, attr, value)

        menu = Node("navigation", children=[
            Node("link", "Học tập", **click(set_("study_open", True))),
            shown(Node("list", children=[Node("link", "Thời khoá biểu"),
                                         Node("link", "Đăng ký lớp học phần", **click(set_("reg_open", True)))]), self.study_open)])
        rows1 = []
        for item in self.search_results:
            code = item["code"]
            def on_check(code=code, item=item):
                self.checked.add(code)
                if item.get("clash") and item["clash"] in self.checked:
                    self.toasts.append(f"Trùng thời khoá biểu:{item['clash']}<>{code};")
            box = Node("checkbox", checked=code in self.checked,
                       disabled=bool(item.get("full")) or self.result.get(code) == "Thành công", on_check=on_check)
            rows1.append(Node("row", children=[Node("cell", name="", children=[box]),
                                               *[Node("cell", text) for text in (code, item["course"], item["kind"])]]))

        def undo():
            self.checked.clear(); self.cancel.clear(); self.toasts.clear(); self.search_results = []
        step1 = shown(Node("region", children=[
            Node("textbox", placeholder="Mã lớp, mã học phần"),
            Node("button", "Hủy thay đổi", **click(undo)),
            Node("table", children=[Node("row", children=[Node("columnheader", t) for t in ("✓", "Mã lớp", "Học phần", "Loại lớp")]), *rows1])]),
            self.tab == 1)
        rows2 = []
        if self.clock_ms >= self.step2_ready_at:
            for code in dict.fromkeys([*self.result, *sorted(self.checked)]):
                status = "Yêu cầu hủy" if code in self.cancel else self.result.get(code, "Đã chọn")
                action = []
                if self.result.get(code) and code not in self.cancel:
                    action = [Node("link", "Hủy", **click(lambda code=code: self.cancel.add(code)))]
                rows2.append(Node("row", children=[Node("cell", code), Node("cell", status), Node("cell", name="", children=action)]))
        step2 = shown(Node("region", children=[
            Node("button", "Xác nhận đăng ký", **click(set_("review", True))),
            Node("table", children=[Node("row", children=[Node("columnheader", t) for t in ("Mã lớp", "KQ đăng ký", "Thao tác")]), *rows2])]),
            self.tab == 2)

        def tab2():
            self.tab = 2
            self.step2_ready_at = self.clock_ms + self.step2_delay_ms
        main = shown(Node("main", children=[
            Node("heading", f"Đăng ký lớp kỳ {self.term} (Từ 21/10/2026 - 21/11/2026)"),
            Node("tab", "Bước 1: Chọn lớp", **click(set_("tab", 1))),
            Node("tab", "Bước 2: Gửi đăng ký", **click(tab2)),
            *[Node("alert", text) for text in self.toasts], step1, step2]), self.reg_open)

        def review_ok():
            self.review = False
            self.final = True
        review = shown(Node("dialog", children=[Node(None, "Xem lại đăng ký"), Node("button", "Đóng", **click(set_("review", False))),
                                                Node("button", "Xác nhận đăng ký", **click(review_ok))]), self.review)
        final = shown(Node("dialog", children=[Node(None, "Bạn chắc chắn muốn đăng ký?"),
                                               Node("checkbox", name="Tôi không phải là người máy"),
                                               Node("textbox", recaptcha=True, value=self.captcha_value, _shown=False),
                                               Node("button", "Đóng", **click(set_("final", False))),
                                               Node("button", "Xác nhận", **click(self._final_ok))]), self.final)
        return Node("document", children=[menu, main, review, final])
