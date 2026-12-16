"""The ``runs: app`` tools of the MCP server ``mcp_servers`` (docs/mcp_server_plan.md, bước 4b) against the real app:
the tool's client talks to the app in this process, so the read, the draft, the wait on the MCP page and the receipt
are the app's own. The new tool's result equals the old MCP tool's; a draft is saved only after «Cho phép một lần»."""
import threading
import time
from datetime import timedelta
from uuid import uuid4
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.clock import now_local
from app.core.mcp import approvals, catalog, protocol
from app.main import app
from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.core.upstream import AppClient
from mcp_servers.tools.draft_portal_timetable_calendar import handler as draft_calendar
from mcp_servers.tools.draft_calendar_change import handler as draft_calendar_change
from mcp_servers.tools.draft_google_copy import handler as draft_google_copy
from mcp_servers.tools.draft_registration import handler as draft_registration
from mcp_servers.tools.export_ics import handler as export_ics
from mcp_servers.tools.find_free_slots import handler as find_free_slots
from mcp_servers.tools.get_project import handler as get_project
from mcp_servers.tools.get_source_document import handler as get_source_document
from mcp_servers.tools.list_project_documents import handler as list_project_documents
from mcp_servers.tools.list_projects import handler as list_projects
from mcp_servers.tools.list_request_templates import handler as list_request_templates
from mcp_servers.tools.list_skills import handler as list_skills
from mcp_servers.tools.list_user_skills import handler as list_user_skills
from mcp_servers.tools.get_gpa import handler as get_gpa
from mcp_servers.tools.get_marks import handler as get_marks
from mcp_servers.tools.get_program import handler as get_program
from mcp_servers.tools.draft_portal_timetable_refresh import handler as draft_refresh
from mcp_servers.tools.read_memory import handler as read_memory
from mcp_servers.tools.read_portal_timetable import handler as read_portal
from mcp_servers.tools.read_schedule import handler as read_schedule
from mcp_servers.tools.reminder_channels import handler as reminder_channels
from mcp_servers.tools.search_project_documents import handler as search_project_documents
from mcp_servers.tools.search_regulations import handler as search_regulations
from app.skill_runtime.academic_registration import qldt_portal
from app.skill_runtime.personal_calendar import telegram_calendar
from app.skill_runtime.timetable_lookup import portal_timetable
from tests.personal_calendar.test_portal_timetable import NOW, READ

PAGE = {"Origin": "http://127.0.0.1:8000"}
REPO_SERVERS = Path(__file__).resolve().parents[2] / "mcp_servers"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(catalog, "MCP_ROOT", REPO_SERVERS)
    portal_timetable._last.clear()
    monkeypatch.setattr(portal_timetable, "now_local", lambda: NOW)
    monkeypatch.setattr("app.core.tasks.task_agent.now_local", lambda: NOW)
    yield TestClient(app)
    portal_timetable._last.clear()


@pytest.fixture
def switched_on(monkeypatch):
    """The student turned «Cho agent ngoài gọi» on for the drafting servers (in memory: the repo's server.yaml stays)."""
    real = catalog.get_server

    def get_server(name):
        server = real(name)
        return {**server, "external": True} if server and name in ("timetable_lookup", "academic_registration",
                                                                             "personal_calendar") else server

    monkeypatch.setattr(catalog, "get_server", get_server)


@pytest.fixture
def context(client):
    """What a handler gets in the MCP server, its app client wired to the app of this process."""
    def to_app(request: httpx.Request) -> httpx.Response:
        answer = client.request(request.method, request.url.raw_path.decode(), content=request.content or None,
                                headers={"content-type": request.headers.get("content-type", "")})
        return httpx.Response(answer.status_code, headers={"content-type": answer.headers.get("content-type", "")},
                              content=answer.content)

    upstream = AppClient("http://127.0.0.1:8000", 30, transport=httpx.MockTransport(to_app))
    yield SimpleNamespace(request_id="r1", upstream=upstream)
    upstream.close()


def in_background(function, *arguments):
    out = {}

    def run():
        try:
            out["result"] = function(*arguments)
        except ToolError as error:
            out["error"] = error

    thread = threading.Thread(target=run)
    thread.start()
    return thread, out


def waiting_call() -> dict:
    for _ in range(200):
        if approvals.waiting():
            return approvals.waiting()[0]
        time.sleep(0.05)
    raise AssertionError("no call waits")


