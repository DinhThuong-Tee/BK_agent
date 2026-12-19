"""Tool list_skills (runs: app): the app's GET /v1/skills with a short text."""
from __future__ import annotations

import httpx

from mcp_servers.tests.app_tools import executor

ANSWER = {"skills": [{"id": "study-plan", "name": "Lập kế hoạch", "enabled": True, "builtin": True}],
          "builtins": [{"id": "student-qa", "name": "Hỏi đáp sinh viên"}], "pending_versions": []}


def test_the_list_is_the_apps_with_a_text() -> None:
    run, seen = executor(lambda request: httpx.Response(200, json=ANSWER))
    result = run.call("list_skills", {}).structured
    assert {key: result[key] for key in ANSWER} == ANSWER
    assert result["text"] == ("Skill có sẵn:\n- Hỏi đáp sinh viên (`student-qa`)\nSkill tải lên:\n"
                              "- Lập kế hoạch (`study-plan`): bật")
    assert seen[0].method == "GET" and seen[0].url.path == "/v1/skills"


def test_arguments_are_refused_before_the_app_is_called() -> None:
    run, seen = executor(lambda request: httpx.Response(200, json=ANSWER))
    assert run.call("list_skills", {"enabled": True}).error.code.value == "INVALID_INPUT" and seen == []
