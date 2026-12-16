"""Tool list_request_templates (runs: app): the app's GET /v1/student-requests with a short text. Read only."""
from __future__ import annotations

import httpx

from mcp_servers.tests.app_tools import executor

TEMPLATES = [{"id": "bao-luu", "title": "Đơn xin nghỉ học tạm thời", "recipient_email": "dt@hust.edu.vn"},
             {"id": "giay-xac-nhan", "title": "Giấy xác nhận sinh viên", "recipient_email": None, "submit_at": "C1-102"}]


def test_the_templates_are_the_apps_with_a_text() -> None:
    run, seen = executor(lambda request: httpx.Response(200, json={"templates": TEMPLATES}))
    result = run.call("list_request_templates", {}).structured
    assert result["templates"] == TEMPLATES
    assert result["text"] == ("Mẫu đơn/email:\n- Đơn xin nghỉ học tạm thời (`bao-luu`): dt@hust.edu.vn\n"
                              "- Giấy xác nhận sinh viên (`giay-xac-nhan`): C1-102")
    assert seen[0].method == "GET" and seen[0].url.path == "/v1/student-requests"


def test_templates_that_cannot_be_read_say_why() -> None:
    words = "Mẫu đơn/email tạm thời chưa dùng được: thiếu bảng thủ tục."
    run, _ = executor(lambda request: httpx.Response(503, json={"detail": words}))
    error = run.call("list_request_templates", {}).error
    assert error.code.value == "UPSTREAM_ERROR" and words in error.message