def test_the_read_equals_the_old_mcp_tool(client, context):
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        new = read_portal.run({}, context)
        old = client.post("/v1/tools/timetable-lookup/read_portal_timetable", json={}).json()
    assert new == {**old["data"], "text": old["text"]}
    assert new["found"] is True and new["classes"] == 4 and "172188" in new["text"]


def test_a_read_that_fails_says_why(client, context):
    with patch.object(qldt_portal.portal, "run", return_value={"status": "unavailable"}):
        new = read_portal.run({}, context)
    assert new["found"] is False and new["text"] == portal_timetable.note("unavailable")


def test_the_calendar_draft_is_saved_only_after_the_page_approves(client, context, switched_on):
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        read_portal.run({}, context)
    thread, out = in_background(draft_calendar.run, {"codes": ["172188"]}, context)
    call = waiting_call()
    assert call["drafts"] is True and "172188" in call["preview"] and telegram_calendar.all_events() == []
    assert client.post(f"/v1/mcp/calls/{call['id']}/approve", json={}, headers=PAGE).status_code == 200
    thread.join(20)
    assert "error" not in out and out["result"]["text"].startswith("Đã lưu")
    assert [event["class_code"] for event in telegram_calendar.all_events()] == ["172188"]


def test_a_declined_draft_saves_nothing_and_is_permission_denied(client, context, switched_on):
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        read_portal.run({}, context)
    thread, out = in_background(draft_calendar.run, {"codes": []}, context)
    call = waiting_call()
    assert client.post(f"/v1/mcp/calls/{call['id']}/decline", json={}, headers=PAGE).status_code == 200
    thread.join(20)
    assert out["error"].code is ErrorCode.PERMISSION_DENIED and "từ chối" in out["error"].message
    assert telegram_calendar.all_events() == []


def test_a_draft_without_a_reading_first_is_invalid_input(client, context, switched_on):
    with pytest.raises(ToolError) as raised:
        draft_refresh.run({}, context)
    assert raised.value.code is ErrorCode.INVALID_INPUT
    assert raised.value.message.startswith("Chưa có thời khóa biểu QLĐT đọc trong 30 phút qua")
    assert approvals.waiting() == []


def test_the_switch_off_refuses_the_draft_and_nothing_waits(client, context):
    """«Cho agent ngoài gọi» is off by default for timetable_lookup: the app refuses this server as it refuses any
    outside agent, and the tool says what the student can do; nothing is drafted or saved."""
    assert catalog.get_server("timetable_lookup")["external"] is False
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        read_portal.run({}, context)
    with pytest.raises(ToolError) as raised:
        draft_calendar.run({"codes": []}, context)
    assert raised.value.code is ErrorCode.PERMISSION_DENIED and "Cho agent ngoài gọi" in raised.value.message
    assert "timetable_lookup" in raised.value.hint
    assert approvals.waiting() == [] and telegram_calendar.all_events() == []


def test_the_declined_words_start_as_the_server_expects():
    from mcp_servers.core import forward

    for status in (approvals.DECLINED, approvals.EXPIRED):
        text = protocol.DECLINED_TEXT.format(why=protocol._why(status), done="thực hiện")
        assert text.startswith(forward.DECLINED_START)


@pytest.mark.parametrize("tool, handler", [("get_gpa", get_gpa), ("get_marks", get_marks), ("get_program", get_program)])
def test_the_portal_reads_equal_the_old_mcp_tools(client, context, tool, handler):
    """The portal cannot be read (a fake answer): each tool says why, as the old tool did (get_gpa then falls back to
    the estimate from the saved profile)."""
    with patch.object(qldt_portal.portal, "run", return_value={"status": "unavailable"}):
        new = handler.run({}, context)
        old = client.post(f"/v1/tools/academic-progress/{tool}", json={}).json()
    assert new == {**old["data"], "text": old["text"]} and new["text"]


def test_a_registration_is_refused_while_the_switch_is_off(client, context):
    assert catalog.get_server("academic_registration")["external"] is False
    with pytest.raises(ToolError) as raised:
        draft_registration.run({"items": [{"class_code": "700001"}]}, context)
    assert raised.value.code is ErrorCode.PERMISSION_DENIED and "academic_registration" in raised.value.hint
    assert approvals.waiting() == []


