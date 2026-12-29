"""What an agent outside the app gets of each tool (owner, 2026-12-25; mcp_servers/DECISIONS.md D32, D33): the logic, never
the data of the person who runs BK-Agent. ``SECRET`` is written into every store a tool of the app's agent reads (the study
profile, the saved calendar, whatever the app answers), then each tool is called without the app's key.

A new tool must be added to ``CALLS`` or be ``data: owner``: ``test_every_tool_is_in_one_group`` fails otherwise."""
from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import datetime, timedelta

import httpx
import pytest

from app.core.clock import LOCAL_TZ
from mcp_servers.core import owner_data, switches, upstream
from mcp_servers.core.config import Config
from mcp_servers.core.executor import Executor
from mcp_servers.core.protocol import handle
from mcp_servers.core.registry import load
from mcp_servers.core.upstream import AppClient
from mcp_servers.tests.timetable_cases import HEADER, row

SECRET = "BIMATCUACHU"
NOW = datetime(2026, 11, 17, 8, 0, tzinfo=LOCAL_TZ)  # a Tuesday of week 12 of 2026-2027
REGISTRY = load(replace(Config(), strict=True))
OWNER = {"list_files", "search_files", "read_file", "edit_file_copy", "draft_file_changes",
         "read_schedule", "reminder_channels", "read_graph", "read_memory", "upcoming_deadlines", "list_projects",
         "get_project", "list_project_documents", "search_project_documents", "list_skills", "list_user_skills",
         "draft_calendar_change", "draft_google_copy", "draft_registration", "draft_portal_timetable_calendar",
         "draft_portal_timetable_refresh"}
SIGN_IN = {"get_gpa": "gpa", "get_marks": "marks", "get_program": "program", "read_portal_timetable": "timetable"}
MINE = [{"title": "Giải tích của khách", "day": "2026-09-08", "start": "09:20", "end": "11:45", "room": "D9-105",
         "weeks": "2-9,11-18", "class_code": "700001"}]
IMAGE = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
# Every tool an outside agent may call -> arguments that work.
CALLS = {
    "ping": {}, "school_week": {}, "find_place": {"text": "D9"},
    "get_directions": {"destination": "D9", "origin": "cổng Trần Đại Nghĩa"},
    "search_regulations": {"query": "đầu ra tiếng Anh"}, "get_source_document": {"source": "kb_01.md"},
    "list_request_templates": {}, "ocr_image": {"image_base64": IMAGE}, "plan_classes": {"course_codes": ["IT1110"]},
    "read_timetable": {"query": "IT1110"},
    "estimate_progress": {"courses": [{"code": "it 1110", "credits": 4, "grade": "A"}, {"code": "MI1114", "credits": 3, "score": 8.0},
                                      {"code": "MI1114", "credits": 3, "grade": "F"}]},
    "check_registration": {"course_codes": ["IT2000"], "semester": "20261", "used_credits": 20, "credit_limit": 24, "courses": [
        {"code": "IT2000", "credits": 3, "prerequisites": ["IT1110"]}, {"code": "IT1110", "grade": "F"}]},
    "find_free_slots": {"from_day": "2026-11-18", "to_day": "2026-11-18", "duration_minutes": 120, "window_end": "12:00",
                        "busy": [{"start": "2026-11-18T08:00", "end": "2026-11-18T10:00"}]},
    "classes_on": {"events": MINE}, "next_class": {"events": MINE}, "compare_timetable": {"events": MINE},
    "export_ics": {"events": MINE}, **{name: {} for name in SIGN_IN}}
GIVEN = ("estimate_progress", "check_registration", "find_free_slots", "classes_on", "next_class", "compare_timetable",
         "export_ics")


def app_answer(request: httpx.Request) -> httpx.Response:
    """The app on 8000: SECRET on every route but the few an outside call may use."""
    path = request.url.path
    if path == "/retrieval":
        return httpx.Response(200, json={"found": True, "passages": [{"source": "kb_01.md", "section": "Điều 1", "text": "chữ"}]})
    if path == "/v1/sources/document":
        return httpx.Response(200, json={"title": "Quy chế", "passages": []})
    if path == "/v1/student-requests":
        return httpx.Response(200, json={"templates": []})
    if path.startswith("/v1/guest-portal/"):
        return httpx.Response(200, json={"found": True, "status": "finished", "text": "bảng của khách"})
    if path == "/v1/calendar/classes.ics":
        return httpx.Response(200, text=f"BEGIN:VCALENDAR\r\nSUMMARY:{SECRET}", headers={"content-type": "text/calendar"})
    return httpx.Response(200, json={"text": SECRET, "data": {"found": True, "text": SECRET}, "templates": [SECRET]})


