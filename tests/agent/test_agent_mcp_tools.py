"""The agent loop's tools as MCP tools (docs/mcp_plan.md M4; app/core/agent/mcp_tools.py, app/core/mcp/client.py)."""
from __future__ import annotations

import dataclasses
import re
from datetime import datetime
from pathlib import Path

import pytest

from app.core.agent import mcp_tools, prompt_builder
from app.core.agent import tools as agent_tools
from app.core.clock import LOCAL_TZ
from app.core.mcp import catalog as mcp_catalog
from app.core.mcp import client as mcp_client
from app.core.mcp import routes as mcp_routes
from app.core.skills.api import ToolRetry

REPO_SERVERS = Path(__file__).resolve().parents[2] / 'mcp_servers'
NOW = datetime(2026, 12, 10, 9, 0, tzinfo=LOCAL_TZ)


@pytest.fixture
def main_path(monkeypatch):
    monkeypatch.setattr(agent_tools, 'settings', dataclasses.replace(agent_tools.settings, agent_main_path=True))
    monkeypatch.setattr(mcp_catalog, 'MCP_ROOT', REPO_SERVERS)


@pytest.fixture
def attached():
    from app.main import app
    mcp_client.attach(mcp_routes.forwarder(app))
    yield
    mcp_client.attach(mcp_routes.forwarder(app))  # app/main.py's own forward, as at import


def test_tools_with_a_twin_carry_their_mcp_name_and_keep_running_in_process(main_path):
    catalog = agent_tools.catalog()
    assert 'mcp__student_qa__search_regulations' in catalog and 'search_regulations' not in catalog
    assert 'mcp__personal_calendar__find_free_slots' in catalog
    # A drafting twin still ends at the chat's card (in process), never on the MCP page.
    assert agent_tools.drafts('mcp__academic_registration__draft_registration')
    assert agent_tools.drafts('mcp__personal_calendar__draft_calendar_change')
    # A tool with no MCP twin keeps its name: the chat cards, and mail is never an MCP tool.
    for name in ('draft_calendar', 'show_directions', 'open_request_form', 'compose_message', 'show_waiting_draft'):
        assert name in catalog
    assert not any('mail' in name for name in catalog)
    # A trace kept from before the MCP names still finds its tool.
    assert agent_tools.skill_tool('read_schedule') is agent_tools.skill_tool('mcp__personal_calendar__read_schedule')


def test_legacy_path_keeps_the_plain_names(monkeypatch):
    monkeypatch.setattr(mcp_catalog, 'MCP_ROOT', REPO_SERVERS)
    assert not any(name.startswith('mcp__') for name in agent_tools.catalog())


def test_mcp_only_tools_are_reading_ones_of_the_builtin_servers(main_path):
    only = [name for name, tool in agent_tools.skill_tools().items()
            if name.startswith('mcp__') and isinstance(tool.arguments, type) and issubclass(tool.arguments, mcp_tools.McpArguments)]
    assert 'mcp__bk_agent__school_week' in only and 'mcp__wayfinding__next_class' in only
    for name in only:
        server, tool = mcp_tools.split(name)
        entry = mcp_catalog.get_tool(server, tool)
        assert mcp_client.reads(entry), name
        assert (server, tool) not in mcp_tools.EXCLUDED
    assert not any(name.startswith('mcp__bk_memory__') for name in only)  # no skill: the memory tool reads it
    for server, tool in mcp_tools.EXCLUDED:  # the exclusions name tools that exist
        assert mcp_catalog.get_tool(server, tool) is not None
    # The model sees the tool's MCP inputSchema.
    schema = agent_tools.catalog()['mcp__bk_agent__school_week']['parameters']
    assert set(schema['properties']) == {'day'}


def test_every_mcp_name_in_the_protocol_is_in_the_catalogue(main_path):
    named = set(re.findall(r'mcp__\w+?__\w+', prompt_builder.PROTOCOL))
    assert named and named <= set(agent_tools.catalog())


def test_an_mcp_only_tool_runs_through_the_apps_own_mcp_client(main_path, attached):
    args = agent_tools.find('mcp__bk_agent__school_week').arguments.model_validate({'day': '2026-12-10'})
    result = agent_tools.execute_read('mcp__bk_agent__school_week', args, {}, NOW)
    assert result['text'] and 'tuần' in result['text'].lower()
    assert agent_tools.render_result('mcp__bk_agent__school_week', result) == result['text']
    assert agent_tools.shows_result('mcp__bk_agent__school_week')
    # A refused argument is a ToolRetry: the model reads why and chooses again.
    bad = agent_tools.find('mcp__bk_agent__school_week').arguments.model_validate({'day': 5})
    with pytest.raises(ToolRetry):
        agent_tools.execute_read('mcp__bk_agent__school_week', bad, {}, NOW)


def test_the_client_never_calls_a_drafting_tool(main_path, attached):
    with pytest.raises(KeyError):
        mcp_client.call('personal_calendar', 'draft_calendar_change', {})


def test_owner_maps_both_kinds_to_their_skill(main_path):
    assert agent_tools.owner('mcp__personal_calendar__read_schedule') == 'personal-calendar'
    assert agent_tools.owner('draft_calendar') == 'personal-calendar'
    assert agent_tools.owner('mcp__wayfinding__next_class') == 'wayfinding'
    assert agent_tools.owner('mcp__bk_agent__school_week') is None
    assert agent_tools.owner('finish') is None


def test_the_portal_reads_are_verbatim_and_other_mcp_only_tools_are_not(main_path):
    tools = agent_tools.skill_tools()
    for name in ('get_marks', 'get_gpa', 'get_program'):
        assert tools[f'mcp__academic_progress__{name}'].verbatim, name
    assert not tools['mcp__bk_agent__school_week'].verbatim
    assert not tools['mcp__wayfinding__next_class'].verbatim
