"""Verify the versioned public BM25 citation snapshot without updating it."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.contracts.regulations import RegulationSearchInput
from app.schemas import RetrievalMode
from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings
from scripts.eval_regulations import load_cases


BASELINE = ROOT / "evals" / "regulations" / "snapshot-after-line34-only.json"


def snapshot():
    cases = load_cases(ROOT / "evals/regulations/real.jsonl")
    old_report = json.loads((ROOT / "evals/regulations/model_full_74.json").read_text(encoding="utf-8"))
    old_ids = {row["id"] for row in old_report["cases"]}
    assert len(old_ids) == 74
    assert len(cases) == 82 and len({case["id"] for case in cases}) == 82
    assert len({case["id"] for case in cases} - old_ids) == 8
    config = AppSettings(graph_enabled=False, embedding_hybrid_enabled=False,
                         regulations_context_variant="off", linear_top_k=6)
    service = StudentAdvisoryService(config)
    assert len(service.linear.passages) == 328
    records = []
    for case in cases:
        result = service.regulations_tool.search(RegulationSearchInput(
            query=case["question"], mode=RetrievalMode.LINEAR,
        ))
        assert result.retrieval.selected_mode is RetrievalMode.LINEAR
        citations = [{key: getattr(citation, key) for key in
                      ("id", "source", "section", "excerpt", "score", "retriever")}
                     for citation in result.citations]
        records.append({"id": case["id"], "group": "old_74" if case["id"] in old_ids else "new_8",
                        "citations": citations})
    return {"passages": 328, "graph_enabled": False, "embedding_hybrid_enabled": False,
            "top_k": 6, "forced_mode": "linear", "cases": records}


def main():
    current = snapshot()
    if sys.argv[1:] not in ([], ["--verify"]):
        raise SystemExit("use --verify")
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    old = {row["id"]: row for row in baseline["cases"]}
    new = {row["id"]: row for row in current["cases"]}
    matched_cases = sum(old[case_id] == new[case_id] for case_id in old.keys() & new.keys())
    matched_citations = sum(
        sum(left == right for left, right in zip(old[case_id]["citations"], new[case_id]["citations"]))
        for case_id in old.keys() & new.keys()
    )
    total_citations = sum(len(row["citations"]) for row in baseline["cases"])
    differences = [case_id for case_id in old if old[case_id] != new.get(case_id)]
    equal = current == baseline
    print(json.dumps({"equal": equal, "matched_cases": matched_cases,
                      "total_cases": len(baseline["cases"]),
                      "matched_citations": matched_citations,
                      "total_citations": total_citations,
                      "different_ids": differences}))
    if not equal:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