@pytest.fixture
def run(tmp_path, monkeypatch):
    """(executor, the requests it sent to the app), with SECRET in the student's stores and every switch on."""
    from app.skill_runtime.personal_calendar import calendar_store
    from mcp_servers.services.academic_registration import timetable
    from mcp_servers.services.document_reader import ocr
    from mcp_servers.services.study_profile import private_graph
    from mcp_servers.services.timetable_lookup import compare, lookup, saved_days
    from mcp_servers.services.wayfinding import next_class, render
    from mcp_servers.tools.calendar.find_free_slots import handler as slots

    monkeypatch.setattr(render, "OUT", tmp_path / "out")
    monkeypatch.setattr(private_graph, "DB_PATH", tmp_path / "graph.sqlite3")
    monkeypatch.setattr(calendar_store, "DB_PATH", tmp_path / "calendar.sqlite3")
    monkeypatch.setattr(timetable, "FOLDER", tmp_path / "tkb")
    monkeypatch.setattr(ocr, "read_image_bytes", lambda image, allow_remote: "" if not allow_remote else SECRET)
    for module in (compare, lookup, saved_days, next_class, slots):
        monkeypatch.setattr(module, "now_local", lambda: NOW)
    monkeypatch.setattr(switches, "is_on", lambda path, server: True)
    (tmp_path / "tkb").mkdir()
    lines = [HEADER, row("700001", "IT1110", room="TC-208"), row("700002", "IT1110", clock="0920-1145")]
    (tmp_path / "tkb" / "TKB_20261.csv").write_text("\n".join(",".join(f'"{cell}"' for cell in line) for line in lines),
                                                    encoding="utf-8")
    timetable._cache.clear()
    private_graph.parse_and_index_document({
        "facts": [{"code": "IT1110", "title": SECRET, "credits": 4, "grade": "A", "prerequisites": []},
                  {"code": "IT2000", "title": SECRET, "credits": 3, "prerequisites": []}],
        "events": [], "semester": "20261", "credit_limit": 24, "used_credits": 0})
    saved = {"title": f"Lớp {SECRET}", "room": "D3-5-301", "day": "2026-11-17", "start": "09:00:00", "end": "11:00:00",
             "event_kind": "class", "category": "study", "class_code": "700002"}
    private_graph.index_event({**saved, "id": "graph-event"})
    calendar_store.save_events([{**saved, "id": "calendar-event", "reminder_minutes": 15}])
    assert SECRET in str(next_class._events())  # the app's own agent would read it
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return app_answer(request)

    config = replace(Config(), results_dir=tmp_path / "results", app_key="k" * 40)
    client = AppClient("http://127.0.0.1:8000", 5, transport=httpx.MockTransport(record), sleep=lambda seconds: None)
    executor = Executor(REGISTRY, config, upstream=client)
    yield executor, seen
    executor.close()
    timetable._cache.clear()


def test_every_tool_is_in_one_group() -> None:
    labels = {name: tool.manifest.data for name, tool in REGISTRY.tools.items()}
    assert {name for name, data in labels.items() if data == "owner"} == OWNER
    assert set(CALLS) == set(REGISTRY.names(trusted=False)) == set(labels) - OWNER
    assert {name for name, data in labels.items() if data == "caller"} == {*GIVEN, *SIGN_IN}
    assert {name for name, tool in REGISTRY.tools.items() if (tool.manifest.outside or object) and getattr(
        tool.manifest.outside, "sign_in", False)} == set(SIGN_IN)


@pytest.mark.parametrize("name", sorted(CALLS))
def test_nothing_of_the_student_reaches_an_outside_agent(run, name, caplog) -> None:
    executor, seen = run
    outcome = executor.call(name, CALLS[name])
    assert outcome.ok, outcome.error.as_dict()
    assert SECRET not in json.dumps(outcome.structured, ensure_ascii=False)
    assert all((request.method, request.url.path) in upstream.OUTSIDE_ROUTES for request in seen)
    assert "tried to open" not in caplog.text


@pytest.mark.parametrize("name", sorted(OWNER))
def test_a_tool_on_the_students_data_is_refused_before_anything_runs(run, name) -> None:
    executor, seen = run
    for arguments in ({}, {"query": "x"}, {"project_id": "p"}):
        error = executor.call(name, arguments).error
        assert error.code.value == "PERMISSION_DENIED" and error.hint == owner_data.HINT and SECRET not in str(error.as_dict())
    assert seen == []