def test_a_registration_without_codes_asks_back_and_nothing_waits(client, context, switched_on):
    """No class or course named: the TaskAgent asks which; nothing is drafted, nothing waits on the page."""
    thread, out = in_background(draft_registration.run, {"kind": "class", "operation": "register", "items": []}, context)
    thread.join(20)
    if thread.is_alive():  # a draft waits after all: refuse it so the test ends, then fail
        call = waiting_call()
        client.post(f"/v1/mcp/calls/{call['id']}/decline", json={}, headers=PAGE)
        thread.join(20)
        raise AssertionError("a registration without codes made a draft")
    assert "error" not in out and out["result"]["text"] and approvals.waiting() == []


# Bước 4d: personal_calendar. The app reads with the real clock (skill_api's ToolContext), so the days are ahead of it.
def _ahead(days: int) -> str:
    return (now_local() + timedelta(days=days)).date().isoformat()


def _saved_meeting() -> None:
    telegram_calendar.save_events([{"id": str(uuid4()), "title": "Họp nhóm đồ án", "day": _ahead(3), "start": "14:00:00",
                                    "end": "15:00:00", "room": "D9", "reminder_minutes": 15, "category": "personal",
                                    "status": "tentative"}])


@pytest.mark.parametrize("tool, handler, arguments", [
    ("read_schedule", read_schedule, lambda: {"from_day": _ahead(1), "to_day": _ahead(7)}),
    ("reminder_channels", reminder_channels, lambda: {}),
])
def test_the_calendar_reads_equal_the_old_mcp_tools(client, context, tool, handler, arguments):
    _saved_meeting()
    new = handler.run(arguments(), context)
    old = client.post(f"/v1/tools/personal-calendar/{tool}", json=arguments()).json()
    assert new == {**old["data"], "text": old["text"]} and "Họp nhóm đồ án" in new["text"]


def test_the_free_slots_equal_the_old_mcp_tool_but_for_their_ids(client, context):
    _saved_meeting()
    arguments = {"from_day": _ahead(3), "to_day": _ahead(3), "duration_minutes": 60, "window_start": "13:00",
                 "window_end": "17:00"}
    new = find_free_slots.run(arguments, context)
    old = client.post("/v1/tools/personal-calendar/find_free_slots", json=arguments).json()["data"]
    strip = lambda slots: [{key: value for key, value in slot.items() if key != "slot_id"} for slot in slots]
    assert strip(new["slots"]) == strip(old["slots"]) and new["coverage"] == old["coverage"]
    assert {"start": "14:00", "end": "15:00"} not in [{"start": s["start"], "end": s["end"]} for s in new["slots"]]
    assert [slot["start"] for slot in new["slots"]][:2] == ["13:00", "15:00"]


def test_the_ics_file_equals_the_calendar_pages_download(client, context):
    new = export_ics.run({}, context)
    old = client.get("/v1/calendar/classes.ics")
    assert new["text"] == old.text and new["text"].startswith("BEGIN:VCALENDAR") and new["events"] == 0


def test_a_calendar_change_is_saved_only_after_the_page_approves(client, context, switched_on):
    arguments = {"operation": "add", "events": [{"title": "Ôn thi Giải tích", "day": _ahead(5), "start": "14:00",
                                                 "end": "15:00"}]}
    thread, out = in_background(draft_calendar_change.run, arguments, context)
    call = waiting_call()
    assert call["drafts"] is True and "Ôn thi Giải tích" in call["preview"] and telegram_calendar.all_events() == []
    assert client.post(f"/v1/mcp/calls/{call['id']}/approve", json={}, headers=PAGE).status_code == 200
    thread.join(20)
    assert "error" not in out and out["result"]["text"].startswith("Đã lưu lịch")
    assert [event["title"] for event in telegram_calendar.all_events()] == ["Ôn thi Giải tích"]


def test_a_calendar_change_is_refused_while_the_switch_is_off(client, context):
    assert catalog.get_server("personal_calendar")["external"] is False
    with pytest.raises(ToolError) as raised:
        draft_calendar_change.run({"operation": "delete", "query": "Họp"}, context)
    assert raised.value.code is ErrorCode.PERMISSION_DENIED and "personal_calendar" in raised.value.hint
    assert approvals.waiting() == []


def test_a_google_copy_without_google_asks_to_connect_and_nothing_waits(client, context, switched_on):
    _saved_meeting()
    thread, out = in_background(draft_google_copy.run, {}, context)
    thread.join(20)
    if thread.is_alive():  # a draft waits after all: refuse it so the test ends, then fail
        call = waiting_call()
        client.post(f"/v1/mcp/calls/{call['id']}/decline", json={}, headers=PAGE)
        thread.join(20)
        raise AssertionError("a Google copy without Google made a draft")
    assert "error" not in out and out["result"]["text"] and approvals.waiting() == []
    assert not any(event.get("google_copy") for event in telegram_calendar.all_events())


