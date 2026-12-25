"""The reads of a conversation's earlier questions, kept for its next ones (app/core/agent/read_cache.py)."""
from __future__ import annotations

import dataclasses
from datetime import datetime, timedelta
from uuid import uuid4


from app.core.agent import read_cache
from app.core.agent import runtime as agent_runtime
from app.core.clock import LOCAL_TZ
from app.skill_runtime.student_qa.runtime_service import service
from app.skill_runtime.student_qa.retrieval import api as retrieval_api
from tests.agent.test_agent_main_path import Decisions, ask, client, flag, regulations  # noqa: F401 (fixtures)
from tests.student_qa.test_retrieval_api import searched

NOW = datetime(2026, 12, 15, 9, 0, tzinfo=LOCAL_TZ)
READ = {'tool': 'session_search', 'arguments': {'query': 'học bổng'}, 'result': {'results': [], 'count': 0}}


def run(goal, *items, at=NOW):
    return {'id': str(uuid4()), 'goal': goal, 'started_at': at.isoformat(), 'trace': list(items)}


def test_a_runs_reads_are_kept_with_its_goal_and_time():
    state = {}
    read_cache.keep(state, run('Học bổng thế nào?', READ), NOW)
    [entry] = read_cache.entries(state, NOW + timedelta(minutes=5))
    assert entry['goal'] == 'Học bổng thế nào?' and entry['tool'] == 'session_search' and entry['at'] == NOW.isoformat()
    assert read_cache.for_prompt(state, NOW)[0]['result'] == READ['result']


def test_drafts_memory_skill_view_and_errors_are_not_kept():
    state = {}
    read_cache.keep(state, run('x',
        {'tool': 'skill_view', 'arguments': {'skill': 'student-qa'}, 'result': {'content': 'SKILL'}},
        {'tool': 'memory', 'arguments': {}, 'result': {'success': True}},
        {'tool': 'draft_calendar', 'result': {'status': 'awaiting_confirmation'}},
        {'tool': 'session_search', 'arguments': {}, 'error': 'Đầu vào không hợp lệ.'}), NOW)
    assert read_cache.entries(state, NOW) == []


def test_reads_expire_after_the_minutes_and_past_the_last_questions(monkeypatch):
    state = {}
    read_cache.keep(state, run('cũ', READ, at=NOW - timedelta(minutes=61)), NOW)
    assert read_cache.entries(state, NOW) == []
    monkeypatch.setattr(read_cache, 'settings', dataclasses.replace(read_cache.settings, read_cache_turns=2))
    for number in range(3):
        read = {**READ, 'arguments': {'query': f'q{number}'}}
        read_cache.keep(state, run(f'câu {number}', read), NOW)
    assert [entry['goal'] for entry in read_cache.entries(state, NOW)] == ['câu 1', 'câu 2']


def test_the_same_read_again_replaces_the_older_one():
    state = {}
    read_cache.keep(state, run('lần 1', READ), NOW)
    read_cache.keep(state, run('lần 2', READ), NOW + timedelta(minutes=1))
    assert [entry['goal'] for entry in read_cache.entries(state, NOW + timedelta(minutes=1))] == ['lần 2']


def test_off_at_zero_minutes_and_without_the_main_path(monkeypatch):
    state = {}
    monkeypatch.setattr(read_cache, 'settings', dataclasses.replace(read_cache.settings, read_cache_minutes=0))
    read_cache.keep(state, run('x', READ), NOW)
    assert read_cache.KEY not in state and read_cache.entries(state, NOW) == []


def test_old_reads_fold_to_one_line_past_the_prompt_budget(monkeypatch):
    state = {}
    monkeypatch.setattr(read_cache, 'PROMPT_CHARS', 300)
    big = {'tool': 'session_search', 'arguments': {'query': 'a'}, 'result': {'results': ['x' * 200], 'count': 1}}
    read_cache.keep(state, run('cũ', big), NOW)
    read_cache.keep(state, run('mới', {**big, 'arguments': {'query': 'b'}}), NOW)
    older, newer = read_cache.for_prompt(state, NOW)
    assert 'result' in newer and 'result_summary' in older and 'result' not in older


def test_regulations_reads_are_not_given_to_the_answer_model():
    state = {}
    regulation = {'tool': 'search_regulations', 'arguments': {'query': 'học lại'},
                  'result': {'found': True, 'passages': [], 'sources': [], 'detail': ''}}
    read_cache.keep(state, run('Học lại?', regulation), NOW)
    assert read_cache.entries(state, NOW) and read_cache.for_answer(state, NOW) == []


def regulations_read(query):
    return {'tool': 'search_regulations', 'arguments': {'query': query},
            'result': {'found': True, 'passages': [], 'sources': [], 'detail': ''}}