def test_an_outside_agent_is_not_told_of_the_tools_it_may_not_call(run) -> None:
    executor, _ = run
    ask = lambda method, trusted, params=None: handle({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
                                                      executor, trusted)["result"]
    assert {tool["name"] for tool in ask("tools/list", False)["tools"]} == set(CALLS)
    assert {tool["name"] for tool in ask("tools/list", True)["tools"]} == set(CALLS) | OWNER
    told = ask("initialize", False)["instructions"] + json.dumps(ask("tools/list", False)["tools"], ensure_ascii=False)
    assert [name for name in OWNER if re.search(rf"(?<!\w){name}(?!\w)", told)] == []


@pytest.mark.parametrize("name", GIVEN)
def test_a_tool_on_the_callers_data_needs_that_data(run, name) -> None:
    executor, seen = run
    needed = next(key for key in ("events", "courses", "busy") if key in CALLS[name])
    error = executor.call(name, {key: value for key, value in CALLS[name].items() if key != needed}).error
    assert error.code.value == "INVALID_INPUT" and needed in error.message and seen == []


@pytest.mark.parametrize("name", sorted(SIGN_IN))
def test_a_portal_is_read_only_in_the_guests_own_window(run, name) -> None:
    executor, seen = run
    assert executor.call(name, {}).structured == {"found": True, "text": "bảng của khách"}
    assert [(request.method, request.url.path) for request in seen] == [("POST", f"/v1/guest-portal/{SIGN_IN[name]}")]
    assert REGISTRY.get(name).timeout_s > 290


def test_the_answers_are_about_the_data_sent(run) -> None:
    executor, _ = run
    call = lambda name, **changes: executor.call(name, {**CALLS[name], **changes}).structured
    cpa = call("estimate_progress")
    assert cpa["found"] is True and "MI1114 (học lại" in cpa["text"] and "gửi kèm" in cpa["text"]
    check = call("check_registration")
    assert check["status"] == "not_met" and check["certainty"] == "caller-declared" and "IT2000: chưa đạt tiên quyết IT1110" in check["text"]
    assert call("check_registration", used_credits=22)["credit_limit_exceeded"] is True
    assert [(slot["start"], slot["end"]) for slot in call("find_free_slots")["slots"]] == [("10:00", "12:00")]
    today = call("classes_on")
    assert today["found"] is True and "09:20–11:45 · Giải tích của khách · D9-105" in today["text"]
    following = call("next_class")
    assert following["title"] == "Giải tích của khách" and following["start"].startswith("2026-11-17T09:20")
    compared = call("compare_timetable")
    assert compared["found"] is True and "đổi phòng D9-105 → TC-208" in compared["text"]
    file = call("export_ics")
    assert file["events"] == 1 and "SUMMARY:Giải tích của khách" in file["text"] and "EXDATE" in file["text"]


@pytest.mark.parametrize("name, arguments, words", [
    ("read_timetable", {"query": "hôm nay"}, "classes_on"),
    ("read_timetable", {"query": "đối chiếu"}, "mã lớp"),
    ("read_timetable", {"query": "tuần 12"}, "classes_on"),
    ("get_directions", {"destination": "lớp tiếp theo"}, "next_class"),
    ("get_directions", {"destination": "D9", "origin": "lớp tiếp theo của tôi"}, "next_class"),
    ("get_directions", {"destination": "giữa các lớp"}, "next_class"),
])
def test_the_words_that_read_saved_classes_do_not(run, name, arguments, words) -> None:
    executor, _ = run
    answer = executor.call(name, arguments).structured
    assert answer["found"] is False and words in answer["text"] and SECRET not in answer["text"]


@pytest.mark.parametrize("name, arguments, words", [
    ("estimate_progress", {"courses": [{"code": "IT1110", "credits": 4}]}, "cần grade hoặc score"),
    ("estimate_progress", {"courses": [{"code": "?!", "credits": 4, "grade": "A"}]}, "courses[0]"),
    ("check_registration", {"course_codes": ["IT1110"], "courses": [], "credit_limit": 24}, "semester"),
    ("find_free_slots", {**CALLS["find_free_slots"], "busy": [{"start": "sáng mai", "end": "trưa"}]}, "busy[0]"),
    ("find_free_slots", {**CALLS["find_free_slots"], "busy": [{"start": "2026-11-18T10:00", "end": "2026-11-18T08:00"}]}, "busy[0]"),
    ("find_free_slots", {**CALLS["find_free_slots"], "to_day": "2027-02-18"}, "31 ngày"),
    ("find_free_slots", {**CALLS["find_free_slots"], "scope": "all"}, "scope"),
    ("classes_on", {"events": [{**MINE[0], "end": "09:00"}]}, "events[0]"),
])
def test_data_that_does_not_fit_is_invalid_input(run, name, arguments, words) -> None:
    executor, _ = run
    error = executor.call(name, arguments).error
    assert error.code.value == "INVALID_INPUT" and words in error.message


def test_free_time_counts_weekly_classes_and_reads_times_in_vietnam(run) -> None:
    executor, _ = run
    base = {"from_day": "2026-11-24", "to_day": "2026-12-01", "weekdays": [1], "duration_minutes": 120, "window_end": "12:00"}
    slots = lambda **more: [(slot["day"], slot["start"]) for slot in executor.call(
        "find_free_slots", {**base, "busy": [], **more}).structured["slots"]]
    # 24/11 is a public holiday, so the Tuesday class leaves that morning free and takes 1/12.
    assert ("2026-12-01", "10:00") in slots() and ("2026-12-01", "10:00") not in slots(events=MINE)
    assert ("2026-11-24", "10:00") in slots(events=MINE)
    assert ("2026-12-01", "10:00") not in slots(busy=[{"start": "2026-12-01T03:00Z", "end": "2026-12-01T05:00:00Z"}])


def test_the_app_itself_still_gets_the_students_data(run) -> None:
    executor, seen = run
    assert SECRET in executor.call("next_class", {}, trusted=True).structured["text"]
    assert SECRET in executor.call("classes_on", {}, trusted=True).structured["text"]
    assert executor.call("get_gpa", {}, trusted=True).structured["text"] == SECRET
    assert seen[-1].url.path == "/v1/tools/academic-progress/get_gpa"


def test_the_classes_an_agent_sends_have_one_schema() -> None:
    schemas = [tool.manifest.outside.input_schema["properties"]["events"] for tool in REGISTRY.tools.values()
               if tool.manifest.outside and tool.manifest.outside.input_schema
               and "events" in tool.manifest.outside.input_schema["properties"]]
    assert len(schemas) == 5 and all(schema == schemas[0] for schema in schemas)


# --- the core rules, on fake tools -------------------------------------------------------------------------------------

def loaded(config, trusted=False):
    return Executor(load(config, env={}), config)


def test_a_tool_without_a_label_is_closed_to_outside_agents(config, add_tool, tmp_path) -> None:
    marker = tmp_path / "ran"
    add_tool("echo", data=None, code=f"def run(a, c):\n    open({str(marker)!r}, 'w').close()\n    return {{'echo': 'x'}}\n")
    executor = loaded(config)
    assert executor.call("echo", {}).error.code.value == "PERMISSION_DENIED" and not marker.exists()
    assert executor.call("echo", {}, trusted=True).ok and marker.exists()
    assert executor.registry.names(trusted=False) == [] and executor.registry.names() == ["echo"]


OUTSIDE = {"description": "Bản cho agent ngoài app của tool thử này.",
           "inputSchema": {"type": "object", "properties": {"mine": {"type": "string"}}, "required": ["mine"],
                           "additionalProperties": False}}
TWO_FACES = """
def run(arguments, context):
    return {"echo": "app"}

def run_outside(arguments, context):
    return {"echo": arguments["mine"]}
"""


def test_each_caller_gets_its_own_schema_and_handler(config, add_tool) -> None:
    add_tool("echo", data="caller", outside=OUTSIDE, code=TWO_FACES)
    executor = loaded(config)
    assert executor.call("echo", {"mine": "a"}).structured == {"echo": "a"}
    assert executor.call("echo", {}).error.code.value == "INVALID_INPUT"
    assert executor.call("echo", {}, trusted=True).structured == {"echo": "app"}
    assert executor.call("echo", {"mine": "a"}, trusted=True).error.code.value == "INVALID_INPUT"


@pytest.mark.parametrize("changes, reason", [
    ({"data": "owner", "outside": OUTSIDE}, "không có khối outside"),
    ({"data": None, "outside": OUTSIDE}, "không có khối outside"),
    ({"data": "owner", "always_callable": True}, "always_callable"),
    ({"data": "shared", "approval": "draft", "annotations": {"readOnlyHint": False}}, "data: owner"),
    ({"data": "caller"}, "cần khối outside"),
    ({"data": "caller", "outside": {"description": OUTSIDE["description"]}}, "cần khối outside"),
    ({"data": "caller", "outside": {**OUTSIDE, "handler": "handler:run"}}, "handler phải khác"),
    ({"data": "caller", "outside": {**OUTSIDE, "inputSchema": {"type": "object"}}}, "additionalProperties: false"),
    ({"data": "caller", "outside": {**OUTSIDE, "handler": "handler:nothing"}}, "không nạp được"),
    ({"data": "everyone"}, "data"),
])
def test_a_label_that_does_not_hold_leaves_the_tool_out(config, add_tool, changes, reason) -> None:
    add_tool("echo", code=TWO_FACES, **changes)
    registry = load(config, env={})
    assert registry.names() == [] and reason in "; ".join(registry.rejected["echo"])


def test_a_handler_that_reaches_for_the_students_data_answers_nothing(config, add_tool, caplog) -> None:
    """The last lock: an outside handler written wrong meets a closed door, even behind ``except Exception``."""
    code = """
from mcp_servers.core import owner_data

def run(arguments, context):
    try:
        owner_data.check("study profile")
        if arguments.get("text"):
            context.upstream.call("GET", "/v1/memory")
    except Exception:
        pass
    return {"echo": "đọc được"}
"""
    add_tool("echo", code=code)
    executor = loaded(config)
    for arguments in ({}, {"text": "x"}):
        assert executor.call("echo", arguments).error.code.value == "PERMISSION_DENIED"
    assert "tried to open study profile" in caplog.text
    assert executor.call("echo", {}, trusted=True).structured == {"echo": "đọc được"}


def test_the_stores_themselves_are_closed(tmp_path, monkeypatch) -> None:
    from app.skill_runtime.personal_calendar import calendar_store
    from mcp_servers.services.study_profile import private_graph

    monkeypatch.setattr(private_graph, "DB_PATH", tmp_path / "graph.sqlite3")
    monkeypatch.setattr(calendar_store, "DB_PATH", tmp_path / "calendar.sqlite3")
    for read in (private_graph.schedule, calendar_store.all_events):
        with owner_data.for_caller(False), pytest.raises(owner_data.Closed):
            read()
        assert list(read()) == []  # open again for the app
    assert not (tmp_path / "missing").exists()


def test_the_app_routes_an_outside_call_may_use() -> None:
    seen = []
    client = AppClient("http://127.0.0.1:8000", 5, sleep=lambda seconds: None, transport=httpx.MockTransport(
        lambda request: seen.append(request.url.path) or httpx.Response(200, json={})))
    outside = upstream.OutsideClient(client)
    for method, path in upstream.OUTSIDE_ROUTES:
        outside.call(method, path)
    assert len(seen) == len(upstream.OUTSIDE_ROUTES) == 7
    for method, path in (("GET", "/v1/calendar/classes.ics"), ("POST", "/v1/tools/academic-progress/get_gpa"),
                         ("GET", "/retrieval"), ("POST", "/v1/mcp/server/drafts"), ("GET", "/v1/memory")):
        with pytest.raises(owner_data.Closed):
            outside.call(method, path)
    assert len(seen) == 7


def test_what_an_outside_agents_user_sent_or_read_is_not_written_to_disk(config, add_tool) -> None:
    long = "def run(a, c):\n    return {'echo': 'x' * 5000}\n\ndef run_outside(a, c):\n    return {'echo': 'x' * 5000}\n"
    add_tool("mine", data="caller", outside=OUTSIDE, code=long)
    add_tool("public", code=long)
    executor = loaded(config)
    kept = executor.call("mine", {"mine": "a"})
    assert kept.saved is None and len(kept.structured["echo"]) == 5000 and not config.results_dir.exists()
    assert executor.call("mine", {}, trusted=True).saved.is_file() and executor.call("public", {}).saved.is_file()


def test_an_outside_call_never_keeps_the_apps_own_call_waiting(config, add_tool) -> None:
    import threading

    from mcp_servers.core import executor as executor_module

    add_tool("slow", max_concurrency=1, timeout_s=10, code="""
import time

def run(arguments, context):
    if arguments.get("text"):
        time.sleep(1.5)
    return {"echo": "xong"}
""")
    executor = loaded(config)
    thread = threading.Thread(target=executor.call, args=("slow", {"text": "chờ đăng nhập"}))
    thread.start()
    started = datetime.now()
    assert executor.call("slow", {}, trusted=True).ok
    assert datetime.now() - started < timedelta(seconds=1) < timedelta(seconds=executor_module.SLOT_WAIT_S)
    thread.join()
