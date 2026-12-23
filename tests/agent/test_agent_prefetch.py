"""The regulations passages searched while the agent model decides (goal 3b of docs/optimization_goals.md).

``AgentTool.prefetch`` (app/core/skills/api.py) starts, at the beginning of a main-path run, the read a tool would
make for the student's words; ``search_regulations`` searches the passages (BM25 + the local E5 model, never
GraphRAG) in the background, and ``RegulationsSearchTool.search`` with the same query takes them instead of searching
again. tests/conftest.py turns the engine's ``prefetch`` off for every other test.
"""
from __future__ import annotations

import threading
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.contracts.regulations import RegulationSearchInput
from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.core.persona.personalization import SearchProfile, search_profile
from app.core.skills.api import AgentTool, ToolArguments
from app.schemas import RetrievalMode
from app.skill_runtime.student_qa import agent_tools as qa_tools
from app.skill_runtime.student_qa.regulations import search as search_module
from app.skill_runtime.student_qa.retrieval import api as retrieval_api
from app.skill_runtime.student_qa.runtime_service import service
from tests.agent.test_agent_main_path import Decisions, ask, client, flag, regulations  # noqa: F401 - fixtures

REAL_PREFETCH = agent_tools.prefetch  # imported before conftest swaps it for a no-op in each test


class Passages:
    """``_passages`` of a search tool with no graph: records each search and the profile it ran under."""

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def __call__(self, query, mode):
        self.calls.append((query, search_profile.get(), threading.current_thread().name))
        if self.fail:
            raise RuntimeError('index not loaded')
        return query, SimpleNamespace(mode=RetrievalMode.LINEAR, reason='test'), SimpleNamespace(context=[], citations=[])


@pytest.fixture
def tool(monkeypatch):
    made = search_module.RegulationsSearchTool(linear=None, graph=SimpleNamespace(query=None))
    passages = Passages()
    monkeypatch.setattr(made, '_passages', passages)
    return made, passages


def settled(made):
    """Wait for the background searches, so a test counts them in a known order."""
    for _, future in list(made._prefetched.values()):
        future.exception()
    return made


def search(made, query='Quy định học lại?'):
    return made.search(RegulationSearchInput(query=query, mode=RetrievalMode.AUTO))


def test_a_prefetched_query_is_not_searched_again(tool):
    made, passages = tool
    made.prefetch('Quy định học lại?', RetrievalMode.AUTO)
    result = search(made)
    assert len(passages.calls) == 1 and passages.calls[0][2].startswith('regulations-prefetch')
    assert result.query == 'Quy định học lại?' and not result.retrieval.linear
    search(made)  # taken once: the next search of the same words searches again
    assert len(passages.calls) == 2


def test_another_query_or_profile_is_searched_as_before(tool):
    made, passages = tool
    settled(made).prefetch('Quy định học lại?', RetrievalMode.AUTO)
    search(settled(made), 'Điều kiện tốt nghiệp?')
    token = search_profile.set(SearchProfile(68, ''))
    try:
        search(made)  # the profile steers the ranking: a prefetch under another profile is not used
    finally:
        search_profile.reset(token)
    assert [call[0] for call in passages.calls] == ['Quy định học lại?', 'Điều kiện tốt nghiệp?', 'Quy định học lại?']


def test_the_prefetch_runs_under_the_turns_profile(tool):
    made, passages = tool
    token = search_profile.set(SearchProfile(68, ''))
    try:
        made.prefetch('Quy định học lại?', RetrievalMode.AUTO)
        search(made)
    finally:
        search_profile.reset(token)
    assert len(passages.calls) == 1 and passages.calls[0][1] == SearchProfile(68, '')


def test_a_stale_or_failed_prefetch_is_searched_again(tool, monkeypatch):
    made, passages = tool
    monkeypatch.setattr(search_module, 'PREFETCH_SECONDS', -1)
    made.prefetch('Quy định học lại?', RetrievalMode.AUTO)
    search(settled(made))
    assert len(passages.calls) == 2
    monkeypatch.setattr(search_module, 'PREFETCH_SECONDS', 60)
    failing = Passages(fail=True)
    monkeypatch.setattr(made, '_passages', failing)
    made.prefetch('Quy định học lại?', RetrievalMode.AUTO)
    settled(made)
    with pytest.raises(RuntimeError):
        search(made)  # searched again on demand, which reports its own error as before
    assert len(failing.calls) == 2


def test_only_a_few_prefetches_are_kept(tool):
    made, passages = tool
    for number in range(search_module.PREFETCH_KEPT + 2):
        made.prefetch(f'câu {number}', RetrievalMode.AUTO)
    assert len(made._prefetched) == search_module.PREFETCH_KEPT and ('câu 0', RetrievalMode.AUTO, None) not in made._prefetched


def test_search_regulations_prefetches_the_words_retrieve_will_search(monkeypatch):
    asked = []
    monkeypatch.setattr(service.regulations_tool, 'prefetch', lambda query, mode: asked.append((query, mode)))
    assert qa_tools.SEARCH_REGULATIONS.prefetch is retrieval_api.prefetch
    retrieval_api.prefetch('  Quy định học lại?  ')
    retrieval_api.prefetch('   ')
    assert asked == [('Quy định học lại?', RetrievalMode.AUTO)]


class Args(ToolArguments):
    pass


def warmed_tool(seen, done):
    def warm(text):
        seen.append((text, search_profile.get(), threading.current_thread().name))
        done.set()
    return AgentTool(name='warm', description='', arguments=Args, run=lambda args: {}, title=lambda a: '', prefetch=warm)


def test_the_engine_starts_each_prefetch_in_the_background_with_the_turns_context(flag, monkeypatch):
    seen, done = [], threading.Event()
    monkeypatch.setattr(agent_tools, 'skill_tools', lambda: {'mcp__x__warm': warmed_tool(seen, done),
                                                             'plain': SimpleNamespace(prefetch=None)})
    token = search_profile.set(SearchProfile(70, ''))
    try:
        REAL_PREFETCH('Quy định học lại?')
    finally:
        search_profile.reset(token)
    assert done.wait(5)
    assert seen == [('Quy định học lại?', SearchProfile(70, ''), 'prefetch-mcp__x__warm')]


def test_the_engine_does_not_prefetch_off_the_main_path_or_for_no_words(monkeypatch):
    seen, done = [], threading.Event()
    monkeypatch.setattr(agent_tools, 'skill_tools', lambda: {'warm': warmed_tool(seen, done)})
    REAL_PREFETCH('Quy định học lại?')  # AGENT_MAIN_PATH is off in tests
    assert not done.wait(0.2) and seen == []


def test_a_new_run_prefetches_once_with_the_words_the_model_sees(client, flag, monkeypatch):
    regulations(monkeypatch)
    asked = []
    monkeypatch.setattr(agent_tools, 'prefetch', asked.append)
    decide = Decisions(('skill_view', {'skill': 'student-qa'}), ('search_regulations', {'query': 'học lại'}),
                       ('finish', {}))
    monkeypatch.setattr(agent_runtime, 'decide', decide)
    result = ask(client, 'Mình sđt 0912345678, quy định học lại thế nào?', str(uuid4()))
    assert result['answer'] == 'Học lại theo Điều 10.' and len(decide.contexts) == 3
    assert asked == ['Mình sđt [số điện thoại đã che], quy định học lại thế nào?']
    assert decide.contexts[0]['goal'] == 'Mình sđt 0912345678, quy định học lại thế nào?'  # redacted in decide()
