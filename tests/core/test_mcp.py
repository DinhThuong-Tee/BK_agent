"""The MCP tab (app/core/mcp/, docs/mcp_servers.md): servers and tools the student defines, served over MCP at
/mcp/<server>; a tool only wraps the app's own endpoints, and a write tool waits for «Cho phép một lần» on the page."""
import asyncio
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.core.mcp import approvals, catalog, endpoints, protocol
from app.main import app

PAGE = {"Origin": "http://127.0.0.1:8000"}  # the page, as require_loopback_origin knows it


@pytest.fixture
def client():
    return TestClient(app)


def rpc(client, server, method, params=None, message_id=1):
    body = {"jsonrpc": "2.0", "id": message_id, "method": method}
    if params is not None:
        body["params"] = params
    return client.post(f"/mcp/{server}", json=body)


@pytest.fixture
def regulations(client):
    """A server with one read tool over POST /retrieval and one write tool over POST /v1/projects."""
    assert client.post("/v1/mcp/servers", json={"name": "bk_tools", "title": "BK", "description": "Công cụ BK",
                                                     "external": True}).status_code == 200
    saved = client.put("/v1/mcp/servers/bk_tools/tools/search_regulations", json={
        "description": "Tìm đoạn quy chế", "method": "POST", "endpoint": "http://127.0.0.1:8000/retrieval",
        "params": [{"name": "query", "type": "string", "required": True, "description": "Câu hỏi"}]})
    assert saved.status_code == 200, saved.text
    assert saved.json()["read_only"] is True and saved.json()["full_name"] == "mcp__bk_tools__search_regulations"
    saved = client.put("/v1/mcp/servers/bk_tools/tools/create_project", json={
        "description": "Tạo dự án", "method": "POST", "endpoint": "/v1/projects",
        "params": [{"name": "name", "type": "string", "required": True}]})
    assert saved.status_code == 200, saved.text
    assert saved.json()["read_only"] is False
    return "bk_tools"


def test_input_schema_and_argument_checks():
    params = [{"name": "mssv", "type": "string", "required": True, "description": "MSSV"},
              {"name": "ky", "type": "integer", "required": False, "description": ""}]
    assert catalog.input_schema(params) == {
        "type": "object", "additionalProperties": False, "required": ["mssv"],
        "properties": {"mssv": {"type": "string", "description": "MSSV"}, "ky": {"type": "integer"}}}
    assert catalog.check_arguments(params, {"mssv": "2022", "ky": 20251}) == {"mssv": "2022", "ky": 20251}
    for bad in ({}, {"mssv": "1", "x": 1}, {"mssv": 1}, {"mssv": "1", "ky": True}, {"mssv": "1", "ky": "3"}, []):
        with pytest.raises(catalog.CatalogError):
            catalog.check_arguments(params, bad)


@pytest.mark.parametrize("name", ["SinhVien", "1abc", "a__b", "a-b", "_a", "a_", "x" * 41, "điểm"])
def test_names_keep_the_double_underscore_of_mcp_names_unambiguous(client, name):
    assert client.post("/v1/mcp/servers", json={"name": name}).status_code == 400
    assert not catalog.MCP_ROOT.exists() or not any(catalog.MCP_ROOT.iterdir())


def test_endpoint_is_only_this_app():
    for text in ("https://example.com/retrieval", "http://127.0.0.1:9000/retrieval", "//evil/retrieval",
                 "http://127.0.0.1:8000/retrieval?x=1", "file:///etc/passwd"):
        with pytest.raises(catalog.CatalogError):
            endpoints.local_path(text)
    assert endpoints.local_path("http://localhost:8000/v1/projects/") == "/v1/projects"


@pytest.mark.parametrize("method,path", [
    ("POST", "/v1/student-requests/mail/confirm"), ("POST", "/v1/chat"), ("POST", "/v1/mcp/calls/{call_id}/approve"),
    ("POST", "/v1/skills/script-runs/{plan_id}/run"), ("POST", "/v1/google/connect"), ("GET", "/nope")])
def test_denied_and_unknown_endpoints_are_refused(client, regulations, method, path):
    params = [{"name": name, "type": "string", "required": True} for name in ("call_id", "plan_id")]
    answer = client.put("/v1/mcp/servers/bk_tools/tools/bad", json={
        "description": "x", "method": method, "endpoint": path, "params": params})
    assert answer.status_code == 400


