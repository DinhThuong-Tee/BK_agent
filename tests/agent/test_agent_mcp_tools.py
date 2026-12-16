"""The agent loop's tools as MCP tools of the server mcp_servers (docs/mcp_server_plan.md bước 4h;
app/core/agent/mcp_tools.py, app/core/mcp/server_link.py). tests/conftest.py puts the server in this process."""
from __future__ import annotations

import dataclasses
import re
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from app.core.agent import mcp_tools, prompt_builder
from app.core.agent import tools as agent_tools
from app.core.clock import LOCAL_TZ
from app.core.mcp import catalog as mcp_catalog
from app.core.mcp import server_link
from app.core.skills.api import ToolRetry
from mcp_servers.core import switches

REPO_SERVERS = Path(__file__).resolve().parents[2] / 'mcp_servers'
NOW = datetime(2026, 12, 10, 9, 0, tzinfo=LOCAL_TZ)
ON_SERVER = {'read_timetable', 'read_portal_timetable', 'read_graph', 'estimate_progress', 'list_user_skills'}
SERVER = 'mcp__mcp_servers__'


@pytest.fixture
def main_path(monkeypatch):
    monkeypatch.setattr(agent_tools, 'settings', dataclasses.replace(agent_tools.settings, agent_main_path=True))
    monkeypatch.setattr(mcp_catalog, 'MCP_ROOT', REPO_SERVERS)  # the old built-in servers are there, and stay out


def _on_server(tool) -> bool:
    return tool.run.__qualname__.startswith('on_server')


def test_tools_with_a_twin_carry_the_servers_name(main_path):
    catalog = agent_tools.catalog()
    assert f'{SERVER}search_regulations' in catalog and 'search_regulations' not in catalog
    assert f'{SERVER}find_free_slots' in catalog
    # A drafting twin still ends at the chat's card (in process), never on the MCP page.
    assert agent_tools.drafts(f'{SERVER}draft_registration')
    assert agent_tools.drafts(f'{SERVER}draft_calendar_change')
    # A tool with no MCP twin keeps its name: the chat cards, and mail is never an MCP tool.
    for name in ('draft_calendar', 'show_directions', 'open_request_form', 'compose_message', 'show_waiting_draft'):
        assert name in catalog
    assert not any('mail' in name for name in catalog)
    # The old built-in servers (mcp_servers/<skill folder>/) are for outside clients only.
    assert all(name.startswith(SERVER) or not name.startswith('mcp__') for name in catalog)
    # A trace kept from before the MCP names still finds its tool.
    assert agent_tools.skill_tool('read_schedule') is agent_tools.skill_tool(f'{SERVER}read_schedule')


def test_legacy_path_keeps_the_plain_names(monkeypatch):
    monkeypatch.setattr(mcp_catalog, 'MCP_ROOT', REPO_SERVERS)
    assert not any(name.startswith('mcp__') for name in agent_tools.catalog())


def test_plain_reads_run_on_the_server_and_the_rest_in_process(main_path):
    tools = agent_tools.skill_tools()
    assert {name.removeprefix(SERVER) for name, tool in tools.items() if _on_server(tool)} == ON_SERVER
    # The scratch and the turn's time (find_free_slots -> draft), the regulations' prefetch and answer, the drafts.
    for name in ('read_schedule', 'find_free_slots', 'reminder_channels', 'search_regulations', 'draft_calendar_change'):
        assert not _on_server(tools[SERVER + name]), name
    # The server takes every argument the skill's tool lets the model write.
    for name in ON_SERVER:
        schema = server_link.manifests()[name]['inputSchema']
        assert set(tools[SERVER + name].arguments.model_json_schema().get('properties', {})) <= set(schema['properties'])


def test_a_twin_on_the_server_gives_what_the_skills_own_run_gave(main_path):
    from app.core.skills import bridge as skill_bridge
    own = next(tool for tool in skill_bridge.agent_tools() if tool.name == 'read_graph')
    served = agent_tools.find(f'{SERVER}read_graph')
    args = served.arguments.model_validate({'query': 'MI1114'})
    result, before = agent_tools.execute_read(f'{SERVER}read_graph', args, {}, NOW), own.run(args)
    assert {key: result[key] for key in before} == before  # the server adds the result's ``text``
    assert agent_tools.render_result(f'{SERVER}read_graph', result) == own.render(before)


