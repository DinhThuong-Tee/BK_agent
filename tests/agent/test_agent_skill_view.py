"""Phase B of the skills layout (docs/bk_agent_progress.md, 2026-12-03): the agent loop sees each built-in skill's
id, name and summary and opens its SKILL.md, or a file under references/, with the read-only tool skill_view."""
from datetime import datetime
from unittest.mock import patch
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app import chat_store
from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.core.tasks.intent_schema import Intent
from app.core.tasks.task_agent import TaskAgent
from skills import registry

NOW = datetime.fromisoformat('2026-10-23T12:00:00+07:00')


def test_skill_view_is_a_read_only_tool_and_every_skill_is_indexed():
    entry = agent_tools.catalog()['skill_view']
    assert entry['terminal'] is False and set(entry['parameters']['properties']) == {'skill', 'file'}
    index = agent_tools.skill_index()
    assert [item['id'] for item in index] == [skill.id for skill in registry.SKILLS]
    assert all(item['summary'] and '\n' not in item['summary'] for item in index)


def test_skill_view_serves_the_description_and_body_of_skill_md():
    result = agent_tools.execute_read('skill_view', agent_tools.SkillView(skill='personal-calendar'), {}, NOW)
    assert result['file'] == 'SKILL.md' and result['truncated'] is False
    assert result['content'].startswith('Mô tả (khi nào dùng):\nTạo, đọc, sửa, xóa')
    assert 'Không dùng khi:' in result['content'] and '## Các bước' in result['content']
    assert '\n---\n' not in result['content']  # the front matter itself is not repeated
    assert result['files'] == ['references/cau_hoi_mau.md']
    examples = agent_tools.execute_read(
        'skill_view', agent_tools.SkillView(skill='personal-calendar', file='references/cau_hoi_mau.md'), {}, NOW)
    assert examples['content'].startswith('# Câu hỏi mẫu: Lịch cá nhân')


@pytest.mark.parametrize('arguments', [
    {'skill': 'not-a-skill'},
    {'skill': 'personal-calendar', 'file': '../../.env'},
    {'skill': 'personal-calendar', 'file': 'scripts/skill.py'},
    {'skill': 'personal-calendar', 'file': 'references/../SKILL.md'},
    {'skill': '../personal_calendar'},
])
def test_skill_view_reads_only_listed_skills_and_files(arguments):
    with pytest.raises(ValidationError):
        agent_tools.SkillView.model_validate(arguments)


def test_the_registry_refuses_names_outside_its_lists():
    with pytest.raises(KeyError):
        registry.skill_document('personal-calendar', '../SKILL.md')
    with pytest.raises(KeyError):
        registry.skill_document('user-uploaded-skill')
    assert registry.skill_files('user-uploaded-skill') == ()


def test_a_long_document_is_cut_and_says_so(monkeypatch):
    monkeypatch.setattr(agent_tools.skill_bridge, 'skill_document', lambda skill, file=None: 'x' * 9000)
    result = agent_tools.execute_read('skill_view', agent_tools.SkillView(skill='wayfinding'), {}, NOW)
    assert len(result['content']) == agent_tools.SKILL_VIEW_LIMIT and result['truncated'] is True


def test_the_loop_lists_skills_reads_one_and_does_not_show_it_to_the_student(tmp_path):
    contexts = []

    def decide(context, timeout):
        contexts.append(context)
        if not context['observations']:
            return agent_runtime.Decision(tool='skill_view', arguments={'skill': 'personal-calendar'})
        return agent_runtime.Decision(tool='finish', arguments={})

    session, state = str(uuid4()), {'pending': None, 'history': []}
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(agent_runtime, 'decide', side_effect=decide):
        result = agent_runtime.run(TaskAgent(), Intent(action='agent_run'), state, session, NOW, 'Lập kế hoạch ôn thi.')
    assert {item['id'] for item in contexts[0]['skills']} >= {'personal-calendar', 'student-qa'}
    observation = contexts[1]['observations'][-1]
    assert observation['tool'] == 'skill_view' and 'Các bước' in observation['result']['content']
    assert 'Các bước' not in result.answer and 'Dữ liệu đồ thị' not in result.answer
    assert result.task_status == 'needs_information'  # nothing read that the student can see


def test_step_title_names_the_skill():
    assert agent_runtime.tool_title('skill_view', {'skill': 'wayfinding'}) == 'Đọc hướng dẫn skill wayfinding'
    assert agent_runtime.found('skill_view', {'file': 'references/cau_hoi_mau.md'}) == 'Đã đọc references/cau_hoi_mau.md'