def test_path_params_must_be_declared(client, regulations):
    answer = client.put("/v1/mcp/servers/bk_tools/tools/get_project", json={
        "description": "x", "method": "GET", "endpoint": "/v1/projects/{project_id}"})
    assert answer.status_code == 400 and "project_id" in answer.json()["detail"]
    url, query, body = endpoints.request_for("GET", "/v1/projects/{project_id}", {"project_id": "a/b", "q": True})
    assert (url, query, body) == ("/v1/projects/a%2Fb", {"q": "true"}, None)


def test_endpoint_list_has_no_denied_route(client):
    listed = client.get("/v1/mcp/endpoints").json()["endpoints"]
    paths = {(item["method"], item["path"]) for item in listed}
    assert ("POST", "/retrieval") in paths and ("GET", "/v1/projects") in paths
    assert not any(endpoints.denied(path) for _, path in paths)


def test_initialize_and_tools_list(client, regulations):
    init = rpc(client, regulations, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                                   "clientInfo": {"name": "t", "version": "1"}}).json()["result"]
    assert init["protocolVersion"] == "2025-03-26" and init["capabilities"] == {"tools": {"listChanged": False}}
    assert init["instructions"] == "Công cụ BK"
    assert client.post(f"/mcp/{regulations}", json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    tools = {tool["name"]: tool for tool in rpc(client, regulations, "tools/list").json()["result"]["tools"]}
    assert tools["search_regulations"]["inputSchema"]["required"] == ["query"]
    assert tools["search_regulations"]["annotations"]["readOnlyHint"] is True
    assert tools["create_project"]["annotations"]["destructiveHint"] is True
    assert rpc(client, regulations, "resources/list").json()["result"] == {"resources": []}  # no skill behind it
    assert rpc(client, regulations, "sampling/createMessage").json()["error"]["code"] == protocol.METHOD_NOT_FOUND
    assert client.get(f"/mcp/{regulations}").status_code == 405
    assert client.post("/mcp/nope", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 404
    assert client.post(f"/mcp/{regulations}", content=b"{", headers={"Content-Type": "application/json"}).status_code == 400
    refused = client.post(f"/mcp/{regulations}", json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                          headers={"Origin": "https://evil.example"})
    assert refused.status_code == 403


def test_read_tool_forwards_to_the_app_without_approval(client, regulations, monkeypatch):
    from app.skill_runtime.student_qa.retrieval import api as retrieval_api

    seen = {}

    def fake_retrieve(query):
        seen["query"] = query
        return retrieval_api.RetrievalResponse(query=query, found=False, mode="linear", graph=False, passages=[],
                                               citations=[], seconds=0.0)

    monkeypatch.setattr(retrieval_api, "retrieve", fake_retrieve)
    answer = rpc(client, regulations, "tools/call", {"name": "search_regulations", "arguments": {"query": "đầu ra"}}).json()
    assert answer["result"]["isError"] is False and '"found":false' in answer["result"]["content"][0]["text"]
    assert seen == {"query": "đầu ra"} and approvals.waiting() == []
    bad = rpc(client, regulations, "tools/call", {"name": "search_regulations", "arguments": {}}).json()["result"]
    assert bad["isError"] is True and "query" in bad["content"][0]["text"]


def call_in_thread(client, server, tool, arguments):
    box = {}
    thread = threading.Thread(target=lambda: box.update(answer=rpc(client, server, "tools/call",
                                                                   {"name": tool, "arguments": arguments}).json()))
    thread.start()
    return thread, box


def wait_for_call():
    for _ in range(100):
        if approvals.waiting():
            return approvals.waiting()[0]
        time.sleep(0.05)
    raise AssertionError("no call waited for approval")


def test_write_tool_runs_only_after_the_page_approves(client, regulations):
    thread, box = call_in_thread(client, regulations, "create_project", {"name": "Đồ án MCP"})
    call = wait_for_call()
    assert call["full_name"] == "mcp__bk_tools__create_project" and call["arguments"] == {"name": "Đồ án MCP"}
    assert "Đồ án MCP" not in client.get("/v1/projects").text  # nothing is sent while the call waits
    # A program without the page's Origin cannot approve.
    assert client.post(f"/v1/mcp/calls/{call['id']}/approve", json={}).status_code == 403
    assert client.post(f"/v1/mcp/calls/{call['id']}/approve", json={}, headers=PAGE).status_code == 200
    thread.join(10)
    result = box["answer"]["result"]
    assert result["isError"] is False and "Đồ án MCP" in result["content"][0]["text"]
    assert client.post(f"/v1/mcp/calls/{call['id']}/approve", json={}, headers=PAGE).status_code == 409


def test_declined_or_expired_write_sends_nothing(client, regulations, monkeypatch):
    before = client.get("/v1/projects").text
    thread, box = call_in_thread(client, regulations, "create_project", {"name": "Không gửi"})
    call = wait_for_call()
    assert client.post(f"/v1/mcp/calls/{call['id']}/decline", json={}, headers=PAGE).status_code == 200
    thread.join(10)
    assert box["answer"]["result"]["isError"] is True and "từ chối" in box["answer"]["result"]["content"][0]["text"]
    monkeypatch.setattr(approvals, "WAIT_SECONDS", 0.3)
    expired = rpc(client, regulations, "tools/call", {"name": "create_project", "arguments": {"name": "Hết hạn"}}).json()
    assert expired["result"]["isError"] is True and approvals.waiting() == []
    assert client.get("/v1/projects").text == before


def test_too_many_waiting_calls_are_refused():
    for index in range(approvals.MAX_WAITING):
        approvals.ask("s", f"t{index}", "POST", "/x", {})
    with pytest.raises(approvals.TooMany):
        approvals.ask("s", "t", "POST", "/x", {})


def test_cancelled_wait_expires_the_call():
    call = approvals.ask("s", "t", "POST", "/x", {})

    async def cancel():
        task = asyncio.ensure_future(approvals.wait(call, 30))
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel())
    with pytest.raises(KeyError):
        approvals.decide(call.id, True)


def test_servers_are_folders_of_mcp_servers(client, regulations):
    """One folder per server, apart from skills/: server.yaml and tools/<tool>.yaml (owner, 2026-12-09)."""
    folder = catalog.MCP_ROOT / "bk_tools"
    assert sorted(path.name for path in (folder / "tools").iterdir()) == ["create_project.yaml", "search_regulations.yaml"]
    written = (folder / "tools" / "search_regulations.yaml").read_text(encoding="utf-8")
    assert "endpoint: /retrieval" in written and "Tìm đoạn quy chế" in written
    (folder / "tools" / "broken.yaml").write_text("method: FETCH\n", encoding="utf-8")
    listed = client.get("/v1/mcp/servers").json()["servers"]
    assert [server["name"] for server in listed] == ["bk_tools"]
    assert listed[0]["url"].endswith("/mcp/bk_tools") and listed[0]["folder"] == "mcp_servers/bk_tools/"
    assert [tool["name"] for tool in listed[0]["tools"]] == ["create_project", "search_regulations"]
    assert listed[0]["errors"] and listed[0]["errors"][0].startswith("tools/broken.yaml")
    assert client.post("/v1/mcp/servers", json={"name": "bk_tools"}).status_code == 400
    assert client.put("/v1/mcp/servers/bk_tools", json={"title": "Mới", "description": "d"}).json()["title"] == "Mới"
    assert client.delete("/v1/mcp/servers/bk_tools/tools/create_project").status_code == 200
    assert client.delete("/v1/mcp/servers/bk_tools").status_code == 200
    assert client.get("/v1/mcp/servers").json()["servers"] == []
    assert client.post("/v1/mcp/servers", json={"name": "x"}, headers={"Origin": "https://evil.example"}).status_code == 403


def test_a_server_that_comes_with_the_app_cannot_be_deleted(client, regulations):
    """``builtin: true`` (written by scripts/sync_mcp_tools.py, never by the page): deleting it or one of its tools, or
    adding a tool to it, answers 403 and changes nothing; editing keeps the mark, and the page cannot set it on a
    server it creates (owner, 2026-12-11)."""
    head = catalog.MCP_ROOT / "bk_tools" / catalog.SERVER_FILE
    head.write_text(head.read_text(encoding="utf-8") + "builtin: true\n", encoding="utf-8")
    refused = client.delete("/v1/mcp/servers/bk_tools", headers=PAGE)
    assert refused.status_code == 403 and "có sẵn" in refused.json()["detail"]
    assert head.is_file() and len(catalog.get_server("bk_tools")["tools"]) == 2
    refused = client.delete("/v1/mcp/servers/bk_tools/tools/create_project", headers=PAGE)
    assert refused.status_code == 403 and "có sẵn" in refused.json()["detail"]
    assert catalog.get_tool("bk_tools", "create_project") is not None
    tool = {"description": "Tạo dự án mới", "method": "POST", "endpoint": "/v1/projects",
            "params": [{"name": "name", "type": "string", "required": True}]}
    assert client.put("/v1/mcp/servers/bk_tools/tools/create_project", json=tool).json()["description"] == "Tạo dự án mới"
    assert client.put("/v1/mcp/servers/bk_tools/tools/another", json=tool).status_code == 403
    assert catalog.get_tool("bk_tools", "another") is None
    edited = client.put("/v1/mcp/servers/bk_tools", json={"title": "Mới", "description": "d", "external": False})
    assert edited.json()["builtin"] is True and catalog.get_server("bk_tools")["builtin"] is True
    assert client.post("/v1/mcp/servers", json={"name": "mine", "builtin": True}).status_code == 422
    assert client.post("/v1/mcp/servers", json={"name": "mine"}).json()["builtin"] is False
    assert client.delete("/v1/mcp/servers/mine", headers=PAGE).status_code == 200


@pytest.mark.real_paths
def test_the_repo_mcp_servers_folder_is_valid():
    """Every tool in the repo's mcp_servers/ reads cleanly and wraps an existing, allowed route of the app."""
    servers = catalog.list_servers()
    assert {"student_qa", "personal_calendar", "academic_progress"} <= {server["name"] for server in servers}
    schema = app.openapi()
    for server in servers:
        assert server["errors"] == [], server["name"]
        for tool in server["tools"]:
            required = [param["name"] for param in tool["params"] if param["required"]]
            endpoints.resolve(schema, tool["method"], tool["path"], required)


def test_skill_api_tools_match_their_mcp_tools():
    """Every Skill.api_tools entry has its MCP tool in mcp_servers/<skill folder>/ (scripts/sync_mcp_tools.py --check)."""
    import importlib.util
    from pathlib import Path

    from skills import registry

    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("sync_mcp_tools", root / "scripts" / "sync_mcp_tools.py")
    sync = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync)
    real = root / "mcp_servers"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(catalog, "MCP_ROOT", real)
        assert sync.differences() == []  # includes «builtin: true» on every skill server and bk_agent
        assert catalog.get_server("bk_memory")["builtin"] is True  # no generated tool: marked by hand
    assert registry.api_tools(), "the skills declare API tools"
    for skill, tool in registry.api_tools():
        assert not tool.drafts, (skill.id, tool.name)


