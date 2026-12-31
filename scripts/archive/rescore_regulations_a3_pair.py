"""Rescore saved BM25/A3 answers and export focused evidence, without model calls."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from skills.student_qa.scripts.regulations.retrieval import LinearGraphRetriever
from app.core.settings import AppSettings
from scripts.eval_regulations import (
    _normalize, _refuses, _rule_check, _rule_numbers, _rule_words, load_cases,
)
from scripts.archive.eval_regulations_a3_pair import _save, _summarize


FOCUS_IDS = ("hv001", "cb001", "hv006", "tn001", "cb003", "hv010", "ng001", "hv005")


def _point_passages(point: str, passages: list[dict]) -> list[dict]:
    """Rank lexical candidates; the excerpts still require a human reading."""
    expected_words = _rule_words(point)
    expected_numbers = _rule_numbers(point)
    denominator = len(expected_words) + len(expected_numbers)
    candidates = []
    for passage in passages:
        text = passage["text"]
        matched_words = expected_words & _rule_words(text)
        matched_numbers = expected_numbers & _rule_numbers(text)
        coverage = (len(matched_words) + len(matched_numbers)) / denominator if denominator else 0
        candidates.append({
            "id": passage["id"], "source": passage["source"],
            "section": passage["section"],
            "exact_phrase_present": _normalize(point) in _normalize(text),
            "all_required_numbers_present": expected_numbers <= _rule_numbers(text),
            "matched_numbers": sorted(matched_numbers),
            "word_overlap": round(coverage, 3),
            "text": text,
        })
    return sorted(candidates, key=lambda item: (not item["exact_phrase_present"],
                                               -item["word_overlap"]))[:3]


def rescore(checkpoint: Path, tier1: Path, cases_path: Path,
            output: Path, focus_output: Path) -> dict:
    state = json.loads(checkpoint.read_text(encoding="utf-8"))
    snapshot = json.loads(tier1.read_text(encoding="utf-8"))
    cases = {case["id"]: case for case in load_cases(cases_path)}
    snapshot_rows = {row["id"]: row for row in snapshot["cases"]}
    if len(state["pairs"]) != 74 or not set(state["pairs"]) <= cases.keys():
        raise ValueError("Expected the complete 74-case paired checkpoint")
    if not set(state["pairs"]) <= snapshot_rows.keys():
        raise ValueError("Tier-1 context snapshot is missing paired IDs")

    old_refusals = {}
    for case_id, pair in state["pairs"].items():
        case = cases[case_id]
        old_refusals[case_id] = {
            name: pair["rows"][name].get("refused_unanswerable")
            for name in ("bm25", "a3")
        }
        for name in ("bm25", "a3"):
            row = pair["rows"][name]
            if not pair["valid"] or not row.get("model_success"):
                continue
            if case["unanswerable"]:
                row["refused_unanswerable"] = _refuses(row["answer"])
                row["needs_human_review"] = not row["refused_unanswerable"]
            else:
                row.update(_rule_check(row["answer"], case))
                if row.get("clarification_correct") is False:
                    row["needs_human_review"] = True

    summary = _summarize(state)
    summary["previous_auto_refusals"] = {
        name: sum(bool(values[name]) for values in old_refusals.values())
        for name in ("bm25", "a3")
    }
    summary["rescore_only"] = True
    summary["answer_model_calls"] = 0
    _save(output, {"summary": summary, "pairs": state["pairs"]})

    # Read the existing corpus only to recover full text for the passage IDs
    # saved in tier 1. No embedding or answer model is constructed here.
    passages = {passage.id: passage for passage in
                LinearGraphRetriever(AppSettings().input_dir).passages}
    focus_cases = []
    for case_id in FOCUS_IDS:
        case = cases[case_id]
        pair = state["pairs"][case_id]
        exported = {
            "id": case_id, "question": case["question"],
            "expected_answer": case.get("expected_answer"),
            "required_points": case.get("required_points"),
        }
        for name, snapshot_name in (("bm25", "current_bm25_6"), ("a3", "a3")):
            row = pair["rows"][name]
            context = []
            for item in snapshot_rows[case_id]["variants"][snapshot_name]["context"]:
                passage = passages.get(item["id"])
                if passage is None:
                    raise ValueError(f"Corpus passage missing: {item['id']}")
                context.append({"id": item["id"], "source": item["source"],
                                "section": item["section"], "text": passage.text})
            exported[name] = {
                "answer": row["answer"],
                "rule_pass": not row["needs_human_review"],
                "missing_points": row.get("missing_points", []),
                "missing_numbers": row.get("missing_numbers", []),
                "missing_point_context_candidates": [
                    {"point": point, "passages": _point_passages(point, context)}
                    for point in row.get("missing_points", [])
                ],
                "context_passages": context,
            }
        focus_cases.append(exported)
    _save(focus_output, {
        "note": "Lexical candidates are not proof that a passage supports the point; read full context passages.",
        "count": len(focus_cases), "cases": focus_cases,
    })
    return {"summary": summary, "focus_ids": list(FOCUS_IDS),
            "focus_count": len(focus_cases), "rescore_output": str(output),
            "focus_output": str(focus_output)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path,
                        default=Path("reports/eval_runs/a3_model_pair.json"))
    parser.add_argument("--tier1", type=Path,
                        default=Path("reports/eval_runs/hybrid_context_round2_a3.json"))
    parser.add_argument("--cases", type=Path,
                        default=Path("evals/regulations/real.jsonl"))
    parser.add_argument("--output", type=Path,
                        default=Path("reports/eval_runs/a3_model_pair_rescored.json"))
    parser.add_argument("--focus-output", type=Path,
                        default=Path("reports/eval_runs/a3_focus_review.json"))
    args = parser.parse_args()
    if len({path.resolve() for path in (args.checkpoint, args.tier1, args.cases,
                                       args.output, args.focus_output)}) != 5:
        parser.error("input and output paths must be distinct")
    result = rescore(args.checkpoint, args.tier1, args.cases,
                     args.output, args.focus_output)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
