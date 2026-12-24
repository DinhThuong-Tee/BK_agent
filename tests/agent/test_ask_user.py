"""Human in the loop: the agent's ``ask_user`` question card (app/core/agent/questions.py; docs/ask_user.md).

The run stops at the card and keeps it in the stored chat state; the card's answer is a chat turn with
``ask_user`` {question_id, answers | skipped}, checked inside the session lock before the run goes on with it as the
result of its ``ask_user`` call. A second answer never runs the agent again.
"""
from __future__ import annotations

import dataclasses
from contextlib import contextmanager
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import chat_store
from app.core.agent import answer as agent_answer
from app.core.agent import questions
from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.core.chat import api as chat_api
from app.core.tasks import intents as task_intents
from app.core.tasks.helpers import reply
from app.main import app
from app.schemas import AskQuestion, AskUserAnswer

CHOICE = {'id': 'when', 'question': 'Bạn muốn học vào buổi nào?', 'header': 'Buổi học', 'type': 'single_choice',
          'options': [{'label': 'Tối thứ 6', 'recommended': True}, {'label': 'Sáng thứ 7', 'description': 'Trước 11h'}]}
ALL_KINDS = [
    CHOICE,
    {'id': 'subjects', 'question': 'Ôn những môn nào?', 'type': 'multi_choice',
     'options': [{'label': 'Giải tích'}, {'label': 'Vật lý'}, {'label': 'Tin học'}]},
    {'id': 'title', 'question': 'Đặt tên buổi học là gì?', 'type': 'text', 'placeholder': 'Ví dụ: Ôn thi', 'required': False},
    {'id': 'hours', 'question': 'Mỗi buổi mấy giờ?', 'type': 'number', 'min': 1, 'max': 4},
]


class Decisions:
    """The agent model's decisions, in order; records the context of each step."""

    def __init__(self, *steps):
        self.steps, self.contexts = list(steps), []

    def __call__(self, context, timeout):
        self.contexts.append(context)
        tool, arguments = self.steps.pop(0)
        return agent_runtime.Decision(tool=tool, arguments=arguments)

    def last_result(self):
        """The result of the ask_user call in the observations of the newest decision."""
        return [item for item in self.contexts[-1]['observations'] if item['tool'] == 'ask_user'][-1]['result']


@contextmanager
def started():
    with TestClient(app) as http:
        yield http


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(task_intents, 'extract', lambda *a, **k: (_ for _ in ()).throw(AssertionError('no intent model')))
    monkeypatch.setattr(agent_tools, 'settings', dataclasses.replace(agent_tools.settings, agent_main_path=True))
    # The answer at finish says what the run knew: its last ask_user result (no answer model in the tests).
    monkeypatch.setattr(agent_answer, 'compose', lambda goal, trace, image_text, earlier=None, previous=None: reply(
        'Xong theo: ' + repr([item.get('result') for item in trace if item['tool'] == 'ask_user'][-1:]), 'done'))
    with started() as http:
        yield http


def post(client, session, text, **extra):
    return client.post('/v1/chat', json={'question': text, 'session_id': session, 'request_id': str(uuid4()), **extra})


def ask_first(client, monkeypatch, *questions_, then=()):
    """A turn that ends at a card with these questions; returns (session, card, decisions)."""
    decide = Decisions(('ask_user', {'questions': list(questions_ or [CHOICE])}), *then)
    monkeypatch.setattr(agent_runtime, 'decide', decide)
    session = str(uuid4())
    response = post(client, session, 'Lập lịch ôn thi giúp mình')
    assert response.status_code == 200, response.text
    body = response.json()
    cards = [action for action in body['actions'] if action['type'] == 'ask_user']
    assert len(cards) == 1 and body['task_status'] == 'needs_information'
    return session, cards[0], decide


# --- The tool's input schema ----------------------------------------------------------------------------------------

def test_the_tool_takes_every_kind_of_question():
    args = questions.AskUser.model_validate({'questions': ALL_KINDS})
    assert [question.type for question in args.questions] == ['single_choice', 'multi_choice', 'text', 'number']
    assert questions.AskUser.model_validate({'questions': [{'id': 'ok', 'question': 'Lưu luôn?', 'type': 'confirm'}]})


