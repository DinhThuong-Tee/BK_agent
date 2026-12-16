from collections import Counter

from app.skill_runtime.student_qa.regulations.retrieval import Passage, RetrievedPassage
from scripts.eval_hybrid_regulations import acceptance, metrics, summarize


def result(pid: str, source: str, section: str) -> RetrievedPassage:
    return RetrievedPassage(Passage(pid, source, section, "text", Counter(), set()), 1.0)


def test_metrics_use_unique_source_labels_and_top_k_order():
    row = {
        "case": {"id": "example", "category": "hoc_vu",
                 "acceptable_sources": ["right.md", "right.md"],
                 "expected_sections": ["Đúng"]},
        "bm25": [result("a", "wrong.md", "Sai"), result("b", "right.md", "Đúng")],
        "rrf60": [result("b", "right.md", "Đúng"), result("a", "wrong.md", "Sai")],
        "rrf20": [result("b", "right.md", "Đúng"), result("a", "wrong.md", "Sai")],
        "duration_ms": {"bm25": 1, "rrf60": 2, "rrf20": 2},
    }
    assert metrics([row], "bm25", 1)["source_hit"] == 0
    assert metrics([row], "bm25", 2)["source_recall"] == 1
    assert metrics([row], "rrf60", 1)["section_hit"] == 1


def test_acceptance_rejects_top3_hit_loss_even_if_top6_recovers():
    row = {
        "case": {"id": "cb002", "category": "canh_bao",
                 "acceptable_sources": ["right.md"], "expected_sections": ["Đúng"]},
        "bm25": [result("a", "right.md", "Đúng"), result("b", "wrong.md", "Sai"),
                 result("c", "other.md", "Sai"), result("d", "third.md", "Sai")],
        "rrf60": [result("b", "wrong.md", "Sai"), result("c", "other.md", "Sai"),
                  result("d", "third.md", "Sai"), result("a", "right.md", "Đúng")],
        "rrf20": [result("b", "wrong.md", "Sai"), result("c", "other.md", "Sai"),
                  result("d", "third.md", "Sai"), result("a", "right.md", "Đúng")],
        "duration_ms": {"bm25": 1, "rrf60": 2, "rrf20": 2},
    }
    group = summarize([row])
    case = {"id": "cb002", "category": "canh_bao", "expected_sources": ["right.md"],
            "expected_sections": ["Đúng"],
            **{key: [{"source": item.passage.source, "section": item.passage.section}
                     for item in row[key]] for key in ("bm25", "rrf60", "rrf20")}}
    verdict = acceptance(group, [case], "rrf60")
    assert not verdict["passed"]
    assert any("top3 source_hit" in reason for reason in verdict["violations"])
