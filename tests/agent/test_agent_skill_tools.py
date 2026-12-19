"""Agent tools declared by skills (Skill.agent_tools; docs/agent_main_path_plan.md 5b)."""
from __future__ import annotations

import dataclasses
from datetime import datetime

import pytest

from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.core.skills.api import AgentTool, Skill, ToolArguments
from skills import registry
from app.skill_runtime.academic_progress import agent_tools as progress_tools
from app.skill_runtime.custom_skills import agent_tools as user_skill_tools
from app.skill_runtime.timetable_lookup import agent_tools as timetable_tools

NOW = datetime.fromisoformat('2026-12-03T12:00:00+07:00')
# The skills' reading tools in catalogue order (skills/registry.py), skill_view, the drafting tools, ask, finish.
TODAY = ['search_regulations', 'read_schedule', 'find_free_slots', 'read_graph', 'skill_view', 'draft_calendar',
         'ask', 'finish']
MAIN_PATH = {'read_timetable', 'read_portal_timetable', 'estimate_progress', 'list_user_skills'}
MAIN_PATH_DRAFTS = {'draft_calendar_change', 'draft_registration', 'draft_portal_timetable_calendar', 'draft_portal_timetable_refresh', 'draft_timetable_file_refresh', 'export_class_calendar', 'draft_save_marks',
                    'show_directions', 'open_request_form', 'compose_message', 'open_projects',
                    'open_connections', 'use_user_skill', 'open_skills', 'show_waiting_draft'}


@pytest.fixture
def main_path(monkeypatch):
    monkeypatch.setattr(agent_tools, 'settings', dataclasses.replace(agent_tools.settings, agent_main_path=True))


def test_flag_off_offers_the_tools_of_before():
    assert list(agent_tools.catalog()) == TODAY
    assert not (MAIN_PATH | MAIN_PATH_DRAFTS) & set(agent_tools.catalog())
    assert agent_tools.find('read_timetable') is None


def test_flag_on_adds_the_main_path_tools(main_path):
    # The tools the server mcp_servers also has carry their sub-server's name, mcp__<server>__<tool>
    # (app/core/agent/mcp_tools.py).
    catalog = {name.split('__', 2)[2] if name.startswith('mcp__') else name: entry
               for name, entry in agent_tools.catalog().items()}
    assert MAIN_PATH | MAIN_PATH_DRAFTS <= set(catalog)
    # skill_view, then the drafting tools and ask_user/finish: the terminal tools stay last (no plain ask)
    assert 'ask' not in catalog
    assert list(catalog)[-20:] == ['skill_view', 'draft_calendar', 'draft_calendar_change', 'draft_google_copy',
                                   'draft_registration', 'draft_portal_timetable_calendar', 'draft_portal_timetable_refresh',
                                   'draft_timetable_file_refresh', 'export_class_calendar', 'show_directions',
                                   'open_request_form', 'compose_message', 'draft_save_marks', 'show_waiting_draft', 'open_projects',
                                   'open_connections', 'use_user_skill', 'open_skills', 'ask_user', 'finish']
    for name in MAIN_PATH:
        assert catalog[name]['terminal'] is False and catalog[name]['parameters']['type'] == 'object'
    assert all(catalog[name]['terminal'] for name in MAIN_PATH_DRAFTS)


def test_skill_tools_refuse_unknown_arguments(main_path):
    with pytest.raises(ValueError):
        agent_tools.find('estimate_progress').arguments.model_validate({'student_id': '2023'})
    with pytest.raises(ValueError):
        agent_tools.find('read_timetable').arguments.model_validate({'query': ''})


def test_read_timetable_runs_the_tkb_lookup(main_path, monkeypatch):
    monkeypatch.setattr(timetable_tools.lookup, 'answer', lambda query: (f'TKB của {query}', 'done'))
    args = agent_tools.find('read_timetable').arguments(query='IT3080 thứ 3')
    result = agent_tools.execute_read('read_timetable', args, {}, NOW)
    assert result == {'found': True, 'text': 'TKB của IT3080 thứ 3'}
    assert agent_tools.render_result('read_timetable', result) == 'TKB của IT3080 thứ 3'
    assert agent_runtime.tool_title('read_timetable', {'query': 'IT3080 thứ 3'}) == 'Tra thời khóa biểu: “IT3080 thứ 3”'
    assert agent_runtime.found('read_timetable', result) == 'Có lớp phù hợp'


