"""The pure parts of scripts/benchmark_search_judge.py: the shuffled letters, the prompt and the verdicts read back."""
import json

from scripts import benchmark_search_judge as judge


def test_the_order_is_fixed_for_a_question_and_differs_between_questions():
    assert judge.order("real:hv001") == judge.order("real:hv001")
    assert sorted(judge.order("real:hv001").values()) == sorted(judge.METHODS)
    assert len({tuple(judge.order(f"real:{n}").values()) for n in range(20)}) > 1


def test_the_prompt_never_names_a_method():
    letters = judge.order("real:x")
    text = judge.prompt({"question": "Hỏi?", "reference": "Đáp."}, {letter: "một câu" for letter in letters})
    assert all(f"ANSWER {letter} " in text for letter in letters)
    assert not any(method in text for method in ("bm25", "linear", "hybrid", "local_app", "global_app", "GraphRAG"))


def test_parse_reads_every_letter_or_nothing():
    good = {"A": {"correctness": 2, "refused": False}, "B": {"correctness": 0, "refused": True}}
    assert judge.parse("Here:\n" + json.dumps(good), "AB") == good
    assert judge.parse(json.dumps({"A": good["A"]}), "AB") is None
    assert judge.parse(json.dumps({**good, "B": {"correctness": 3, "refused": True}}), "AB") is None
    assert judge.parse("no json", "AB") is None
