"""MCP resources (a skill's SKILL.md and references/) and prompts (fixed wording, as the MCP tools to call):
docs/mcp_plan.md M5. Since đợt 2 (mcp_servers/DECISIONS.md D30) no server comes with the app: these are features of a
server.yaml the student writes by hand (``skill:``, ``prompts/``), tested here on such servers."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.chat import commands
from app.core.mcp import catalog, protocol
from app.main import app

ROOT = Path(__file__).resolve().parents[2]
HOI = """description: Như lệnh /hoi của BK-Agent - tra quy chế, trả lời có dẫn nguồn.
arguments:
- name: cau_hoi
  description: Câu hỏi về quy chế
  required: true
text: |-
  Trả lời câu hỏi về quy chế: «{cau_hoi}».
  Gọi tool mcp__student_qa__search_regulations với query là câu hỏi; chỉ trả lời từ các đoạn tool trả về.
"""


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Hand-written servers: two name a skill, one has a prompt naming its own tool, two have neither."""
    servers = {"wayfinding": "title: Chỉ đường\nskill: wayfinding\nexternal: false\n",
               "student_qa": "title: Hỏi đáp\nskill: student-qa\nexternal: true\n",
               "bk_memory": "title: Trí nhớ\n", "bk_agent": "title: BK\nexternal: true\n"}
    for name, head in servers.items():
        (tmp_path / name / "tools").mkdir(parents=True)
        (tmp_path / name / "server.yaml").write_text(head, encoding="utf-8")
    (tmp_path / "student_qa" / "tools" / "search_regulations.yaml").write_text(
        "description: Tìm đoạn quy chế\nmethod: POST\nendpoint: /retrieval\n"
        "params:\n- {name: query, type: string, required: true}\n", encoding="utf-8")
    (tmp_path / "student_qa" / "prompts").mkdir()
    (tmp_path / "student_qa" / "prompts" / "hoi.yaml").write_text(HOI, encoding="utf-8")
    monkeypatch.setattr(catalog, "MCP_ROOT", tmp_path)
    return TestClient(app)


def rpc(client, server, method, params=None):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, **({"params": params} if params is not None else {})}
    return client.post(f"/mcp/{server}", json=body).json()


def test_a_skill_server_offers_its_skill_md_and_references(client):
    """wayfinding is off for external agents: its documentation is still served (no student data)."""
    assert catalog.get_server("wayfinding")["external"] is False
    capabilities = rpc(client, "wayfinding", "initialize", {"protocolVersion": "2025-06-18"})["result"]["capabilities"]
    assert {"tools", "resources"} <= set(capabilities) and "prompts" not in capabilities
    listed = rpc(client, "wayfinding", "resources/list")["result"]["resources"]
    uris = {item["uri"] for item in listed}
    assert {"bk-agent://skill/wayfinding/SKILL.md", "bk-agent://skill/wayfinding/references/cau_hoi_mau.md"} <= uris
    assert not any("scripts/" in uri for uri in uris)  # the Skills page shows the code; MCP clients are not given it
    read = rpc(client, "wayfinding", "resources/read", {"uri": "bk-agent://skill/wayfinding/SKILL.md"})["result"]
    content = read["contents"][0]
    assert content["mimeType"] == "text/markdown"
    assert content["text"] == (ROOT / "skills" / "wayfinding" / "SKILL.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("uri", [
    "bk-agent://skill/student-qa/SKILL.md",  # another skill's file, through this server
    "bk-agent://skill/wayfinding/scripts/skill.py",
    "bk-agent://skill/wayfinding/../student_qa/SKILL.md",
    "file:///etc/passwd",
])
def test_only_the_skills_own_viewable_files_are_read(client, uri):
    assert rpc(client, "wayfinding", "resources/read", {"uri": uri})["error"]["code"] == protocol.RESOURCE_NOT_FOUND


def test_a_server_without_a_skill_has_no_resources(client):
    assert rpc(client, "bk_memory", "resources/list")["result"] == {"resources": []}
    capabilities = rpc(client, "bk_agent", "initialize", {})["result"]["capabilities"]
    assert "resources" not in capabilities and "prompts" not in capabilities


def test_prompts_fill_their_arguments(client):
    listed = rpc(client, "student_qa", "prompts/list")["result"]["prompts"]
    assert [item["name"] for item in listed] == ["hoi"]
    got = rpc(client, "student_qa", "prompts/get", {"name": "hoi", "arguments": {"cau_hoi": "điều kiện tốt nghiệp"}})
    text = got["result"]["messages"][0]["content"]["text"]
    assert "«điều kiện tốt nghiệp»" in text and "mcp__student_qa__search_regulations" in text
    for params in ({"name": "hoi"}, {"name": "hoi", "arguments": {"cau_hoi": "x", "x": "1"}}, {"name": "nope"}):
        assert rpc(client, "student_qa", "prompts/get", params)["error"]["code"] == protocol.INVALID_PARAMS


def test_a_prompt_names_only_tools_of_its_server(client):
    """/hoi is the only slash command left in the chat (owner, 2026-12-11); a hand-written prompt names tools that
    exist and fills every argument it declares. The app's own /hoi prompt went with the old student_qa server (D30)."""
    assert {command.name for command in commands.COMMANDS} == {"hoi"}
    servers = catalog.list_servers()
    tools = {tool["full_name"] for server in servers for tool in server["tools"]}
    prompts = {prompt["name"]: prompt for server in servers for prompt in server["prompts"]}
    for name, prompt in prompts.items():
        named = set(re.findall(r"mcp__[a-z0-9_]+", prompt["text"]))
        assert named and named <= tools, (name, named - tools)
        for argument in prompt["arguments"]:
            assert "{" + argument["name"] + "}" in prompt["text"], (name, argument["name"])
    assert not any(server["errors"] for server in servers)


def test_editing_a_server_on_the_page_keeps_its_skill(client, tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "MCP_ROOT", tmp_path)
    (tmp_path / "lich" / "tools").mkdir(parents=True)
    (tmp_path / "lich" / "server.yaml").write_text("title: Lịch\nskill: personal-calendar\n", encoding="utf-8")
    assert client.put("/v1/mcp/servers/lich", json={"title": "Lịch 2", "external": True}).json()["skill"] == "personal-calendar"