def test_estimate_progress_uses_saved_grades_only(main_path, monkeypatch):
    monkeypatch.setattr(progress_tools.progress, 'answer', lambda: ('Chưa có điểm nào', 'needs_information'))
    monkeypatch.setattr(progress_tools.portal_summary, 'command_answer',
                        lambda: pytest.fail('the tool must not open the QLĐT window'))
    result = agent_tools.execute_read('estimate_progress', agent_tools.find('estimate_progress').arguments(), {}, NOW)
    assert result == {'found': False, 'text': 'Chưa có điểm nào'}
    assert agent_runtime.found('estimate_progress', result) == 'Chưa đủ dữ kiện'


def test_list_user_skills_shows_names_and_cuts_descriptions(main_path, monkeypatch):
    monkeypatch.setattr(user_skill_tools, 'enabled_skill_metadata',
                        lambda: [{'id': 'study-plan', 'name': 'Lập kế hoạch', 'description': 'x' * 900, 'activation': []}])
    result = agent_tools.execute_read('list_user_skills', agent_tools.find('list_user_skills').arguments(), {}, NOW)
    assert result['skills'][0]['description'] == 'x' * user_skill_tools.DESCRIPTION_CHARS
    assert set(result['skills'][0]) == {'id', 'name', 'description'}
    assert 'Lập kế hoạch (`study-plan`)' in agent_tools.render_result('list_user_skills', result)
    assert agent_runtime.found('list_user_skills', result) == '1 skill'


def test_the_loop_runs_a_skill_tool_and_answers_from_its_result(main_path, monkeypatch):
    monkeypatch.setattr(timetable_tools.lookup, 'answer', lambda query: ('| IT3080 | Thứ 3 |', 'done'))
    from app.core.agent import answer as agent_answer
    from app.core.tasks.helpers import reply
    # The main path's answer step (tests/agent/test_agent_answer.py): here it echoes the shown results.
    monkeypatch.setattr(agent_answer, 'write', lambda goal, results, attachment='', **_: reply('\n'.join(results), 'done', links=[]))
    decisions = iter([agent_runtime.Decision(tool='read_timetable', arguments={'query': 'IT3080'}),
                      agent_runtime.Decision(tool='finish')])
    monkeypatch.setattr(agent_runtime, 'decide', lambda context, timeout: next(decisions))
    monkeypatch.setattr(agent_runtime.chat_store, 'put_state', lambda session, state: None)
    from app.core.tasks.intent_schema import Intent
    state = {'pending': None, 'history': []}
    result = agent_runtime.run(object(), Intent(action='agent_run'), state, 'session', NOW, 'TKB lớp IT3080')
    assert result.task_status == 'done' and '| IT3080 | Thứ 3 |' in result.answer
    assert state['agent_run']['trace'][0]['tool'] == 'read_timetable'


def test_engine_names_cannot_be_taken_by_a_skill(monkeypatch):
    clash = AgentTool(name='finish', description='x', arguments=ToolArguments, run=lambda args: {},
                      title=lambda arguments: 'x', found=lambda result: '', render=lambda result: '')
    monkeypatch.setattr(agent_tools.skill_bridge, 'agent_tools', lambda: (clash,))
    with pytest.raises(RuntimeError, match='finish'):
        agent_tools.catalog()


def _tool(name, arguments=ToolArguments, main_path_only=False):
    return AgentTool(name=name, description='x', arguments=arguments, run=lambda args: {},
                     title=lambda arguments: 'x', found=lambda result: '', render=lambda result: '',
                     main_path_only=main_path_only)


@pytest.mark.parametrize('skill, message', [
    (Skill(id='twice', name='x', description='x', handler='x', agent_tools=(_tool('read_graph'),)), 'read_graph'),
    (Skill(id='loose', name='x', description='x', handler='x', agent_tools=(_tool('loose', arguments=dict),)),
     'ToolArguments'),
    (Skill(id='command-only', name='x', description='x', handler='x', model_invocable=False,
           agent_tools=(_tool('early'),)), 'main_path_only'),
    (Skill(id='drafts-and-answers', name='x', description='x', handler='x',
           agent_tools=(dataclasses.replace(_tool('both'), drafts=True, answer=lambda goal, arguments, attachment: None),)),
     'cannot write the answer'),
])
def test_validate_refuses_bad_agent_tools(monkeypatch, skill, message):
    monkeypatch.setattr(registry, 'SKILLS', (*registry.SKILLS, skill))
    monkeypatch.setattr(registry, 'BY_ID', {**registry.BY_ID, skill.id: skill})
    with pytest.raises(registry.RegistryError, match=message):
        registry.validate()


