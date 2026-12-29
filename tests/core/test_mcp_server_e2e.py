"""Every tool of the MCP server ``mcp_servers`` end to end, over MCP (bước 7 of docs/mcp_server_plan.md; D11 in
mcp_servers/DECISIONS.md): ``POST /mcp`` of the server's own app, its real registry, and its app client wired to the
BK-Agent app of this process. Each tool is called once with arguments that work and once with arguments meant to fail,
and the test refuses a tool missing from either table. Then the app is down: every ``runs: app`` tool answers
UPSTREAM_ERROR, every local one still works.

The calls are those of the app's own agent (its key), which every tool answers; what an agent outside the app gets is
tested in mcp_servers/tests/test_outside.py. A draft waits on the MCP page as in the app, and this test approves it there."""
import base64
import io
import threading
import time
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.clock import now_local
from app.core.mcp import approvals, server_link
from app.main import app
from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.core.upstream import AppClient
from mcp_servers.server import create_app
from mcp_servers.services.computer_files import places
from app.skill_runtime.academic_registration import qldt_portal
from app.skill_runtime.personal_calendar import calendar_store
from app.skill_runtime.timetable_lookup import portal_timetable
from tests.personal_calendar.test_portal_timetable import NOW, READ

PAGE = {"Origin": "http://127.0.0.1:8000"}
REGISTRY = load(replace(Config(), strict=True))


def _ahead(days: int) -> str:
    return (now_local() + timedelta(days=days)).date().isoformat()


def _image() -> str:
    from PIL import Image, ImageDraw

    picture = Image.new("RGB", (360, 80), "white")
    ImageDraw.Draw(picture).text((10, 30), "Giai tich 1", fill="black")
    buffer = io.BytesIO()
    picture.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


_files: dict[str, str] = {}  # the folder with the file the file tools look at (``_server``)


def _note(name: str = "ghi-chu.md") -> str:
    return f"{_files['folder']}/{name}"