def test_skill_api_route_runs_the_skill_code(client):
    """The test's user_skills/ is empty (conftest): the real code runs and says so."""
    answer = client.post("/v1/tools/custom-skills/list_user_skills", json={})
    assert answer.status_code == 200 and set(answer.json()) == {"text", "data"}
    assert client.post("/v1/tools/custom-skills/list_user_skills", json={"x": 1}).status_code == 422
    assert client.post("/v1/tools/custom-skills/list_user_skills", json={},
                       headers={"Origin": "https://evil.example"}).status_code == 403


def test_skill_tool_through_mcp_needs_no_approval(client):
    """A skill's API tool is read only: tools/call runs it at once (the context tool gets a fresh context)."""
    assert client.post("/v1/mcp/servers", json={"name": "lich", "external": True}).status_code == 200
    saved = client.put("/v1/mcp/servers/lich/tools/reminder_channels", json={
        "description": "Kênh nhắc lịch", "method": "POST", "endpoint": "/v1/tools/personal-calendar/reminder_channels"})
    assert saved.status_code == 200 and saved.json()["read_only"] is True
    result = rpc(client, "lich", "tools/call", {"name": "reminder_channels", "arguments": {}}).json()["result"]
    assert result["isError"] is False and "google_calendar_connected" in result["content"][0]["text"]
    assert approvals.waiting() == []


