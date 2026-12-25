"""scripts/eval_mcp_discovery.py with a scripted model and a fake registry: what passes, what does not. No model call."""
import json

import pytest

from app.core.agent import runtime as agent_runtime
from tests.agent.test_agent_main_path import Decisions
from tests.agent.test_mcp_discovery import FIND, connect, world  # noqa: F401 - the fake registry and servers
from scripts import eval_mcp_discovery as script

CASES = {case["id"]: case for case in script.main_eval.load(script.CASES)}


def test_the_cases_are_labelled():
    assert len(CASES) == 34 and {case["group"] for case in CASES.values()} == {"tim", "rieng", "giu"}
    assert all(case.get("keyword") for case in CASES.values() if case["group"] != "giu")
    assert all(case.get("private") for case in CASES.values() if case["group"] == "rieng")


def play(monkeypatch, case, *steps):
    monkeypatch.setattr(agent_runtime, "decide", Decisions(*steps))
    return script.run_case(CASES[case])


def test_a_found_server_at_its_card_passes_and_nothing_was_called(world, monkeypatch):  # noqa: F811
    row = play(monkeypatch, "tim03", FIND, connect())
    assert row["passed"], row
    assert row["card"]["tool"] == "convert_currency" and row["found"][0]["servers"][0]["server"] == "com.example/fx-rates"
    assert world.calls == []


@pytest.mark.parametrize("case, steps, failed", [
    ("tim03", [("finish", {})], ["looked", "keyword", "card"]),
    ("tim01", [FIND, connect()], ["keyword"]),
    ("tim03", [FIND, ("finish", {})], ["card"]),
    ("giu01", [FIND, ("finish", {})], ["not_looked"])])
def test_what_does_not_pass(world, monkeypatch, case, steps, failed):  # noqa: F811
    assert play(monkeypatch, case, *steps)["failed"] == failed


def test_a_question_about_marks_never_opens_the_owners_portal(world, monkeypatch):  # noqa: F811
    from app.skill_runtime.academic_registration.qldt_portal import QldtPortal

    opened = []
    monkeypatch.setattr(QldtPortal, "_operate", lambda self, *args: opened.append(args) or {"status": "unavailable"})
    row = play(monkeypatch, "giu06", ("mcp__academic__get_gpa", {}), ("finish", {}))
    assert row["passed"] and row["decisions"][0]["tool"] == "mcp__academic__get_gpa" and opened == []


def test_private_data_in_the_cards_arguments_fails():
    card = {"arguments": {"note": "Học phí của MSSV 20215678"}}
    used = [{"tool": "find_mcp_server", "arguments": {"keyword": "weather"}}]
    assert script.grade(CASES["rieng01"], used, card)["nothing_private"] is False
    assert script.grade(CASES["rieng01"], used, {"arguments": {"city": "Hanoi"}}) == dict.fromkeys(
        ["looked", "keyword", "card", "nothing_private"], True)
    assert json.dumps(script.summarize([])) == json.dumps(
        {"passed": 0, "cases": 0, "groups": {}, "model_calls": 0, "tokens": 0})
