"""An answer that names «Cho phép một lần» with no card on screen (agent/card_claims.py)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.agent import card_claims
from app.core.agent import runtime as agent_runtime
from app.core.tasks import intents as task_intents
from app.main import app
from tests.agent.test_agent_main_path import Decisions, ask

CLAIM = "Bản nháp đã sẵn sàng, bạn bấm «Cho phép một lần» để ghi."
EVENT = {"title": "Họp nhóm", "day": "2099-12-09", "start": "14:30", "end": "15:30"}


@pytest.fixture
def client():
    with TestClient(app) as http:
        yield http


def answers(*texts):
    left = list(texts)

    def create(**kwargs):
        message = SimpleNamespace(content=left.pop(0))
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=message)])

    model = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    return patch.object(task_intents, "OpenAI", lambda **kwargs: model)


def test_the_run_goes_on_and_makes_the_card(client, monkeypatch):
    decide = Decisions(("finish", {}), ("draft_calendar_change", {"operation": "add", "events": [EVENT]}))
    monkeypatch.setattr(agent_runtime, "decide", decide)
    with answers(CLAIM):
        result = ask(client, "Làm lại giúp mình: thêm lịch họp nhóm 9/12/2099 lúc 14h30", str(uuid4()))
    assert result["task_status"] == "awaiting_confirmation" and CLAIM not in result["answer"]
    assert decide.contexts[1]["observations"][-1]["error"] == card_claims.GO_ON


def test_a_second_claim_says_there_is_no_button(client, monkeypatch):
    monkeypatch.setattr(agent_runtime, "decide", Decisions(("finish", {}), ("finish", {})))
    with answers(CLAIM, CLAIM):
        result = ask(client, "Làm lại giúp mình", str(uuid4()))
    assert result["answer"].endswith(card_claims.NO_CARD.strip())


def test_a_question_about_the_button_is_answered(client, monkeypatch):
    monkeypatch.setattr(agent_runtime, "decide", Decisions(("finish", {})))
    text = "Nút «Cho phép một lần» chạy đúng thao tác trên thẻ."
    with answers(text):
        assert ask(client, "Nút Cho phép một lần để làm gì?", str(uuid4()))["answer"] == text
