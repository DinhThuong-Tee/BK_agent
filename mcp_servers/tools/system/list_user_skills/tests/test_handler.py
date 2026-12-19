"""Tool list_user_skills (runs: app): the app's /v1/tools answer is the result."""
from __future__ import annotations

import json

from mcp_servers.tests.app_tools import executor, read

DATA = {"skills": [{"id": "study-plan", "name": "Lập kế hoạch", "description": "Lập kế hoạch học"}],
        "text": "Skill mở rộng đang bật:\n• Lập kế hoạch (`study-plan`)"}


def test_the_apps_list_is_the_result() -> None:
    run, seen = executor(read(DATA))
    outcome = run.call("list_user_skills", {})
    assert outcome.error is None and outcome.structured == DATA
    assert seen[0].url.path == "/v1/tools/custom-skills/list_user_skills" and json.loads(seen[0].content) == {}


def test_arguments_are_refused_before_the_app_is_called() -> None:
    run, seen = executor(read(DATA))
    assert run.call("list_user_skills", {"all": True}).error.code.value == "INVALID_INPUT" and seen == []