def test_mcp_only_tools_are_the_servers_reading_ones(main_path):
    tools = agent_tools.skill_tools()
    only = [name for name, tool in tools.items() if isinstance(tool.arguments, type)
            and issubclass(tool.arguments, mcp_tools.McpArguments)]
    assert f'{SERVER}school_week' in only and f'{SERVER}next_class' in only
    manifests = server_link.manifests()
    for name in only:
        tool = name.removeprefix(SERVER)
        assert manifests[tool].get('approval', 'none') == 'none' and tool not in mcp_tools.EXCLUDED, name
    assert mcp_tools.EXCLUDED <= set(manifests)  # the exclusions name tools that exist
    assert not set(only) & {SERVER + name for name in mcp_tools.EXCLUDED}
    # The model sees the tool's inputSchema.
    assert set(agent_tools.catalog()[f'{SERVER}school_week']['parameters']['properties']) == {'day'}


def test_every_mcp_name_in_the_protocol_is_in_the_catalogue(main_path):
    named = set(re.findall(r'mcp__\w+?__\w+', prompt_builder.PROTOCOL))
    assert named and named <= set(agent_tools.catalog())


def test_an_mcp_only_tool_runs_on_the_server(main_path):
    args = agent_tools.find(f'{SERVER}school_week').arguments.model_validate({'day': '2026-12-10'})
    result = agent_tools.execute_read(f'{SERVER}school_week', args, {}, NOW)
    assert result['text'] and 'tuần' in result['text'].lower()
    assert agent_tools.render_result(f'{SERVER}school_week', result) == result['text']
    assert agent_tools.shows_result(f'{SERVER}school_week')
    # A refused argument is a ToolRetry: the model reads why and chooses again.
    bad = agent_tools.find(f'{SERVER}school_week').arguments.model_validate({'day': 5})
    with pytest.raises(ToolRetry):
        agent_tools.execute_read(f'{SERVER}school_week', bad, {}, NOW)


def test_the_students_switches_do_not_stop_the_apps_own_calls(main_path, monkeypatch):
    monkeypatch.setattr(switches, 'is_on', lambda root, name: False)
    args = agent_tools.find(f'{SERVER}estimate_progress').arguments.model_validate({})
    assert isinstance(agent_tools.execute_read(f'{SERVER}estimate_progress', args, {}, NOW), dict)
    # Without the app's key the server takes the call for an outside agent's, and the switch stops it.
    monkeypatch.setattr(server_link, 'KEY', 'x' * 43)
    assert server_link.call('estimate_progress', {})['code'] == 'PERMISSION_DENIED'


def test_the_server_down_is_a_retry_the_model_reports(main_path, monkeypatch):
    def refuse(request):
        raise httpx.ConnectError('refused')

    monkeypatch.setitem(server_link._state, 'client', httpx.Client(base_url=server_link.URL,
                                                                    transport=httpx.MockTransport(refuse)))
    for name, arguments in (('school_week', {'day': '2026-12-10'}), ('read_graph', {'query': ''})):
        args = agent_tools.find(SERVER + name).arguments.model_validate(arguments)
        with pytest.raises(ToolRetry, match='chưa chạy'):
            agent_tools.execute_read(SERVER + name, args, {}, NOW)


def test_owner_maps_both_kinds_to_their_skill(main_path):
    assert agent_tools.owner(f'{SERVER}read_schedule') == 'personal-calendar'
    assert agent_tools.owner('draft_calendar') == 'personal-calendar'
    assert agent_tools.owner(f'{SERVER}next_class') == 'wayfinding'
    assert agent_tools.owner(f'{SERVER}school_week') is None
    assert agent_tools.owner('finish') is None


def test_the_portal_reads_are_verbatim_and_other_mcp_only_tools_are_not(main_path):
    tools = agent_tools.skill_tools()
    for name in ('get_marks', 'get_gpa', 'get_program'):
        assert tools[SERVER + name].verbatim, name
    assert not tools[f'{SERVER}school_week'].verbatim
    assert not tools[f'{SERVER}next_class'].verbatim


def test_the_model_sees_what_it_saw_before_only_renamed(main_path):
    # Bước 4h changes the names only: an MCP-only tool keeps the old built-in server's description and schema, in its
    # order (the tool.yaml's «Dùng khi …» text drew other skills' questions in the paid eval of 2026-12-16).
    old = {tool['name']: tool for server in mcp_catalog.list_servers() if server['builtin'] for tool in server['tools']}
    catalog = agent_tools.catalog()
    for name in ('find_place', 'get_program', 'classes_on', 'school_week'):
        assert catalog[SERVER + name]['description'] == old[name]['description'], name
    assert 'Dùng khi' not in catalog[f'{SERVER}find_place']['description']