# tool -> (arguments that work, arguments meant to fail, the error_code they give)
CASES = {
    "ping": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "school_week": (lambda: {"day": "2026-12-16"}, {"day": "2026-02-30"}, "INVALID_INPUT"),
    "list_skills": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "read_memory": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "find_place": (lambda: {"text": "D9"}, {"text": ""}, "INVALID_INPUT"),
    "get_directions": (lambda: {"destination": "D9", "origin": "cổng Trần Đại Nghĩa"}, {"origin": "D9"},
                       "INVALID_INPUT"),
    "next_class": (lambda: {}, {"when": "mai"}, "INVALID_INPUT"),
    "read_graph": (lambda: {"query": "môn đã học"}, {"query": 3}, "INVALID_INPUT"),
    "check_registration": (lambda: {"course_codes": ["MI1114"]}, {"course_codes": []}, "INVALID_INPUT"),
    "upcoming_deadlines": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "read_timetable": (lambda: {"query": "MI1114"}, {"query": ""}, "INVALID_INPUT"),
    "classes_on": (lambda: {"when": "hôm nay"}, {"when": 1}, "INVALID_INPUT"),
    "compare_timetable": (lambda: {}, {"semester": 20261}, "INVALID_INPUT"),
    "read_portal_timetable": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "draft_portal_timetable_calendar": (lambda: {"codes": ["172188"]}, {"codes": "172188"}, "INVALID_INPUT"),
    "draft_portal_timetable_refresh": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "estimate_progress": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "get_gpa": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "get_marks": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "get_program": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "plan_classes": (lambda: {"course_codes": ["MI1114"]}, {"course_codes": []}, "INVALID_INPUT"),
    "draft_registration": (lambda: {"kind": "class", "operation": "register", "items": []}, {"kind": "lop"},
                           "INVALID_INPUT"),
    "read_schedule": (lambda: {"from_day": _ahead(1), "to_day": _ahead(7)},
                      lambda: {"from_day": _ahead(1), "to_day": _ahead(40)}, "INVALID_INPUT"),
    "find_free_slots": (lambda: {"from_day": _ahead(3), "to_day": _ahead(3), "duration_minutes": 60},
                        lambda: {"from_day": _ahead(3), "to_day": _ahead(3), "duration_minutes": 60,
                                 "window_start": "18:00", "window_end": "08:00"}, "INVALID_INPUT"),
    "reminder_channels": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "export_ics": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "draft_calendar_change": (lambda: {"operation": "add", "events": [
        {"title": "Ôn thi Giải tích", "day": _ahead(5), "start": "14:00", "end": "15:00"}]},
        {"operation": "move"}, "INVALID_INPUT"),
    "draft_google_copy": (lambda: {}, {"query": 1}, "INVALID_INPUT"),
    "list_user_skills": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "ocr_image": (lambda: {"image_base64": _image()}, {"image_base64": "không phải base64"}, "INVALID_INPUT"),
    "list_projects": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "get_project": (lambda: {"project_id": "PROJECT"}, {"project_id": "khong-co"}, "NOT_FOUND"),
    "list_project_documents": (lambda: {"project_id": "PROJECT"}, {"project_id": "khong-co"}, "NOT_FOUND"),
    "search_project_documents": (lambda: {"project_id": "PROJECT", "question": "Lagrange"},
                                 {"project_id": "PROJECT"}, "INVALID_INPUT"),
    "search_regulations": (lambda: {"query": "điều kiện tốt nghiệp"}, {"query": ""}, "INVALID_INPUT"),
    "get_source_document": (lambda: {"source": "SOURCE"}, {"source": "kb_khong_co.md"}, "NOT_FOUND"),
    "list_request_templates": (lambda: {}, {"x": 1}, "INVALID_INPUT"),
    "list_files": (lambda: {}, {"folder": "../khac"}, "INVALID_INPUT"),
    "search_files": (lambda: {"text": "chuỗi"}, {"text": ""}, "INVALID_INPUT"),
    "read_file": (lambda: {"path": _note()}, lambda: {"path": _note("khong-co.md")}, "INVALID_INPUT"),
    "draft_file_changes": (lambda: {"summary": "Xóa", "changes": [{"path": _note(), "action": "delete"}]},
                           {"summary": "Xóa", "changes": []}, "INVALID_INPUT"),
    "edit_file_copy": (lambda: {"summary": "Sửa", "path": _note(), "edits": [{"old": "Chuỗi", "new": "Dãy"}]}, {"summary": "Sửa"}, "INVALID_INPUT"),
}
# Only the app's chat edits a copy or, with its card, changes files (app/core/agent/file_tools.py): refused here at any time.
IN_CHAT_ONLY = {"draft_file_changes", "edit_file_copy"}


def test_the_tables_cover_every_tool() -> None:
    assert set(CASES) == set(REGISTRY.names())


@pytest.fixture
def app_client(monkeypatch):
    portal_timetable._last.clear()
    monkeypatch.setattr(portal_timetable, "now_local", lambda: NOW)
    monkeypatch.setattr("app.core.tasks.task_agent.now_local", lambda: NOW)
    yield TestClient(app)
    portal_timetable._last.clear()


def _server(tmp_path, transport: httpx.MockTransport) -> TestClient:
    folder = tmp_path / "Giải tích"
    folder.mkdir()
    (folder / "ghi-chu.md").write_text("Chuỗi Taylor", encoding="utf-8")
    places.switch(True)
    _files["folder"] = places.real(folder).replace("\\", "/")
    config = replace(Config(), allowed_hosts=("testserver",), results_dir=tmp_path / "results",
                     switches_file=server_link.SWITCHES, app_key=server_link.KEY)
    return TestClient(create_app(config, REGISTRY, AppClient("http://127.0.0.1:8000", 30, transport=transport)))


@pytest.fixture
def server(app_client, tmp_path):
    def to_app(request: httpx.Request) -> httpx.Response:
        answer = app_client.request(request.method, request.url.raw_path.decode(), content=request.content or None,
                                    headers={"content-type": request.headers.get("content-type", ""),
                                             server_link.HEADER: request.headers.get(server_link.HEADER, "")})
        return httpx.Response(answer.status_code, headers={"content-type": answer.headers.get("content-type", "")},
                              content=answer.content)

    with _server(tmp_path, httpx.MockTransport(to_app)) as client:
        yield client


