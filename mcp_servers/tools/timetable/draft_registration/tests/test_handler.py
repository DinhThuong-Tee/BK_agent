"""Tool draft_registration (runs: app, approval: draft): the arguments go as given to the app's own MCP endpoint,
which drafts, waits for «Cho phép một lần» and each «Tiếp tục»; the wait has the drafting tools' own cap."""
from __future__ import annotations

import json

import pytest

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.app_tools import executor, rpc


def test_the_arguments_go_as_given_and_the_receipt_comes_back() -> None:
    run, seen = executor(rpc("Kết quả đọc từ cổng: 700001 — Thành công."))
    arguments = {"kind": "class", "operation": "register", "semester": "20261",
                 "items": [{"class_code": "700001"}, {"course_code": "MI1114", "class_code": None}]}
    outcome = run.call("draft_registration", arguments)
    assert outcome.error is None and outcome.structured == {"text": "Kết quả đọc từ cổng: 700001 — Thành công."}
    sent = json.loads(seen[0].content)
    assert seen[0].url.path == "/v1/mcp/server/drafts"
    assert sent["params"] == {"name": "draft_registration", "arguments": arguments}
    assert seen[0].extensions["timeout"]["read"] == 3590


def test_the_wait_has_the_drafting_tools_cap() -> None:
    tool = load(Config()).get("draft_registration")
    assert tool.timeout_s == Config().max_draft_timeout_s == 3600 and tool.manifest.max_concurrency == 1


def test_a_question_back_is_a_plain_answer() -> None:
    run, _ = executor(rpc("Có 3 phương án xếp lớp; bạn chọn phương án nào?"))
    assert run.call("draft_registration", {"items": [{"course_code": "IT1110"}]}).structured["text"].startswith("Có 3")


def test_declined_is_permission_denied_and_sent_once() -> None:
    run, seen = executor(rpc("Sinh viên từ chối lời gọi này trên trang MCP của BK-Agent; không có gì được thực hiện.",
                             failed=True))
    assert run.call("draft_registration", {"items": [{"class_code": "700001"}]}).error.code.value == "PERMISSION_DENIED"
    assert len(seen) == 1


@pytest.mark.parametrize("arguments", [
    {"kind": "lab"}, {"operation": "swap"}, {"items": [{}]}, {"items": [{"title": "Giải tích"}]},
    {"items": [{"course_code": None, "class_code": None}]}, {"items": [{"class_code": ""}]},
    {"items": [{"class_code": "7" * 31}]}, {"items": [{"class_code": "700001", "room": "D9"}]},
    {"items": [{"class_code": "700001"}] * 31}, {"semester": "x" * 41}, {"other": 1},
])
def test_bad_arguments_are_refused_before_the_app_is_called(arguments) -> None:
    run, seen = executor(rpc("x"))
    assert run.call("draft_registration", arguments).error.code.value == "INVALID_INPUT" and seen == []


@pytest.mark.parametrize("arguments", [
    {}, {"semester": None}, {"items": [{"course_code": "IT1110"}]}, {"items": [{"class_code": "700001", "title": None}]},
    {"kind": "course", "operation": "cancel", "items": [{"course_code": "IT1110", "title": "Tin học đại cương"}]},
])
def test_good_arguments_are_accepted_like_the_old_model(arguments) -> None:
    from app.skill_runtime.academic_registration import agent_tools

    agent_tools.RegistrationDraft(**arguments)
    assert not list(load(Config()).get("draft_registration").inside.input_validator.iter_errors(arguments))