def test_array_and_enum_params():
    params = [{"name": "scope", "type": "string", "enum": ["local", "all"]},
              {"name": "weekdays", "type": "array", "items": "integer"}]
    assert catalog.input_schema(params)["properties"]["weekdays"] == {"type": "array", "items": {"type": "integer"}}
    assert catalog.check_arguments(params, {"scope": "all", "weekdays": [1, 3]}) == {"scope": "all", "weekdays": [1, 3]}
    for bad in ({"scope": "x"}, {"weekdays": [1, "2"]}, {"weekdays": 1}, {"weekdays": [True]}):
        with pytest.raises(catalog.CatalogError):
            catalog.check_arguments(params, bad)


@pytest.mark.real_paths
def test_skill_md_names_exactly_its_mcp_tools():
    """A skill's SKILL.md names the MCP tools of mcp_servers/<folder>/ (owner, 2026-12-09). While the tools move to
    the server ``mcp_servers`` (owner, 2026-12-16, docs/mcp_server_plan.md) it may also name that server's tools,
    and each of those must be a tool the new registry loads."""
    import re
    from pathlib import Path

    from mcp_servers.core.config import Config
    from mcp_servers.core.registry import load

    root = Path(__file__).resolve().parents[2]
    new_server = {f"mcp__mcp_servers__{name}" for name in load(Config()).names()}
    for server in catalog.list_servers():
        skill_md = root / "skills" / server["name"] / "SKILL.md"
        if not skill_md.is_file():
            continue  # a server of the student's own, not a skill's
        named = set(re.findall(r"`(mcp__[a-z0-9_]+)`", skill_md.read_text(encoding="utf-8")))
        moved = {name for name in named if name.startswith("mcp__mcp_servers__")}
        assert moved <= new_server, (server["name"], moved - new_server)
        assert named - moved == {tool["full_name"] for tool in server["tools"]}, server["name"]
    for folder in (root / "skills").iterdir():
        assert not list(folder.rglob("*.yaml")) or folder.name == "__pycache__", f"MCP tools live in mcp_servers/, not {folder}"