@pytest.mark.parametrize('bad', [
    {'questions': []},                                                                   # 1–4 questions
    {'questions': [dict(CHOICE, id=f'q{index}') for index in range(5)]},
    {'questions': [CHOICE, CHOICE]},                                                     # ids differ
    {'questions': [dict(CHOICE, options=[{'label': 'Một'}])]},                           # 2–4 options
    {'questions': [dict(CHOICE, options=[{'label': str(index)} for index in range(5)])]},
    {'questions': [dict(CHOICE, options=[{'label': 'A', 'recommended': True}, {'label': 'B', 'recommended': True}])]},
    {'questions': [dict(CHOICE, options=[{'label': 'A'}, {'label': 'a'}])]},             # distinct labels
    {'questions': [{'id': 't', 'question': 'Tên?', 'type': 'text', 'options': [{'label': 'A'}, {'label': 'B'}]}]},
    {'questions': [{'id': 'n', 'question': 'Số?', 'type': 'number', 'min': 5, 'max': 1}]},
    {'questions': [{'id': 't', 'question': 'Tên?', 'type': 'text', 'max': 3}]},
    {'questions': [{'id': 'có dấu', 'question': 'Tên?'}]},
    {'questions': [dict(CHOICE, type='dropdown')]},
    {'questions': [dict(CHOICE, extra=1)]},
])
def test_the_tool_refuses_a_bad_card(bad):
    with pytest.raises(ValidationError):
        questions.AskUser.model_validate(bad)


def test_the_catalogue_offers_ask_user_on_the_main_path_only(monkeypatch):
    assert 'ask_user' not in agent_tools.catalog() and agent_tools.find('ask_user') is None
    monkeypatch.setattr(agent_tools, 'settings', dataclasses.replace(agent_tools.settings, agent_main_path=True))
    catalog = agent_tools.catalog()
    assert 'ask_user' in catalog and 'ask' not in catalog and catalog['ask_user']['terminal']
    assert 'Chỉ hỏi khi thiếu một thông tin thật sự quyết định' in catalog['ask_user']['description']


# --- Answers checked against their questions ------------------------------------------------------------------------

def card_of(*items):
    return {'id': str(uuid4()), 'questions': [AskQuestion.model_validate(item).model_dump(mode='json') for item in items]}


def answer(card, **answers):
    return AskUserAnswer(question_id=card['id'], answers=answers)


def test_each_kind_of_answer_is_normalized():
    card = card_of(*ALL_KINDS, {'id': 'save', 'question': 'Lưu luôn?', 'type': 'confirm'})
    result = questions.normalized(card, answer(card, when={'value': 'Tối thứ 6'}, subjects={'value': ['Vật lý', 'Tin học']},
                                               hours={'value': 2.0}, save={'value': False}))
    assert [item['answer'] for item in result] == ['Tối thứ 6', ['Vật lý', 'Tin học'], questions.NO_ANSWER, 2, 'Không']


def test_khac_is_the_students_own_words():
    card = card_of(CHOICE)
    [result] = questions.normalized(card, answer(card, when={'other': '  Chiều  Chủ nhật '}))
    assert result == {'id': 'when', 'question': CHOICE['question'], 'answer': 'Chiều Chủ nhật', 'other': 'Chiều Chủ nhật'}


@pytest.mark.parametrize('given', [
    {},                                                       # required, not answered
    {'when': {'value': 'Tối Chủ nhật'}},                      # not an option
    {'when': {'value': ['Tối thứ 6']}},
    {'nope': {'value': 'x'}},                                 # no such question
])
def test_an_answer_that_does_not_fit_is_refused(given):
    card = card_of(CHOICE)
    with pytest.raises(ValueError):
        questions.normalized(card, answer(card, **given))


@pytest.mark.parametrize('value', [0, 5, True, 'hai', float('inf')])
def test_a_number_must_be_a_number_within_its_bounds(value):
    card = card_of(ALL_KINDS[3])
    with pytest.raises(ValueError):
        questions.normalized(card, answer(card, hours={'value': value}))


# --- Pause and resume -----------------------------------------------------------------------------------------------

def test_the_run_stops_at_the_card_and_goes_on_with_the_choice(client, monkeypatch):
    session, card, decide = ask_first(client, monkeypatch, then=[('finish', {})])
    stored = chat_store.get_state(session)['agent_run']
    assert stored['status'] == 'needs_information' and stored['question']['id'] == card['question_id']
    assert card['questions'][0]['options'][0] | {'description': None} == {'label': 'Tối thứ 6', 'recommended': True,
                                                                       'description': None}
    response = post(client, session, 'Tối thứ 6',
                    ask_user={'question_id': card['question_id'], 'answers': {'when': {'value': 'Tối thứ 6'}}})
    assert response.status_code == 200, response.text
    assert decide.last_result() == {'answers': [{'id': 'when', 'question': CHOICE['question'], 'answer': 'Tối thứ 6'}]}
    assert decide.contexts[-1]['followup'] is None  # the card's answer is the ask's result, not a new goal
    assert "'answer': 'Tối thứ 6'" in response.json()['answer']
    state = chat_store.get_state(session)
    assert 'question' not in state['agent_run'] and state['agent_run']['status'] == 'completed'
    assert state[questions.ANSWERED][card['question_id']]['status'] == 'answered'


