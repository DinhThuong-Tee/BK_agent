"""The registry: a good tool loads; a bad manifest leaves that tool out (runtime) or fails the start (strict)."""
from __future__ import annotations

from dataclasses import replace

import pytest

from mcp_servers.core.config import Config
from mcp_servers.core.registry import RegistryError, load


def test_a_good_tool_loads(config, add_tool) -> None:
    add_tool("echo")
    registry = load(config, env={})
    assert registry.names() == ["echo"] and registry.rejected == {}
    tool = registry.get("echo")
    assert tool.inside.run({"text": "a"}, type("C", (), {"dry_run": False})()) == {"echo": "a", "dry_run": False}
    assert tool.timeout_s == 2


def test_timeouts_are_capped_and_drafts_have_their_own_cap(config, add_tool) -> None:
    """A read stops at max_timeout_s; a drafting tool waits for the student (approval, «Tiếp tục») up to its own cap."""
    add_tool("long_read", timeout_s=5000)
    add_tool("long_draft", timeout_s=5000, approval="draft", data="owner", annotations={"readOnlyHint": False})
    add_tool("short_draft", timeout_s=240, approval="draft", data="owner", annotations={"readOnlyHint": False})
    registry = load(config, env={})
    assert registry.get("long_read").timeout_s == config.max_timeout_s == 600
    assert registry.get("long_draft").timeout_s == config.max_draft_timeout_s == 3600
    assert registry.get("short_draft").timeout_s == 240


@pytest.mark.parametrize("changes, reason", [
    ({"description": None}, "description"),
    ({"inputSchema": None}, "inputSchema"),
    ({"endpoint": None}, "endpoint"),
    ({"unknown_field": 1}, "unknown_field"),
    ({"name": "other"}, "khác tên thư mục"),
    ({"inputSchema": {"type": "object", "properties": {}}}, "additionalProperties: false"),
    ({"inputSchema": {"type": "array", "additionalProperties": False}}, "type: object"),
    ({"inputSchema": {"type": "object", "properties": {"a": {"type": "nope"}}, "additionalProperties": False}},
     "JSON Schema 2020-12"),
    ({"outputSchema": {"type": 5}}, "outputSchema"),
    ({"endpoint": {"method": "POST", "path": "/v1/x"}}, "endpoint.path"),
    ({"handler": "handler:missing"}, "không phải hàm"),
    ({"env_required": ["MCP_TEST_SECRET"]}, "thiếu biến môi trường MCP_TEST_SECRET"),
    ({"supports_dry_run": True}, "dry_run"),
    ({"approval": "draft"}, "readOnlyHint"),
    ({"skills": ["Not A Skill"]}, "id skill"),
    ({"agent_prompt": {"order": 0, "description": "x", "inputSchema": {"type": "object"}, "extra": 1}}, "extra"),
    ({"agent_prompt": {"order": -1, "description": "x", "inputSchema": {"type": "object"}}}, "order"),
    ({"agent_prompt": {"order": 0, "description": "x", "inputSchema": {"type": "array"}}}, "agent_prompt.inputSchema"),
])
def test_a_bad_manifest_leaves_only_that_tool_out(config, add_tool, changes, reason) -> None:
    add_tool("good")
    add_tool("bad", **changes)
    registry = load(config, env={})
    assert registry.names() == ["good"]
    assert any(reason in line for line in registry.rejected["bad"]), registry.rejected


def test_agent_prompt_loads_and_stays_out_of_tools_list(config, add_tool) -> None:
    """``agent_prompt`` (đợt 2, DECISIONS.md D28) is for the app's agent loop only: outside agents see ``description``."""
    from mcp_servers.core import protocol

    add_tool("echo", agent_prompt={"order": 3, "description": "Mô tả cho vòng agent.",
                                   "inputSchema": {"type": "object", "properties": {}}})
    registry = load(config, env={})
    assert registry.rejected == {} and registry.get("echo").manifest.agent_prompt.order == 3
    entry = protocol.tool_entry(registry.get("echo"))
    assert "agent_prompt" not in entry and "Mô tả cho vòng agent." not in str(entry)
    assert "Mô tả cho vòng agent." not in protocol.instructions(registry)


def test_bad_names_and_files(config, add_tool, tools_dir) -> None:
    add_tool("a__b")
    add_tool("broken", raw_yaml="name: [")
    add_tool("crash", code="raise RuntimeError('boom')")
    (tools_dir / "test" / "empty").mkdir()
    registry = load(config, env={})
    assert registry.names() == []
    assert "snake_case" in registry.rejected["a__b"][0]
    assert "không đọc được" in registry.rejected["broken"][0]
    assert "RuntimeError: boom" in registry.rejected["crash"][0]
    assert registry.rejected["empty"] == ["thiếu tool.yaml"]


def test_duplicate_endpoint_is_rejected(config, add_tool) -> None:
    add_tool("first")
    add_tool("second", endpoint={"method": "POST", "path": "/tools/first"})
    registry = load(config, env={})
    assert registry.names() == ["first"]
    assert "trùng" in registry.rejected["second"][0]


def test_env_required_present_and_template_skipped(config, add_tool, tools_dir) -> None:
    add_tool("secret_user", env_required=["MCP_TEST_SECRET"])
    (tools_dir / "_template").mkdir()
    registry = load(config, env={"MCP_TEST_SECRET": "x"})
    assert registry.names() == ["secret_user"] and registry.rejected == {}


def test_tools_sit_in_the_folder_of_a_sub_server(config, add_tool, tools_dir) -> None:
    """S11–S14 (owner, 2026-12-18): tools/<server>/<tool>/, the server one of servers.yaml; a tool's name is unique
    across sub-servers (its endpoint /tools/<tool> is)."""
    add_tool("echo")
    add_tool("near", server="other")
    add_tool("lost", server="nowhere")
    add_tool("twin", server="other")
    add_tool("twin", endpoint={"method": "POST", "path": "/tools/twin_again"})  # other/ is read first
    (tools_dir / "flat").mkdir()
    (tools_dir / "flat" / "tool.yaml").write_text("name: flat\n", encoding="utf-8")
    registry = load(config, env={})
    assert registry.names() == ["echo", "near", "twin"]
    assert registry.get("echo").server == "test" and registry.get("twin").server == "other"
    assert registry.servers() == {"other": ["near", "twin"], "test": ["echo"]}
    assert [tool.name for tool in registry.of("other")] == ["near", "twin"] and len(registry.of(None)) == 3
    assert "không phải server con" in registry.rejected["lost"][0]
    assert "phải nằm trong thư mục tool" in registry.rejected["flat"][0]
    assert "trùng với tool ở server con «other»" in registry.rejected["twin"][0]


def test_strict_mode_fails_the_start(config, add_tool) -> None:
    add_tool("good")
    add_tool("bad", name="other")
    with pytest.raises(RegistryError, match="bad"):
        load(replace(config, strict=True), env={})


def test_the_repo_tools_load_strictly() -> None:
    """CI: every tool folder of the repo is valid (tools/_template is not a tool)."""
    registry = load(replace(Config(), strict=True))
    assert "ping" in registry.names()
