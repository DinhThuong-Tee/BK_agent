"""The agent loop's decision prompts (app/core/agent/system_prompt.py, prompt_builder.py; docs/agent_main_path_plan.md 5c).

Golden copies: ``agent_decide_prompt_legacy.txt`` (the calendar loop's prompt, the one in use while AGENT_MAIN_PATH is
off: it changes only with the paid probe) and ``agent_system_prompt.txt`` (the main-path prompt). Regenerate with
``UPDATE_GOLDEN=1`` after a deliberate change (a SKILL.md description, an agent tool, the text in prompt_builder.py), as in
tests/structure/test_prompt_and_routes_golden.py.
"""
from __future__ import annotations

import dataclasses
import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.core.agent import prompt_builder
from app.core.agent import system_prompt
from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.core.clock import LOCAL_TZ
from app.core.mcp import catalog as mcp_catalog
from app.core.persona import personalization
from app.core.tasks.intent_schema import Intent
from tests.structure.test_prompt_and_routes_golden import GOLDEN, check

NOW = datetime(2026, 12, 3, 9, 30, tzinfo=LOCAL_TZ)


def main_path_prompt() -> str:
    return system_prompt.build_decision_prompt(NOW)


@pytest.fixture
def main_path(monkeypatch):
    monkeypatch.setattr(agent_tools, 'settings', dataclasses.replace(agent_tools.settings, agent_main_path=True))


def test_legacy_prompt_is_unchanged():
    check('agent_decide_prompt_legacy.txt', prompt_builder.LEGACY)


def test_main_path_prompt_golden(main_path):
    check('agent_system_prompt.txt', main_path_prompt())


def test_main_path_prompt_golden_needs_no_old_builtin_server(main_path, monkeypatch, tmp_path):
    """R15 (đợt 2): the tools only mcp_servers has take their description, input schema and order from the
    ``agent_prompt`` of their tool.yaml, not from the old built-in servers of the MCP tab: with none of those
    servers, the prompt is still the golden, byte for byte."""
    monkeypatch.setattr(mcp_catalog, 'MCP_ROOT', tmp_path)
    assert not mcp_catalog.list_servers()
    prompt = main_path_prompt()
    assert 'mcp__academic__get_gpa' in prompt
    check('agent_system_prompt.txt', prompt)
    assert prompt.encode('utf-8') == (GOLDEN / 'agent_system_prompt.txt').read_bytes()  # byte for byte


def test_main_path_prompt_holds_persona_skills_tools_and_date(main_path):
    text = main_path_prompt()
    # Hermes Agent's tiers: identity and guidance, the system message (protocol, tools), then what changes: the skills
    # index, the date and last the days table.
    sections = ['# Danh tính', '# Giới hạn và an toàn', '# Nhiệm vụ của lượt này', '## Danh mục tool', '# Các skill',
                'Hôm nay là 03/12/2026', '# Ngày\n- Thứ Hai 30/11/2026 (tuần này, đã qua)']
    assert [text.index(section) for section in sections] == sorted(text.index(section) for section in sections)
    assert '\n- student-qa · Hỏi đáp sinh viên (lệnh /hoi; tool: mcp__documents__search_regulations): ' in text
    assert '\n- timetable-lookup · Tra cứu thời khóa biểu (tool: mcp__timetable__read_timetable, mcp__timetable__read_portal_timetable, mcp__timetable__draft_portal_timetable_calendar, mcp__timetable__draft_portal_timetable_refresh, draft_timetable_file_refresh, export_class_calendar): ' in text
    assert '\n- wayfinding · Chỉ đường (tool: show_directions): ' in text  # not for the intent model, but has a tool
    # The index (Hermes Agent) keeps «Không dùng khi»; «Dùng khi» comes from skill_view, not the prompt.
    assert '\n  Không dùng khi:\n  - nhờ app làm việc' in text and 'Dùng khi:' not in text
    for entry in prompt_builder.skill_bridge.agent_skill_entries():
        assert 'Không dùng khi:' in agent_tools.skill_bridge.skill_document(entry['id'])
    for name in agent_tools.catalog():
        assert f'\n- {name}: ' in text


def test_main_path_prompt_carries_the_students_personal_block(main_path, monkeypatch):
    monkeypatch.setattr(personalization, 'prompt_block', lambda data=None: '# Về sinh viên\n- Gọi sinh viên là: An')
    text = main_path_prompt()
    assert text.index('# Các skill') < text.index('# Về sinh viên') < text.index('Hôm nay là 03/12/2026')
    assert '# Về sinh viên' not in prompt_builder.LEGACY


def sent_messages(monkeypatch) -> list:
    sent = []

    class Completions:
        def create(self, **kwargs):
            sent.append(kwargs['messages'])
            message = SimpleNamespace(content='{"tool": "finish", "arguments": {}}')
            return SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop', message=message)])

    client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    monkeypatch.setattr(agent_runtime.llm, 'make_client', lambda *args, **kwargs: client)
    monkeypatch.setattr(agent_runtime.llm, 'intent_models', lambda config: ['fake-model'])
    monkeypatch.setattr(agent_runtime.chat_store, 'put_state', lambda session, state: None)
    agent_runtime.run(object(), Intent(action='agent_run'), {'pending': None, 'history': []}, 'session',
                      datetime(2026, 12, 3, 9, 30, tzinfo=LOCAL_TZ), 'Quy định đầu ra tiếng anh?')
    return sent


def test_flag_off_sends_the_legacy_prompt_with_skills_and_catalog_in_the_context(monkeypatch):
    system, user = sent_messages(monkeypatch)[0]
    assert system['content'] == prompt_builder.LEGACY
    context = json.loads(user['content'])
    assert {'catalog', 'skills'} <= set(context)


def test_flag_on_sends_the_main_path_prompt_and_a_shorter_context(main_path, monkeypatch):
    system, user = sent_messages(monkeypatch)[0]
    assert system['content'].startswith('# Danh tính') and '## Danh mục tool' in system['content']
    context = json.loads(user['content'])
    assert not {'catalog', 'skills'} & set(context)
    assert context['goal'] == 'Quy định đầu ra tiếng anh?'


def test_the_days_block_names_each_weekday_of_this_week_and_the_next():
    block = prompt_builder.build_environment_hints(datetime.fromisoformat('2026-12-03T12:00:00+07:00')).splitlines()
    assert block[0] == '- Thứ Hai 30/11/2026 (tuần này, đã qua)' and len(block) == 14
    assert block[3] == '- Thứ Năm 03/12/2026 (hôm nay)' and block[4] == '- Thứ Sáu 04/12/2026 (tuần này)'
    assert '- Thứ Năm 10/12/2026 (tuần sau)' in block and block[-1] == '- Chủ nhật 13/12/2026 (tuần sau)'


def test_a_new_message_carries_the_keyword_rules_guess_as_a_hint(main_path, monkeypatch):
    """chat/route_hint.py (2026-12-25): the guess is data in the first message; nothing is chosen by it."""
    monkeypatch.setattr(agent_runtime.route_hint, 'suggested', lambda text: 'student-qa')
    context = json.loads(sent_messages(monkeypatch)[0][1]['content'])
    assert context['suggested_skill'] == 'student-qa' and context['goal'] == 'Quy định đầu ra tiếng anh?'
    monkeypatch.setattr(agent_runtime.route_hint, 'suggested', lambda text: None)
    assert 'suggested_skill' not in json.loads(sent_messages(monkeypatch)[0][1]['content'])
    assert '- suggested_skill chỉ là gợi ý' in main_path_prompt()
