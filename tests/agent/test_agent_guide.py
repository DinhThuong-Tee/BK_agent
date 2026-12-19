"""A skill that is steps only (``Skill.agent_guide``: exam-planning): the decision model sees it, and the answer model
gets its steps once the run opened it, so it can write the plan; other turns send what they always did."""
import dataclasses
from types import SimpleNamespace

import pytest

from app.core.agent import answer as agent_answer
from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.core.memory import context as memory_context
from skills import registry


def opened(skill):
    return {'tool': 'skill_view', 'result': {'skill': skill, 'file': 'SKILL.md', 'content': registry.skill_document(skill)}}


@pytest.fixture
def sent(monkeypatch):
    calls = []

    def create(**request):
        calls.append(request)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='## Kế hoạch ôn thi'), finish_reason='stop')])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(agent_answer.llm, 'make_client', lambda *args, **kwargs: client)
    monkeypatch.setattr(agent_tools, 'settings', dataclasses.replace(agent_tools.settings, agent_main_path=True))
    return calls


def test_the_plans_steps_reach_the_answer_model(sent):
    agent_answer.compose('Lập kế hoạch ôn thi', [opened('exam-planning')])
    system = sent[0]['messages'][0]['content']
    assert 'Bước 4. Hiện kế hoạch' in system and agent_answer.GUIDE_TASK.strip() in system
    assert sent[0]['max_tokens'] == agent_answer.GUIDED_MAX_TOKENS


def test_another_skill_leaves_the_answer_prompt_alone(sent):
    agent_answer.compose('Lịch tuần này', [opened('personal-calendar')])
    agent_answer.compose('Lịch tuần này', [])
    assert sent[0] == sent[1] and sent[0]['max_tokens'] == agent_answer.MAX_TOKENS
    assert agent_answer.GUIDE_TASK.strip() not in sent[0]['messages'][0]['content']


def test_the_skill_is_listed_to_the_loop_but_not_to_the_intent_model():
    assert 'exam-planning' in {entry['id'] for entry in registry.agent_skill_entries()}
    assert 'Kế hoạch ôn thi' not in registry.intent_skill_text()


def test_a_whole_drafts_decision_fits_the_models_output():
    assert agent_runtime.DECISION_TOKENS >= 2000


def test_a_plan_is_kept_whole_for_the_next_turn(monkeypatch):
    plan = memory_context.PLAN_HEADING + '\n' + '| T2 | 19:00 | Giải tích |\n' * 150
    rows = [(1, 'user', 'Lập kế hoạch'), (2, 'assistant', plan), (3, 'user', 'x' * 3000)]
    monkeypatch.setattr(memory_context.chat_store, 'summary', lambda session: None)
    monkeypatch.setattr(memory_context.chat_store, 'messages_since', lambda session, upto: rows)
    recent = memory_context.conversation('s')['recent']
    assert recent[1]['text'] == plan and len(recent[2]['text']) < 2100
    assert memory_context.PLAN_HEADING in registry.skill_document('exam-planning')
