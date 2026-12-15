"""Independent reads of one step run at the same time (``Decision.parallel``, runtime._read_batch; 2026-12-16).

PROTOCOL does not offer ``parallel`` yet (golden tests/golden/agent_system_prompt.txt changes only after a paid eval),
so these decisions are scripted; the loop already runs them, checks them and records them like its own reads.
"""
from __future__ import annotations

import threading
import time
from datetime import timedelta
from uuid import uuid4

import pytest

from app import chat_store
from app.core.agent import answer as agent_answer
from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.core.clock import now_local
from app.core.skills.api import ToolRetry
from app.core.tasks.helpers import reply
from tests.agent.test_agent_main_path import Decisions, ask, client, flag, regulations  # noqa: F401 (fixtures)

DELAY = 0.3


def week():
    monday = now_local().date() + timedelta(days=7 - now_local().weekday())
    return {'from_day': monday.isoformat(), 'to_day': (monday + timedelta(days=6)).isoformat()}


@pytest.fixture
def slow_reads(monkeypatch):
    """Every read waits DELAY (a network round trip); the thread and the time span of each are kept."""
    real = agent_tools.execute_read
    threads = []

    def slow(name, args, run, now):
        started = time.perf_counter()
        time.sleep(DELAY)
        try:
            return real(name, args, run, now)
        finally:
            threads.append((name, threading.current_thread().name, started, time.perf_counter()))
    monkeypatch.setattr(agent_tools, 'execute_read', slow)
    return threads


def test_independent_reads_of_one_step_run_at_the_same_time(client, flag, monkeypatch, slow_reads):
    regulations(monkeypatch)
    monkeypatch.setattr(agent_answer, 'write', lambda goal, results, **kwargs: reply('Tuần sau chưa có lịch.', 'done'))
    decide = Decisions(('search_regulations', {'query': 'học lại'},
                        {'parallel': [{'tool': 'read_schedule', 'arguments': week()}]}), ('finish', {}))
    monkeypatch.setattr(agent_runtime, 'decide', decide)
    session = str(uuid4())
    result = ask(client, 'Học lại thế nào, và tuần sau mình có lịch gì?', session)
    assert {name for name, *_ in slow_reads} == {'search_regulations', 'read_schedule'}
    assert len({thread for _, thread, *_ in slow_reads}) == 2
    (_, _, first_start, first_end), (_, _, second_start, second_end) = slow_reads
    assert max(first_start, second_start) < min(first_end, second_end)  # the two reads overlapped
    assert max(first_end, second_end) - min(first_start, second_start) < DELAY * 1.8  # one wait, not two
    trace = chat_store.get_state(session)['agent_run']['trace']
    assert [item['tool'] for item in trace] == ['search_regulations', 'read_schedule']  # the decision's own first
    assert all('result' in item for item in trace)
    assert len(decide.contexts) == 2  # one decision read both; then finish
    assert result['answer'].startswith('Học lại theo Điều 10.') and 'Tuần sau chưa có lịch.' in result['answer']


def test_a_draft_memory_or_unknown_tool_never_runs_in_parallel(client, flag, monkeypatch, slow_reads):
    regulations(monkeypatch)
    parallel = [{'tool': 'draft_calendar_change', 'arguments': {'operation': 'add', 'events': []}},
                {'tool': 'ask', 'arguments': {'question': 'x'}},
                {'tool': 'no_such_tool', 'arguments': {}}]
    decide = Decisions(('search_regulations', {'query': 'học lại'}, {'parallel': parallel}), ('finish', {}))
    monkeypatch.setattr(agent_runtime, 'decide', decide)
    session = str(uuid4())
    ask(client, 'Quy định học lại thế nào?', session)
    assert [name for name, *_ in slow_reads] == ['search_regulations']
    trace = chat_store.get_state(session)['agent_run']['trace']
    assert [item['tool'] for item in trace] == ['draft_calendar_change', 'ask', 'no_such_tool', 'search_regulations']
    assert all('error' in item for item in trace[:3]) and chat_store.get_state(session).get('pending') is None


def test_invalid_arguments_and_a_failed_read_are_observations(client, flag, monkeypatch):
    regulations(monkeypatch)
    real = agent_tools.execute_read

    def google_down(name, args, run, now):
        if name == 'read_schedule':
            raise ToolRetry('Không đọc được lịch Google.')
        return real(name, args, run, now)
    monkeypatch.setattr(agent_tools, 'execute_read', google_down)
    parallel = [{'tool': 'read_schedule', 'arguments': week()},
                {'tool': 'find_free_slots', 'arguments': {**week(), 'duration_minutes': 0}}]
    decide = Decisions(('search_regulations', {'query': 'học lại'}, {'parallel': parallel, 'last': True}),
                       ('finish', {}))
    monkeypatch.setattr(agent_runtime, 'decide', decide)
    session = str(uuid4())
    ask(client, 'Học lại thế nào, tuần sau rảnh không?', session)
    trace = chat_store.get_state(session)['agent_run']['trace']
    by_tool = {item['tool']: item for item in trace}
    assert by_tool['find_free_slots']['error'].startswith('Đầu vào không hợp lệ')
    assert by_tool['read_schedule']['error'] == 'Không đọc được lịch Google.'
    assert 'result' in by_tool['search_regulations']
    assert len(decide.contexts) == 2  # a read failed: no answer at once (last), the model sees the error first


def test_a_kept_read_is_reused_and_the_same_call_is_not_read_twice(client, flag, monkeypatch, slow_reads):
    regulations(monkeypatch)
    session = str(uuid4())
    monkeypatch.setattr(agent_runtime, 'decide', Decisions(('search_regulations', {'query': 'học lại'}, {'last': True})))
    ask(client, 'Quy định học lại thế nào?', session)
    slow_reads.clear()
    parallel = [{'tool': 'search_regulations', 'arguments': {'query': 'học lại'}},
                {'tool': 'read_schedule', 'arguments': week()}, {'tool': 'read_schedule', 'arguments': week()}]
    decide = Decisions(('skill_view', {'skill': 'personal-calendar'}, {'parallel': parallel}), ('finish', {}))
    monkeypatch.setattr(agent_runtime, 'decide', decide)
    ask(client, 'Nhắc lại quy định học lại, và tuần sau mình có lịch gì?', session)
    assert sorted(name for name, *_ in slow_reads) == ['read_schedule', 'skill_view']  # the search was kept
    trace = chat_store.get_state(session)['agent_run']['trace']
    assert [item['tool'] for item in trace] == ['skill_view', 'search_regulations', 'read_schedule']


def test_with_the_flag_off_parallel_reads_are_ignored(monkeypatch):
    decision = agent_runtime.Decision(tool='read_schedule', parallel=[{'tool': 'find_free_slots', 'arguments': {}}])
    assert agent_runtime._extra_reads(decision, {'trace': []}, set(), '') == []
    with pytest.raises(ValueError):
        agent_runtime.Decision(tool='finish', parallel=[{'tool': 'x'}] * (agent_runtime.MAX_PARALLEL + 1))
