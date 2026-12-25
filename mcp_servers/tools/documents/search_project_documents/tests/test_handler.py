"""Tool search_project_documents (runs: app): the app searches; the schema takes what the app's model takes."""
from __future__ import annotations

import json

import httpx
import pytest

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.app_tools import executor, read

DATA = {"found": True, "passages": [{"file": "slide.pdf", "section": "trang 2", "text": "Định lý Lagrange"}],
        "text": "[slide.pdf · trang 2]\nĐịnh lý Lagrange"}
GOOD = {"project_id": "3f2b1c9e-0000-4000-8000-000000000001", "question": "Lagrange"}


def test_the_apps_passages_are_the_result() -> None:
    run, seen = executor(read(DATA))
    outcome = run.call("search_project_documents", {**GOOD, "limit": 3})
    assert outcome.error is None and outcome.structured == DATA
    assert seen[0].url.path == "/v1/tools/study-projects/search_project_documents"
    assert json.loads(seen[0].content) == {**GOOD, "limit": 3}


def test_an_unknown_project_is_invalid_input_with_the_apps_words() -> None:
    words = "Không có dự án x; gọi list_projects để lấy id."
    run, _ = executor(lambda request: httpx.Response(409, json={"detail": words}))
    error = run.call("search_project_documents", GOOD).error
    assert error.code.value == "INVALID_INPUT" and error.message == words


@pytest.mark.parametrize("arguments", [
    {}, {"project_id": "x"}, {**GOOD, "question": ""}, {**GOOD, "question": "x" * 501}, {**GOOD, "limit": 0},
    {**GOOD, "limit": 11}, {**GOOD, "project_id": "x" * 65}, {**GOOD, "other": 1},
])
def test_bad_arguments_are_refused_by_the_schema_and_the_old_model(arguments) -> None:
    from app.skill_runtime.study_projects.api_tools import Search

    run, seen = executor(read(DATA))
    assert run.call("search_project_documents", arguments).error.code.value == "INVALID_INPUT" and seen == []
    with pytest.raises(ValueError):
        Search(**arguments)


@pytest.mark.parametrize("arguments", [GOOD, {**GOOD, "limit": 10, "question": "x" * 500}])
def test_good_arguments_are_accepted_like_the_old_model(arguments) -> None:
    from app.skill_runtime.study_projects.api_tools import Search

    Search(**arguments)
    assert not list(load(Config()).get("search_project_documents").inside.input_validator.iter_errors(arguments))


def test_an_id_that_could_leave_the_path_is_refused() -> None:
    run, seen = executor(read(DATA))
    for project_id in ("../x", "a/b", "a b", "a?b"):
        assert run.call("get_project", {"project_id": project_id}).error.code.value == "INVALID_INPUT"
    assert seen == []