# Bước 4e: user skills and study projects, read by the app.
def test_the_user_skills_equal_the_old_mcp_tool(client, context):
    new = list_user_skills.run({}, context)
    old = client.post("/v1/tools/custom-skills/list_user_skills", json={}).json()
    assert new == {**old["data"], "text": old["text"]}


def test_the_project_tools_read_what_the_app_serves(client, context):
    from app.db.repositories import project_store

    made = client.post("/v1/projects", json={"name": "Đồ án Giải tích", "subject": "MI1114"}, headers=PAGE)
    assert made.status_code == 201, made.text
    project_id = made.json()["id"]
    project_store.add_document(project_id, "slide.pdf", "Định lý Lagrange về giá trị trung bình.\fChuỗi Taylor.")
    listed = list_projects.run({}, context)
    assert listed["projects"] == client.get("/v1/projects").json()["projects"] and "Đồ án Giải tích" in listed["text"]
    project = get_project.run({"project_id": project_id}, context)
    assert {key: project[key] for key in project if key != "text"} == client.get(f"/v1/projects/{project_id}").json()
    documents = list_project_documents.run({"project_id": project_id}, context)
    assert documents["documents"] == client.get(f"/v1/projects/{project_id}/documents").json()["documents"]
    arguments = {"project_id": project_id, "question": "Lagrange"}
    new = search_project_documents.run(arguments, context)
    old = client.post("/v1/tools/study-projects/search_project_documents", json=arguments).json()
    assert new == {**old["data"], "text": old["text"]} and new["found"] is True


def test_an_unknown_project_says_so(client, context):
    with pytest.raises(ToolError) as raised:
        get_project.run({"project_id": "khong-co"}, context)
    assert raised.value.code is ErrorCode.NOT_FOUND
    with pytest.raises(ToolError) as raised:
        search_project_documents.run({"project_id": "khong-co", "question": "x"}, context)
    assert raised.value.code is ErrorCode.INVALID_INPUT and "list_projects" in raised.value.message


# Bước 4f: regulations and request templates, read by the app; no tool sends mail.
def test_the_regulations_search_equals_the_old_mcp_tool(client, context):
    from app.skill_runtime.student_qa.runtime_service import service
    from tests.student_qa.test_retrieval_api import searched

    with patch.object(service, "search", return_value=searched()):
        new = search_regulations.run({"query": "đầu ra tiếng anh"}, context)
        old = client.post("/retrieval", json={"query": "đầu ra tiếng anh"}).json()
    assert {key: new[key] for key in old if key != "seconds"} == {key: old[key] for key in old if key != "seconds"}
    assert new["text"].startswith("[Nguồn: Quy định chuẩn ngoại ngữ | Điều 3. Chuẩn đầu ra | Trang: ")


def test_a_source_document_equals_the_source_panels(client, context):
    from app.core.settings import settings

    name = sorted(path.name for path in settings.input_dir.glob("kb_*.md"))[0]
    new = get_source_document.run({"source": name}, context)
    old = client.get("/v1/sources/document", params={"source": name}).json()
    assert {key: new[key] for key in old} == old and new["text"].startswith(old["title"])
    with pytest.raises(ToolError) as raised:
        get_source_document.run({"source": "kb_khong_co.md"}, context)
    assert raised.value.code is ErrorCode.NOT_FOUND


def test_the_request_templates_equal_the_form_cards(client, context):
    new = list_request_templates.run({}, context)
    assert new["templates"] == client.get("/v1/student-requests").json()["templates"] and new["templates"]


# The app's core tools (server bk_agent, bk_memory of the MCP page).
def test_the_skill_list_and_the_memory_equal_the_apps_pages(client, context):
    from app.core.memory import store

    store.replace_all("user", ["Học K68, ngành Khoa học máy tính."])
    skills = list_skills.run({}, context)
    page = client.get("/v1/skills").json()
    assert {key: skills[key] for key in page} == page and "Hỏi đáp sinh viên" in skills["text"]
    memory = read_memory.run({}, context)
    page = client.get("/v1/memory").json()
    assert {key: memory[key] for key in page} == page and "Học K68" in memory["text"]
