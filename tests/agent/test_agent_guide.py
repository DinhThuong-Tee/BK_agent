"""A skill that is steps only (``Skill.agent_guide``: exam-planning, study-plan): the decision model sees it, and the answer model
gets its steps once the run opened it, so it can write the plan; other turns send what they always did."""
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.core.agent import answer as agent_answer
from app.core.agent import runtime as agent_runtime
from app.core.memory import context as memory_context
from app.core.models.router import ModelFailed
from app.core.skills import bridge
from app.core.skills.api import AnswerFrame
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
    return calls


@pytest.mark.parametrize('skill', ['exam-planning', 'study-plan'])
def test_the_plans_steps_reach_the_answer_model(sent, skill):
    agent_answer.compose('Lập kế hoạch', [opened(skill)])
    system = sent[0]['messages'][0]['content']
    assert 'Bước 4. Hiện kế hoạch' in system and agent_answer.GUIDE_TASK.strip() in system
    assert sent[0]['max_tokens'] == agent_answer.GUIDED_MAX_TOKENS


def test_another_skill_leaves_the_answer_prompt_alone(sent):
    agent_answer.compose('Lịch tuần này', [opened('personal-calendar')])
    agent_answer.compose('Lịch tuần này', [])
    assert sent[0] == sent[1] and sent[0]['max_tokens'] == agent_answer.MAX_TOKENS
    assert agent_answer.GUIDE_TASK.strip() not in sent[0]['messages'][0]['content']


def test_the_skill_is_listed_to_the_loop():
    assert {'exam-planning', 'study-plan'} <= {entry['id'] for entry in registry.agent_skill_entries()}


def test_a_whole_drafts_decision_fits_the_models_output():
    assert agent_runtime.DECISION_TOKENS >= 2000


@pytest.mark.parametrize('skill, heading', zip(['exam-planning', 'study-plan'], memory_context.PLAN_HEADINGS, strict=True))
def test_a_plan_is_kept_whole_for_the_next_turn(monkeypatch, skill, heading):
    plan = heading + '\n' + '| T2 | 19:00 | Giải tích |\n' * 150
    rows = [(1, 'user', 'Lập kế hoạch'), (2, 'assistant', plan), (3, 'user', 'x' * 3000)]
    monkeypatch.setattr(memory_context.chat_store, 'summary', lambda session: None)
    monkeypatch.setattr(memory_context.chat_store, 'messages_since', lambda session, upto: rows)
    recent = memory_context.conversation('s')['recent']
    assert recent[1]['text'] == plan and len(recent[2]['text']) < 2100
    assert f'`{heading}`' in registry.skill_document(skill)


# --- answer_check: the answer written by the steps is checked, and written once more when it is wrong ------------------
@pytest.fixture
def written(monkeypatch):
    """The answers the model gives in order, and the check: every «sai» in an answer is one problem."""
    calls, answers = [], []

    def create(**request):
        calls.append(request)
        answer = answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=answer), finish_reason='stop')])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(agent_answer.llm, 'make_client', lambda *args, **kwargs: client)
    monkeypatch.setattr(bridge, 'answer_check', lambda skill: lambda text, *rest: [f'Lỗi {n}.' for n in range(text.count('sai'))])
    return calls, answers


def compose(skill='study-plan'):
    return agent_answer.compose('Lập kế hoạch', [opened(skill)], kept=[], now=datetime(2027, 1, 4)).answer


def test_a_right_answer_is_written_once(written):
    calls, answers = written
    answers.append('bảng đúng')
    assert compose() == 'bảng đúng' and len(calls) == 1 and 'draft' not in calls[0]['messages'][1]['content']


def test_a_wrong_answer_is_written_once_more_with_what_is_wrong(written):
    calls, answers = written
    answers += ['bảng sai', 'bảng đúng']
    assert compose() == 'bảng đúng'
    sent = calls[1]['messages'][1]['content']
    assert 'bảng sai' in sent and 'Lỗi 0.' in sent and agent_answer.REWRITE_NOTE in sent


@pytest.mark.parametrize('second, kept', [('vẫn sai', 'vẫn sai'), ('sai sai sai', 'bảng sai'), (RuntimeError('x'), 'bảng sai'),
                                          (ModelFailed('hết lượt'), 'bảng sai')])
def test_what_is_still_wrong_is_said_under_the_better_answer(written, second, kept):
    calls, answers = written
    answers += ['bảng sai', second]
    shown = compose()
    assert shown.startswith(kept + '\n\n_(App đã kiểm tra') and 'Lỗi 0.' in shown and len(calls) == 2


def test_stop_during_the_second_writing_stops_the_turn(written):
    written[1].extend(['bảng sai', agent_answer.progress.Stopped()])
    with pytest.raises(agent_answer.progress.Stopped):
        compose()


def test_a_check_that_fails_leaves_the_answer(written, monkeypatch):
    written[1].append('bảng sai')
    monkeypatch.setattr(bridge, 'answer_check', lambda skill: lambda *args: 1 / 0)
    assert compose() == 'bảng sai'


# --- answer_frame: the skill decides a part itself, the model's text refers to it ---------------------------------------
def frame_of(fill):
    return lambda skill: (lambda *args: AnswerFrame('\nVIỆC CỦA KHUNG', {'khung': ['1 = T2']}, fill)) if skill == 'study-plan' else None


def test_the_frame_reaches_the_model_and_its_part_the_student(written, monkeypatch):
    calls, answers = written
    monkeypatch.setattr(bridge, 'answer_frame', frame_of(lambda text, done: (text.replace('#1', 'T2'), ['Lỗi khung.'] if '#9' in text else [])))
    answers += ['#1 #9', '#1']
    assert compose() == 'T2' and len(calls) == 2
    assert 'VIỆC CỦA KHUNG' in calls[0]['messages'][0]['content'] and '1 = T2' in calls[0]['messages'][1]['content']
    assert '"draft": "#1 #9"' in calls[1]['messages'][1]['content'] and 'Lỗi khung.' in calls[1]['messages'][1]['content']


@pytest.mark.parametrize('broken', [lambda skill: lambda *args: 1 / 0, frame_of(lambda text, done: 1 / 0)])
def test_a_frame_that_fails_leaves_the_models_text(written, monkeypatch, broken):
    written[1].append('bảng đúng')
    monkeypatch.setattr(bridge, 'answer_frame', broken)
    assert compose() == 'bảng đúng'


def test_the_skill_opened_last_gives_the_frame(monkeypatch):
    monkeypatch.setattr(bridge, 'answer_frame', frame_of(None))
    now = datetime(2027, 1, 4)
    assert agent_answer._frame('x', [opened('exam-planning'), opened('study-plan')], [], now)
    assert agent_answer._frame('x', [opened('study-plan'), opened('exam-planning')], [], now) is None
    assert agent_answer._frame('x', [opened('study-plan')], [], None) is None


def test_the_students_text_is_filled_while_it_is_streamed(monkeypatch):
    seen = []
    monkeypatch.setattr(agent_answer.progress, 'answer_text', seen.append)
    frame = AnswerFrame('', {}, lambda text, done: (text.replace('#1', 'T2'), []))
    chunks = [SimpleNamespace(choices=[SimpleNamespace(finish_reason=None, delta=SimpleNamespace(content='#1 học ' * 10))]) for _ in range(5)]
    text, _ = agent_answer._read_stream(chunks, 'trên\n\n', frame)
    assert text.startswith('#1') and seen[-1].startswith('trên\n\nT2 học') and '#1' not in seen[-1]
