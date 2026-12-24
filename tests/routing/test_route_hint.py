"""The keyword rules' guess the agent loop's model gets as ``suggested_skill`` (app/core/chat/route_hint.py)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.chat import route_hint

CASES = Path(__file__).resolve().parents[2] / "evals" / "agent" / "skill_choice.jsonl"


@pytest.mark.parametrize("text, skill", [
    ("Soạn đơn/email: ", "student-requests"),
    ("Danh sách kỹ năng của tôi", "custom-skills"),
    ("Ngắt kết nối Google Calendar", "connections"),
    ("Xem lịch học ở đâu", "student-qa"),
])
def test_the_rules_guess(text, skill):
    assert route_hint.suggested(text) == skill


@pytest.mark.parametrize("text", [
    "", "x" * 600,
    "Google Calendar đã kết nối chưa?",      # reminder_channels answers it, not the card
    "GPA kỳ này bao nhiêu", "CPA hiện tại là bao nhiêu", "Điểm thi Giải tích 1 được mấy điểm?",
    "Lớp 123456 học phòng nào?", "IT3080 có những lớp nào?", "Lớp tiếp theo ở đâu", "Lịch của mình tuần sau thế nào?",
    "tôi là ai", "bot này làm được những gì thế", "Dự án Mạng máy tính có tài liệu gì?",
    "Còn bao nhiêu tín chỉ nữa thì tốt nghiệp?", "diem thi cua minh xem o dau", "Các việc đang giữ là gì?",
])
def test_no_guess_where_a_newer_tool_may_answer(text):
    assert route_hint.suggested(text) is None


def test_a_guess_agrees_with_the_labelled_cases():
    """Every guess on the labelled messages is their label: a rule change that misleads the model shows here."""
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]
    guesses = {case["id"]: (route_hint.suggested(case["text"]), case["expect"]) for case in cases if not case.get("state")}
    given = {key: pair for key, pair in guesses.items() if pair[0] is not None}
    assert len(given) > 50 and {key: pair for key, pair in given.items() if pair[0] != pair[1]} == {}