def test_a_restart_while_the_card_waits_loses_nothing(client, monkeypatch):
    """Nothing waits in memory: a new app (a restarted server) reads the card from the stored chat state."""
    session, card, decide = ask_first(client, monkeypatch, then=[('finish', {})])
    client.__exit__(None, None, None)  # the server stops
    with started() as restarted:
        response = post(restarted, session, 'Sáng thứ 7',
                        ask_user={'question_id': card['question_id'], 'answers': {'when': {'value': 'Sáng thứ 7'}}})
        assert response.status_code == 200, response.text
    assert decide.last_result()['answers'][0]['answer'] == 'Sáng thứ 7'
    client.__enter__()


def test_a_second_answer_never_runs_the_agent_again(client, monkeypatch):
    session, card, decide = ask_first(client, monkeypatch, then=[('finish', {})])
    body = {'question': 'Tối thứ 6', 'session_id': session, 'request_id': str(uuid4()),
            'ask_user': {'question_id': card['question_id'], 'answers': {'when': {'value': 'Tối thứ 6'}}}}
    first = client.post('/v1/chat', json=body)
    assert first.status_code == 200
    calls = len(decide.contexts)
    assert client.post('/v1/chat', json=body).json() == first.json()  # the same request: its first answer again
    again = client.post('/v1/chat', json={**body, 'request_id': str(uuid4())})  # a second press
    assert again.status_code == 409 and again.json()['detail'] == questions.ALREADY
    assert len(decide.contexts) == calls


def test_bo_qua_lets_the_agent_choose_a_default(client, monkeypatch):
    session, card, decide = ask_first(client, monkeypatch, then=[('finish', {})])
    response = post(client, session, 'Bỏ qua câu hỏi', ask_user={'question_id': card['question_id'], 'skipped': True})
    assert response.status_code == 200, response.text
    assert decide.last_result() == {'skipped': True, 'instruction': questions.SKIPPED}
    assert chat_store.get_state(session)[questions.ANSWERED][card['question_id']]['status'] == 'skipped'


def test_a_message_typed_instead_is_the_answer(client, monkeypatch):
    session, card, decide = ask_first(client, monkeypatch, then=[('finish', {})])
    response = post(client, session, 'tiếp tục')  # even "tiếp tục": the run that asked gets it
    assert response.status_code == 200, response.text
    assert decide.last_result() == {'answered_by_message': 'tiếp tục', 'instruction': questions.BY_MESSAGE}
    late = post(client, session, 'x', ask_user={'question_id': card['question_id'], 'skipped': True})
    assert late.status_code == 409  # the card closed with the message


def expire(session):
    state = chat_store.get_state(session)
    state['agent_run']['question']['expires_at'] = (datetime.now().astimezone() - timedelta(minutes=1)).isoformat()
    chat_store.put_state(session, state)


def test_after_the_timeout_the_card_is_refused_and_a_message_says_so(client, monkeypatch):
    session, card, decide = ask_first(client, monkeypatch, then=[('finish', {})])
    expire(session)
    late = post(client, session, 'Tối thứ 6',
                ask_user={'question_id': card['question_id'], 'answers': {'when': {'value': 'Tối thứ 6'}}})
    assert late.status_code == 410 and late.json()['detail'] == questions.EXPIRED
    assert client.get(f'/v1/chat/sessions/{session}/messages').json()['question']['expired'] is True
    response = post(client, session, 'Tối thứ 6 nhé')
    assert response.status_code == 200, response.text
    assert decide.last_result()['timed_out'] is True and decide.last_result()['message'] == 'Tối thứ 6 nhé'


def test_the_timeout_is_configurable(client, monkeypatch):
    monkeypatch.setattr(questions, 'settings', dataclasses.replace(questions.settings, ask_user_timeout_minutes=5))
    session, card, _ = ask_first(client, monkeypatch)
    stored = chat_store.get_state(session)['agent_run']['question']
    waited = datetime.fromisoformat(stored['expires_at']) - datetime.fromisoformat(stored['asked_at'])
    assert waited == timedelta(minutes=5) and card['expires_at'] == stored['expires_at']


@pytest.mark.parametrize('change, status', [
    (lambda session, card: (session, str(uuid4()), {'when': {'value': 'Tối thứ 6'}}), 404),        # wrong question_id
    (lambda session, card: (str(uuid4()), card['question_id'], {'when': {'value': 'Tối thứ 6'}}), 404),  # wrong session
    (lambda session, card: (session, card['question_id'], {'when': {'value': 'Tối Chủ nhật'}}), 422),   # not an option
    (lambda session, card: (session, card['question_id'], {}), 422),                                # required, missing
])
def test_an_answer_for_another_question_or_session_is_refused(client, monkeypatch, change, status):
    session, card, decide = ask_first(client, monkeypatch, then=[('finish', {})])
    target, question_id, answers = change(session, card)
    response = post(client, target, 'x', ask_user={'question_id': question_id, 'answers': answers})
    assert response.status_code == status, response.text
    assert len(decide.contexts) == 1  # nothing ran
    assert chat_store.get_state(session)['agent_run']['question']['id'] == card['question_id']  # still waiting