def test_a_chain_of_follow_ups_stays_on_the_question_that_names_the_topic():
    state, topic = {}, 'Điều kiện học bổng loại A?'
    for number, question in enumerate([topic, 'Còn K67 thì sao?', 'Còn K66 thì sao?', 'Còn K65 thì sao?']):
        assert read_cache.previous_question(state, NOW) == (topic if number else '')
        read_cache.keep(state, run(question, regulations_read(question)), NOW)
    assert [entry['goal'] for entry in read_cache.entries(state, NOW)][-1] == 'Còn K65 thì sao?'  # goal: as typed
    assert 'topic' not in read_cache.for_prompt(state, NOW)[0]
    read_cache.keep(state, run('Học phí K68 bao nhiêu?', regulations_read('học phí')), NOW)
    assert read_cache.previous_question(state, NOW) == 'Học phí K68 bao nhiêu?'  # a new topic takes over


def test_a_follow_up_that_names_something_else_moves_the_chain_to_the_models_full_query():
    # Queries as the real model wrote them (eval of 2026-12-25): "Còn K65 thì sao?" was answered about scholarships.
    state, fees = {}, 'Học phí đối với sinh viên khóa K66 là bao nhiêu?'
    read_cache.keep(state, run('Điều kiện học bổng loại A?', regulations_read('Điều kiện học bổng loại A?')), NOW)
    read_cache.keep(state, run('Còn học phí K66 thì sao?', regulations_read(fees)), NOW)
    assert read_cache.previous_question(state, NOW) == fees
    read_cache.keep(state, run('Còn K65 thì sao?', regulations_read('Học phí đối với sinh viên khóa K65 là bao nhiêu?')), NOW)
    assert read_cache.previous_question(state, NOW) == fees  # no words of its own: the chain stays where it is


def test_the_chain_stays_when_no_full_query_says_what_the_follow_up_names():
    state, topic = {}, 'Điều kiện học bổng loại A?'
    read_cache.keep(state, run(topic, regulations_read(topic)), NOW)
    read_cache.keep(state, run('Thế nộp ở đâu?', regulations_read('Thế nộp ở đâu?')), NOW)  # searched as typed
    assert read_cache.previous_question(state, NOW) == topic
    # Another tool's query is not the search of the regulations question.
    read_cache.keep(state, run('Thế nộp ở đâu?', READ, regulations_read('Thế nộp ở đâu?')), NOW)
    assert read_cache.previous_question(state, NOW) == topic


def test_the_topic_outlives_the_turns_and_minutes_of_its_own_read(monkeypatch):
    monkeypatch.setattr(read_cache, 'settings', dataclasses.replace(read_cache.settings, read_cache_turns=2))
    state, topic = {}, 'Điều kiện học bổng loại A?'
    for number, question in enumerate([topic, 'Còn K67 thì sao?', 'Còn K66 thì sao?', 'Còn K65 thì sao?']):
        asked = NOW + timedelta(minutes=40 * number)  # each run is kept when the next question comes
        read_cache.keep(state, run(question, regulations_read(question), at=asked), asked + timedelta(minutes=40))
    later = NOW + timedelta(minutes=160)
    assert topic not in [entry['goal'] for entry in read_cache.entries(state, later)]
    assert read_cache.previous_question(state, later) == topic


def test_a_read_kept_before_topics_still_gives_its_question():
    state = {}
    read_cache.keep(state, run('Học lại?', regulations_read('học lại')), NOW)
    del state[read_cache.KEY][0]['topic']
    assert read_cache.previous_question(state, NOW) == 'Học lại?'


def test_the_next_question_sees_the_reads_and_reuses_the_same_search(client, flag, monkeypatch):
    regulations(monkeypatch)
    calls = []
    monkeypatch.setattr(service, 'search', lambda query, mode=None: calls.append(query) or searched())
    session = str(uuid4())
    monkeypatch.setattr(agent_runtime, 'decide', Decisions(('search_regulations', {'query': 'học lại'}), ('finish', {})))
    ask(client, 'Quy định học lại thế nào?', session)
    assert calls == ['học lại']
    decide = Decisions(('search_regulations', {'query': 'học lại'}), ('finish', {}))
    monkeypatch.setattr(agent_runtime, 'decide', decide)
    result = ask(client, 'Nhắc lại giúp mình quy định học lại', session)
    earlier = decide.contexts[0]['earlier_reads']
    assert [item['goal'] for item in earlier] == ['Quy định học lại thế nào?'] and earlier[0]['result']['found']
    assert calls == ['học lại']  # kept from the first question, not searched again
    assert result['answer'] == 'Học lại theo Điều 10.' and result['citations']
    retrieval_api._recent.clear()
