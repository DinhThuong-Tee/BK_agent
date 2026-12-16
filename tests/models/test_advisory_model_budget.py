"""Project advisor and user skills use the advisory model budget and fall back on empty answers (plan items J1, U4).

At max_tokens=1600 a reasoning model behind the proxy can spend everything on reasoning and return no text
(see AppSettings.advisory_max_tokens). Both callers now use the regulations Q&A budget: the advisory timeout and
max_tokens, then the fallback models, treating an empty answer like an error.
"""
from __future__ import annotations

from types import SimpleNamespace

import openai
import pytest

from app.skill_runtime.custom_skills import skills
from app.skill_runtime.study_projects import project_advisor


class FakeOpenAI:
    """Answers per model from ``replies``; an Exception instance is raised."""
    replies: dict = {}
    calls: list = []
    clients: list = []

    def __init__(self, **kwargs):
        FakeOpenAI.clients.append(kwargs)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    @staticmethod
    def create(**kwargs):
        FakeOpenAI.calls.append(kwargs)
        reply = FakeOpenAI.replies[kwargs['model']]
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply), finish_reason='stop')])


@pytest.fixture
def fake(monkeypatch):
    FakeOpenAI.calls, FakeOpenAI.clients = [], []
    monkeypatch.setenv('ADVISORY_MODEL', 'main-model')
    monkeypatch.setenv('ADVISORY_FALLBACK_MODELS', 'backup-1,backup-2')
    monkeypatch.setenv('ADVISORY_MAX_TOKENS', '4000')
    monkeypatch.setenv('ADVISORY_TIMEOUT_SECONDS', '60')
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'test-key')
    monkeypatch.setattr(project_advisor, 'OpenAI', FakeOpenAI)
    monkeypatch.setattr(openai, 'OpenAI', FakeOpenAI)  # skills.execute_skills imports it at call time
    return FakeOpenAI


@pytest.fixture
def project(monkeypatch):
    monkeypatch.setattr(project_advisor.project_store, 'require_project', lambda project_id: {
        'name': 'Đồ án', 'subject': 'Mạng', 'level': '', 'student_goal': '', 'deadlines': '',
        'custom_instructions': '', 'student_notes': ''})
    monkeypatch.setattr(project_advisor.project_documents, 'relevant_chunks', lambda project_id, question: [])


def test_project_advisor_uses_advisory_budget_and_skips_an_empty_answer(fake, project):
    fake.replies = {'main-model': '', 'backup-1': 'Trả lời theo dự án', 'backup-2': 'không dùng'}
    result = project_advisor.answer('p1', 'Tóm tắt chương 3')
    assert result.answer == 'Trả lời theo dự án'
    assert result.generated_by == 'project-advisor'
    assert [call['model'] for call in fake.calls] == ['main-model', 'backup-1']
    assert {call['max_tokens'] for call in fake.calls} == {4000}
    assert fake.clients[0]['timeout'] == 60


def test_project_advisor_reports_unavailable_when_every_model_fails(fake, project):
    fake.replies = {'main-model': RuntimeError('down'), 'backup-1': '', 'backup-2': RuntimeError('down')}
    result = project_advisor.answer('p1', 'Tóm tắt chương 3')
    assert result.generated_by == 'project-unavailable'
    assert len(fake.calls) == 3


class StreamingOpenAI(FakeOpenAI):
    """Streams the reply of each model in 10-character chunks."""

    @staticmethod
    def create(**kwargs):
        FakeOpenAI.calls.append(kwargs)
        reply = FakeOpenAI.replies[kwargs['model']]
        if isinstance(reply, Exception):
            raise reply
        assert kwargs.get('stream') is True
        return iter([SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=reply[i:i + 10]))])
                     for i in range(0, len(reply), 10)])


def test_project_advisor_streams_its_answer_when_the_chat_listens(fake, project, monkeypatch):
    from app.core import progress
    monkeypatch.setattr(project_advisor, 'OpenAI', StreamingOpenAI)
    long_answer = 'Triết học là hệ thống quan điểm lý luận chung nhất về thế giới và vị trí con người. ' * 4
    fake.replies = {'main-model': RuntimeError('down'), 'backup-1': long_answer, 'backup-2': 'không dùng'}
    events = []
    with progress.reporting_to(lambda kind, payload: events.append((kind, payload))):
        result = project_advisor.answer('p1', 'Triết học là gì?')
    assert result.answer == long_answer.strip() and result.generated_by == 'project-advisor'
    assert [call['model'] for call in fake.calls] == ['main-model', 'backup-1']
    shown = [payload for kind, payload in events if kind == 'answer' and payload]
    assert len(shown) > 1 and all(long_answer.startswith(text) for text in shown)  # it grows, never ahead of the text
    assert len(shown[-1]) <= len(long_answer) - 64  # the last characters wait for the final answer


def test_project_advisor_does_not_stream_without_a_listener(fake, project):
    fake.replies = {'main-model': 'Trả lời', 'backup-1': '', 'backup-2': ''}
    assert project_advisor.answer('p1', 'Tóm tắt chương 3').answer == 'Trả lời'
    assert 'stream' not in fake.calls[0]


def test_user_skill_uses_advisory_budget_and_falls_back(fake, monkeypatch):
    monkeypatch.setattr(skills, 'get_enabled_skill', lambda skill_id, question='': {
        'name': 'Kế hoạch ôn thi', 'instructions': 'Lập kế hoạch.', 'loaded_files': ['SKILL.md']})
    monkeypatch.setattr(skills, 'log_skill_event', lambda *args: None)
    fake.replies = {'main-model': RuntimeError('down'), 'backup-1': '', 'backup-2': 'Kế hoạch 7 ngày'}
    result = skills.execute_skills(['study-plan'], 'Lập kế hoạch ôn thi', 'manual', 'test')
    assert result.answer == 'Kế hoạch 7 ngày'
    assert result.actions == [{'type': 'user_skill', 'skill_ids': ['study-plan']}]
    assert [call['model'] for call in fake.calls] == ['main-model', 'backup-1', 'backup-2']
    assert {call['max_tokens'] for call in fake.calls} == {4000}
    assert fake.clients[0]['timeout'] == 60