def test_command_only_skills_offer_tools_only_on_the_main_path():
    for skill in registry.SKILLS:
        if not skill.model_invocable:
            assert all(tool.main_path_only for tool in skill.agent_tools), skill.id


def test_the_calendar_tools_belong_to_personal_calendar():
    # 5d: the engine keeps only skill_view, ask (ask_user on the main path) and finish; the calendar trio is the skill's (Skill.agent_tools).
    assert set(agent_tools.TOOLS) == {'skill_view', 'ask', 'ask_user', 'finish'}
    assert 'ask_user' not in agent_tools.catalog() and agent_tools.find('ask_user') is None  # flag off: plain ask
    owners = {tool.name: skill.id for skill in registry.SKILLS for tool in skill.agent_tools}
    assert {owners[name] for name in ('read_schedule', 'find_free_slots', 'draft_calendar')} == {'personal-calendar'}
    catalog = agent_tools.catalog()
    assert catalog['draft_calendar']['terminal'] and not catalog['find_free_slots']['terminal']
    assert agent_tools.drafts('draft_calendar') and not agent_tools.shows_result('draft_calendar')
    assert agent_tools.render_result('draft_calendar', {'slots': []}) == ''


def test_a_context_tool_keeps_its_data_in_the_runs_scratch(monkeypatch):
    from app.skill_runtime.personal_calendar import agent_data as calendar_data
    from app.skill_runtime.personal_calendar import agent_tools as calendar_tools
    monkeypatch.setattr(calendar_data, 'schedule_snapshot', lambda args: [])
    run = {}
    args = calendar_tools.FreeSlots(from_day='2026-12-04', to_day='2026-12-04', duration_minutes=60,
                                    window_start='18:00', window_end='20:00')
    result = agent_tools.execute_read('find_free_slots', args, run, NOW)
    assert set(run['scratch']['slots']) == {slot['slot_id'] for slot in result['slots']}
    assert run['scratch']['slot_scope'] == 'local' and 'slots' not in run  # only under scratch
    assert agent_runtime.tool_title('find_free_slots', args.model_dump(mode='json')) ==         'Tìm giờ trống 04/12–04/12, buổi 60 phút (trên máy)'


def test_read_schedule_reads_google_when_connected_even_with_scope_local(monkeypatch, tmp_path):
    from app.skill_runtime.connections import google_calendar
    from app.skill_runtime.personal_calendar import agent_data as calendar_data
    from app.skill_runtime.personal_calendar import agent_tools as calendar_tools
    token = tmp_path / 'token.bin'
    monkeypatch.setattr(google_calendar, 'TOKEN_FILE', token)
    seen = []
    event = {'id': 'g', 'title': 'Đi làm', 'start': '2026-12-16T08:00:00+07:00', 'end': '2026-12-16T08:30:00+07:00'}
    monkeypatch.setattr(calendar_data, 'schedule_snapshot', lambda args: seen.append(args.scope) or [event])
    args = calendar_tools.DateRange(from_day='2026-12-15', to_day='2026-12-31')
    # Not connected: this computer only.
    assert 'Google' not in agent_tools.execute_read('read_schedule', args, {}, NOW)['coverage'] and seen == ['local']
    token.write_bytes(b'x')
    result = agent_tools.execute_read('read_schedule', args, {}, NOW)
    assert seen[-1] == 'all' and 'lịch Google Calendar đã kết nối' in result['coverage'] and result['events'] == [event]
    assert agent_runtime.tool_title('read_schedule', args.model_dump(mode='json')).endswith('(máy và Google)')

    # Google fails: the saved calendar is still shown, with a note that Google was not read.
    def snapshot(args):
        if args.scope == 'all':
            raise RuntimeError('offline')
        return []
    monkeypatch.setattr(calendar_data, 'schedule_snapshot', snapshot)
    result = agent_tools.execute_read('read_schedule', args, {}, NOW)
    assert result['events'] == [] and 'Không đọc được lịch Google' in result['coverage']