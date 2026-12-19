"""Tools list_projects, get_project, list_project_documents (runs: app): the app's GET /v1/projects… with a short
text; GET is a read, so a failed one is tried again; an unknown project is NOT_FOUND."""
from __future__ import annotations

import httpx

from mcp_servers.tests.app_tools import executor

PROJECT = {"id": "p-1", "name": "Đồ án 1", "subject": "Giải tích", "level": "", "student_goal": "Qua môn",
           "deadlines": "", "custom_instructions": "", "student_notes": ""}


def answer(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/v1/projects":
        return httpx.Response(200, json={"projects": [{**PROJECT, "document_count": 2}]})
    if request.url.path == "/v1/projects/p-1":
        return httpx.Response(200, json=PROJECT)
    if request.url.path == "/v1/projects/p-1/documents":
        return httpx.Response(200, json={"documents": [{"id": "d-1", "filename": "slide.pdf"}]})
    return httpx.Response(404, json={"detail": "Không tìm thấy dự án học tập."})


def test_the_list_is_the_apps_with_a_text() -> None:
    run, seen = executor(answer)
    result = run.call("list_projects", {}).structured
    assert result["projects"] == [{**PROJECT, "document_count": 2}] and "Đồ án 1 (`p-1`): 2 tài liệu" in result["text"]
    assert seen[0].method == "GET"


def test_one_project_and_its_documents() -> None:
    run, _ = executor(answer)
    project = run.call("get_project", {"project_id": "p-1"}).structured
    assert {key: project[key] for key in PROJECT} == PROJECT and "- Môn: Giải tích" in project["text"]
    documents = run.call("list_project_documents", {"project_id": "p-1"}).structured
    assert documents["documents"] == [{"id": "d-1", "filename": "slide.pdf"}] and "slide.pdf" in documents["text"]


def test_an_unknown_project_is_not_found_and_asked_once() -> None:
    run, seen = executor(answer)
    for tool in ("get_project", "list_project_documents"):
        error = run.call(tool, {"project_id": "p-2"}).error
        assert error.code.value == "NOT_FOUND" and error.message == "Không tìm thấy dự án học tập."
    assert len(seen) == 2


def test_nothing_yet_is_said_plainly() -> None:
    run, _ = executor(lambda request: httpx.Response(200, json={"projects": []}))
    assert run.call("list_projects", {}).structured == {"projects": [], "text": "Chưa có dự án học tập nào."}


def test_a_failed_read_is_tried_again() -> None:
    answers = iter([httpx.Response(503, text="busy"), httpx.Response(200, json={"projects": []})])
    run, seen = executor(lambda request: next(answers))
    assert run.call("list_projects", {}).ok and len(seen) == 2