def test_an_answer_needs_a_conversation(client):
    response = client.post('/v1/chat', json={'question': 'x', 'ask_user': {'question_id': str(uuid4()), 'skipped': True}})
    assert response.status_code == 422


def test_only_one_card_waits_per_conversation(client, monkeypatch):
    second = {'id': 'hours', 'question': 'Mấy giờ?', 'type': 'number', 'min': 1, 'max': 4}
    session, card, decide = ask_first(client, monkeypatch, then=[('ask_user', {'questions': [second]}), ('finish', {})])
    response = post(client, session, 'Tối thứ 6',
                    ask_user={'question_id': card['question_id'], 'answers': {'when': {'value': 'Tối thứ 6'}}})
    newer = [action for action in response.json()['actions'] if action['type'] == 'ask_user'][0]
    assert chat_store.get_state(session)['agent_run']['question']['id'] == newer['question_id'] != card['question_id']
    old = post(client, session, 'x', ask_user={'question_id': card['question_id'], 'skipped': True})
    assert old.status_code == 409


def test_a_reloaded_page_sees_each_card_as_it_is(client, monkeypatch):
    session, card, _ = ask_first(client, monkeypatch, then=[('finish', {})])
    waiting = client.get(f'/v1/chat/sessions/{session}/messages').json()
    assert waiting['question'] == {'question_id': card['question_id'], 'expires_at': card['expires_at'], 'expired': False}
    assert 'ask_user' in [action['type'] for action in waiting['messages'][-1]['payload']['actions']]
    post(client, session, 'Tối thứ 6',
         ask_user={'question_id': card['question_id'], 'answers': {'when': {'value': 'Tối thứ 6'}}})
    done = client.get(f'/v1/chat/sessions/{session}/messages').json()
    assert done['question'] is None
    assert done['answered_questions'][card['question_id']]['answers'] == {'when': {'value': 'Tối thứ 6'}}


def test_the_old_plain_ask_becomes_a_card_on_the_main_path(client, monkeypatch):
    monkeypatch.setattr(agent_runtime, 'decide', Decisions(('ask', {'question': 'Môn nào?'})))
    response = post(client, str(uuid4()), 'Lập lịch ôn thi')
    [card] = [action for action in response.json()['actions'] if action['type'] == 'ask_user']
    [question] = card['questions']
    assert (question['id'], question['question'], question['type'], question['options']) == ('answer', 'Môn nào?', 'text', [])


def test_the_trace_records_the_question_the_answer_and_the_wait(client, monkeypatch):
    seen = []
    real = agent_runtime.tracing.observe

    @contextmanager
    def observe(name, **kwargs):
        with real(name, **kwargs) as span:
            seen.append((name, kwargs))
            yield span
    monkeypatch.setattr(agent_runtime.tracing, 'observe', observe)
    session, card, _ = ask_first(client, monkeypatch, then=[('finish', {})])
    post(client, session, 'Bỏ qua', ask_user={'question_id': card['question_id'], 'skipped': True})
    [(name, kwargs)] = [item for item in seen if item[0] == 'ask_user']
    assert kwargs['metadata']['question_id'] == card['question_id'] and kwargs['metadata']['outcome'] == 'skipped'
    assert kwargs['metadata']['wait_seconds'] >= 0 and kwargs['as_type'] == 'tool'



def test_the_answer_writer_is_told_what_the_student_chose(monkeypatch):
    """The final answer follows the card's answer, and says which default it chose after a skip (ASKED_NOTE)."""
    seen = {}
    monkeypatch.setattr(agent_answer, 'write', lambda goal, results, **kwargs: seen.update(kwargs) or reply('ok', 'done'))
    skipped = {'skipped': True, 'instruction': questions.SKIPPED}
    agent_answer.compose('Lập lịch ôn thi', [{'tool': 'ask_user', 'arguments': {'questions': [CHOICE]}, 'result': skipped}])
    assert seen['asked'] == [skipped]
    agent_answer.compose('Quy chế học lại?', [])
    assert seen['asked'] == []  # no card in the run: nothing more is sent


def test_small_talk_while_a_card_waits_goes_to_the_run(client, monkeypatch):
    monkeypatch.setattr(chat_api, 'small_talk_answer', lambda *a: (_ for _ in ()).throw(AssertionError('small talk')))
    session, card, decide = ask_first(client, monkeypatch, then=[('finish', {})])
    assert post(client, session, 'cảm ơn').status_code == 200
    assert decide.last_result()['answered_by_message'] == 'cảm ơn'