def call(client: TestClient, name: str, arguments: dict) -> dict:
    answer = client.post("/mcp", headers={server_link.HEADER: server_link.KEY}, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}).json()
    assert "result" in answer, answer
    return answer["result"]


def call_approving(client: TestClient, app_client: TestClient, name: str, arguments: dict) -> dict:
    """A draft tool: its call waits on the MCP page; approve it there (or see that nothing waits)."""
    out = {}
    thread = threading.Thread(target=lambda: out.setdefault("result", call(client, name, arguments)))
    thread.start()
    for _ in range(100):
        thread.join(0.1)
        if not thread.is_alive():
            return out["result"]
        if waiting := approvals.waiting():
            assert app_client.post(f"/v1/mcp/calls/{waiting[0]['id']}/approve", json={}, headers=PAGE).status_code == 200
            thread.join(30)
            return out["result"]
    raise AssertionError(f"{name}: no answer and nothing waits")


def _value(case):
    return case() if callable(case) else case


def _prepare(app_client: TestClient) -> dict[str, str]:
    """The data the calls name: a saved meeting, a project with a document, a portal reading, a real source."""
    from app.db.repositories import project_store

    calendar_store.save_events([{"id": str(uuid4()), "title": "Họp nhóm đồ án", "day": _ahead(3),
                                    "start": "14:00:00", "end": "15:00:00", "room": "D9", "reminder_minutes": 15,
                                    "category": "personal", "status": "tentative"}])
    made = app_client.post("/v1/projects", json={"name": "Đồ án Giải tích", "subject": "MI1114"}, headers=PAGE)
    project_id = made.json()["id"]
    project_store.add_document(project_id, "slide.pdf", "Định lý Lagrange về giá trị trung bình.\fChuỗi Taylor.")
    source = sorted((Path(__file__).resolve().parents[2] / "input").glob("kb_*.md"))[0].name
    return {"PROJECT": project_id, "SOURCE": source}


def _fill(arguments: dict, names: dict[str, str]) -> dict:
    return {key: names.get(value, value) if isinstance(value, str) else value for key, value in arguments.items()}


def test_every_tool_works_once_and_fails_once_as_meant(server, app_client) -> None:
    names = _prepare(app_client)
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        for name, (good, bad, code) in CASES.items():
            arguments = _fill(_value(good), names)
            tool = REGISTRY.tools[name].manifest
            result = (call_approving(server, app_client, name, arguments) if tool.approval == "draft"
                      else call(server, name, arguments))
            if name in IN_CHAT_ONLY:
                assert "error_code: PERMISSION_DENIED" in result["content"][0]["text"], name
            else:
                assert result["isError"] is False, (name, result["content"][0]["text"][:300])
            failed = call(server, name, _fill(_value(bad), names))
            assert failed["isError"] is True, (name, failed)
            assert f"error_code: {code}" in failed["content"][0]["text"], (name, failed["content"][0]["text"][:300])
    assert approvals.waiting() == []


def test_with_the_app_down_app_tools_say_upstream_error_and_local_ones_work(tmp_path) -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with _server(tmp_path, httpx.MockTransport(down)) as client:
        for name, (good, _bad, _code) in CASES.items():
            manifest = REGISTRY.tools[name].manifest
            arguments = _fill(_value(good), {"PROJECT": "p1", "SOURCE": "kb_x.md"})
            if name == "ocr_image":
                continue  # local, and reading an image is already covered above
            result = call(client, name, arguments)
            if name in IN_CHAT_ONLY:
                assert "error_code: PERMISSION_DENIED" in result["content"][0]["text"], name
            elif manifest.runs == "app":
                assert result["isError"] is True, name
                assert "error_code: UPSTREAM_ERROR" in result["content"][0]["text"], (name, result["content"][0]["text"])
            else:
                assert result["isError"] is False, (name, result["content"][0]["text"][:300])
