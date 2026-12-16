"""Class registration as an MCP write tool (docs/mcp_plan.md M3): the draft waits for «Cho phép một lần» on the MCP
page, then each stop for the student (QLĐT or ctt-sis sign-in, reCAPTCHA) waits for «Tiếp tục» there. The portal is a
stand-in. The tool is draft_registration of the MCP server mcp_servers (POST /v1/mcp/server/drafts since đợt 2)."""
import asyncio
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.core.mcp import approvals, routes, server_link, server_page
from app.main import app
from app.skill_runtime.academic_registration import task_registration

PAGE = {"Origin": "http://127.0.0.1:8000"}
ARGS = {"kind": "class", "items": [{"class_code": "162558"}], "semester": "20261"}


class Portal:
    """Sign-in first, then the confirmation dialog (reCAPTCHA), then the result read from «KQ đăng ký»."""
    def __init__(self):
        self.calls = []

    def run(self, action, codes, operation, term=None):
        self.calls.append(action)
        if action == "prepare" and self.calls.count("prepare") == 1:
            return {"status": "authentication_required"}
        if action == "prepare":
            return {"status": "captcha_required", "codes": codes}
        return {"status": "finished", "results": [{"code": code, "status": "registered"} for code in codes]}


@pytest.fixture
def portal(monkeypatch):
    server_link.set_switch("academic_registration", True)  # the test's copy of switches.yaml (tests/conftest.py)
    stand_in = Portal()
    monkeypatch.setattr(task_registration, "portal", stand_in)
    return stand_in


def start(arguments=ARGS):
    out: dict = {}
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "draft_registration", "arguments": arguments}}
    thread = threading.Thread(target=lambda: out.update(
        answer=asyncio.run(server_page.call_draft_tool(message, routes.forwarder(app)))))
    thread.start()
    return thread, out


def waiting_call() -> dict:
    for _ in range(200):
        if approvals.waiting():
            return approvals.waiting()[0]
        time.sleep(0.05)
    raise AssertionError("no call waits")


def press(client, call, button):
    answer = client.post(f"/v1/mcp/calls/{call['id']}/{button}", json={}, headers=PAGE)
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_registration_waits_for_each_step_of_the_student(portal):
    client = TestClient(app)
    thread, out = start()
    call = waiting_call()
    assert "162558" in call["preview"] and portal.calls == []  # nothing touched the portal before the approval
    assert client.post(f"/v1/mcp/calls/{call['id']}/continue", json={}, headers=PAGE).status_code == 409
    signed_out = press(client, call, "approve")
    assert signed_out["status"] == approvals.CONTINUE and "đăng nhập" in signed_out["outcome"]["text"]
    captcha = press(client, call, "continue")
    assert captcha["status"] == approvals.CONTINUE and "reCAPTCHA" in captcha["outcome"]["text"]
    assert portal.calls == ["prepare", "prepare"]
    done = press(client, call, "continue")
    assert done["status"] == approvals.APPROVED
    thread.join(10)
    result = out["answer"]["result"]
    assert result["isError"] is False and "162558: đăng ký thành công" in result["content"][0]["text"]
    assert portal.calls == ["prepare", "prepare", "submit"]


def test_stopping_at_recaptcha_sends_nothing(portal):
    client = TestClient(app)
    thread, out = start()
    call = waiting_call()
    press(client, call, "approve")
    press(client, call, "continue")  # the confirmation dialog is open, waiting for reCAPTCHA
    stopped = press(client, call, "stop")
    assert stopped["status"] == approvals.APPROVED and "dừng" in stopped["outcome"]["text"]
    thread.join(10)
    assert out["answer"]["result"]["isError"] is True
    assert "submit" not in portal.calls


def test_nobody_pressing_continue_ends_the_call_with_the_last_words(portal, monkeypatch):
    monkeypatch.setattr(approvals, "CONTINUE_SECONDS", 0.2)
    client = TestClient(app)
    thread, out = start()
    press(client, waiting_call(), "approve")
    thread.join(10)
    text = out["answer"]["result"]["content"][0]["text"]
    assert out["answer"]["result"]["isError"] is True and "chưa bấm «Tiếp tục»" in text and "đăng nhập" in text
    assert portal.calls == ["prepare"]


class CoursePortal:
    """ctt-sis "Đăng ký học phần": the sign-in is asked first; the run that waits for it reads the table after
    "Gửi đăng ký"."""
    def __init__(self):
        self.calls = []

    def run(self, action, codes, operation, term=None, allowed=(), *wait):
        self.calls.append((action, bool(wait)))
        if len(self.calls) == 1:
            return {"status": "authentication_required"}
        return {"status": "finished", "sent": True, "term": "20262", "notices": [],
                "rows": [{"code": code, "name": "", "status": "Đăng ký thành công", "credits": "3"} for code in codes],
                "results": [{"code": code, "status": "in_table", "portal_status": "Đăng ký thành công"} for code in codes]}


def test_course_registration_waits_for_the_approval_then_goes_on_after_the_sign_in(portal, monkeypatch):
    from app.skill_runtime.academic_registration import task_courses
    courses = CoursePortal()
    monkeypatch.setattr(task_courses, "portal", courses)
    client = TestClient(app)
    thread, out = start({"kind": "course", "items": [{"course_code": "IT3080"}]})
    call = waiting_call()
    assert "IT3080" in call["preview"] and "ctt-sis" in call["preview"] and courses.calls == []
    done = press(client, call, "approve")  # no «Tiếp tục»: the run waits for the sign-in itself
    assert done["status"] == approvals.APPROVED
    thread.join(10)
    result = out["answer"]["result"]
    assert result["isError"] is False and "IT3080: có trong bảng đăng ký" in result["content"][0]["text"]
    assert courses.calls == [("sis_courses", False), ("sis_courses", True)] and portal.calls == []
