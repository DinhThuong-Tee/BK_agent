"""What the agent does after a refused step: it reads why its arguments were refused, and may send the same draft again
once it has read something new. No model call.

From the failed cases lop05 and lich08 of evals/agent/multi_step.jsonl (2026-12-23)."""
from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from app import chat_store
from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.skill_runtime.personal_calendar import calendar_store
from app.skill_runtime.personal_calendar.agent_tools import SLOT_CHANGED
from tests.agent.test_agent_main_path import Decisions, ask, client, flag  # noqa: F401 (fixtures)

LONG = ('read_schedule', {'from_day': '2099-01-05', 'to_day': '2099-05-25'})
SHORT = ('read_schedule', {'from_day': '2099-01-05', 'to_day': '2099-01-12'})
FIND = ('find_free_slots', {'from_day': '2099-01-05', 'to_day': '2099-01-06', 'window_start': '18:00', 'window_end': '22:00',
                            'duration_minutes': 90, 'strategy': 'spread'})
DRAFT = ('draft_calendar', {'slot_id': '2099-01-05T18:00', 'title': 'Ôn Xác suất'})


def decide(monkeypatch, *steps):
    decisions = Decisions(*steps)
    monkeypatch.setattr(agent_runtime, 'decide', decisions)
    return decisions


def test_a_range_too_long_says_so_and_what_to_do(client, flag, monkeypatch):
    decisions = decide(monkeypatch, LONG, SHORT, ('finish', {}))
    ask(client, 'Lịch hằng tuần của mình có gì?', str(uuid4()))
    refused = decisions.contexts[1]['observations'][-1]
    assert refused['error'].startswith('Đầu vào không hợp lệ') and '31 ngày' in refused['error']
    assert 'hằng tuần' in refused['error'] and refused['arguments'] == LONG[1]
    assert 'result' in decisions.contexts[2]['observations'][-1]


def test_a_wrong_field_is_named_without_its_value():
    with pytest.raises(ValidationError) as failed:
        agent_tools.find('read_schedule').arguments.model_validate({'from_day': 'bí mật', 'to_day': '2099-01-05'})
    message = agent_tools.argument_error(failed.value)
    assert 'from_day' in message and 'bí mật' not in message


def test_slots_found_in_one_message_serve_the_next(client, flag, monkeypatch):
    session = str(uuid4())
    decide(monkeypatch, FIND, ('finish', {}))
    ask(client, 'Tìm giờ ôn Xác suất tối 5/1/2099.', session)
    decide(monkeypatch, DRAFT)
    result = ask(client, 'Ổn rồi, lập bản nháp lịch đi.', session)
    assert result['task_status'] == 'awaiting_confirmation', result['answer']


def test_a_slot_taken_since_then_makes_no_draft(client, flag, monkeypatch):
    session = str(uuid4())
    decide(monkeypatch, FIND, ('finish', {}))
    ask(client, 'Tìm giờ ôn Xác suất tối 5/1/2099.', session)
    calendar_store.save_events([{'id': 'x', 'title': 'Họp', 'day': '2099-01-05', 'start': '18:00:00', 'end': '19:00:00',
                                 'reminder_minutes': 15}])
    decide(monkeypatch, DRAFT)
    result = ask(client, 'Ổn rồi, lập bản nháp lịch đi.', session)
    assert result['answer'].startswith(SLOT_CHANGED)
    assert not chat_store.get_state(session).get('pending')


def test_a_refused_draft_may_be_sent_again_after_a_new_search(client, flag, monkeypatch):
    decisions = decide(monkeypatch, DRAFT, FIND, DRAFT)
    result = ask(client, 'Đặt lịch ôn Xác suất tối 5/1/2099.', str(uuid4()))
    assert decisions.contexts[1]['observations'][-1]['error']
    assert result['task_status'] == 'awaiting_confirmation', result['answer']


def test_a_refused_draft_sent_again_at_once_is_not_run(client, flag, monkeypatch):
    decide(monkeypatch, DRAFT, DRAFT)
    session = str(uuid4())
    ask(client, 'Đặt lịch ôn Xác suất tối 5/1/2099.', session)
    assert not chat_store.get_state(session).get('pending')