def test_external_agents_call_only_servers_switched_on(client, regulations):
    """«Cho agent ngoài gọi» (owner, 2026-12-11): off, HTTP clients still initialize but neither list nor call tools;
    the app's own agent (protocol.handle in process, external=False) always can."""
    from app.core.mcp import routes

    assert client.post("/v1/mcp/servers", json={"name": "rieng"}).json()["external"] is False
    assert client.put("/v1/mcp/servers/rieng/tools/search_regulations", json={
        "description": "Tìm", "method": "POST", "endpoint": "/retrieval",
        "params": [{"name": "query", "type": "string", "required": True}]}).status_code == 200
    assert "result" in rpc(client, "rieng", "initialize", {"protocolVersion": "2025-06-18"}).json()
    for method, params in (("tools/list", None), ("tools/call", {"name": "search_regulations", "arguments": {"query": "x"}})):
        refused = rpc(client, "rieng", method, params).json()
        assert refused["error"]["code"] == protocol.NOT_ALLOWED and "Cho agent ngoài gọi" in refused["error"]["message"]
    inside = asyncio.run(protocol.handle("rieng", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, routes.forwarder(app)))
    assert [tool["name"] for tool in inside["result"]["tools"]] == ["search_regulations"]
    # switching on keeps title and description; an update without the field keeps the switch
    assert client.put("/v1/mcp/servers/rieng", json={"title": "Riêng", "external": True}).json()["external"] is True
    assert client.put("/v1/mcp/servers/rieng", json={"title": "Riêng 2"}).json()["external"] is True
    assert "result" in rpc(client, "rieng", "tools/list").json()


@pytest.mark.real_paths
def test_repo_servers_with_personal_data_start_switched_off():
    from pathlib import Path

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(catalog, "MCP_ROOT", Path(__file__).resolve().parents[2] / "mcp_servers")
        switched = {server["name"]: server["external"] for server in catalog.list_servers()}
    assert {name for name, on in switched.items() if on} == {
        "bk_agent", "student_qa", "student_requests", "document_reader"}
