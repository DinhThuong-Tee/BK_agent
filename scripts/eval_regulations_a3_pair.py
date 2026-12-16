"""Paired answer-model evaluation for BM25 six versus A3 on 74 public cases.

Runs the production service with GraphRAG disabled and no SDK retries. Results
are checkpointed outside Git; never serialize client credentials or print answers.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings
from scripts.eval_regulations import evaluate_case, load_cases


TRIAL_IDS = ("hv001", "hv004", "hv007", "bl003", "ng008", "u002")
INPUT_PRICE = 0.44
OUTPUT_PRICE = 1.32
MAX_COST = 0.35
# Reserve for a request with unknown usage or one whose charge exceeds the
# historical average. The provider's reported usage determines actual cost.
REQUEST_RESERVE = 0.015


def percentile(values: list[float], proportion: float) -> float | None:
    if not values:
        return None
    values = sorted(values)
    return round(values[max(0, math.ceil(len(values) * proportion) - 1)], 2)


def _save(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _cost(row: dict) -> float:
    if row.get("model_input_tokens") is None or row.get("model_output_tokens") is None:
        return REQUEST_RESERVE
    return (row["model_input_tokens"] * INPUT_PRICE
            + row["model_output_tokens"] * OUTPUT_PRICE) / 1_000_000


def _valid(row: dict) -> bool:
    return bool(row.get("model_success") and not row.get("model_response_empty"))


def _summarize(state: dict) -> dict:
    pairs = state["pairs"]
    valid = {case_id: pair for case_id, pair in pairs.items() if pair["valid"]}
    sides = {}
    for name in ("bm25", "a3"):
        rows = [pair["rows"][name] for pair in valid.values()]
        answerable = [row for row in rows if not row["unanswerable"]]
        unanswerable = [row for row in rows if row["unanswerable"]]
        all_attempts = [attempt[name] for pair in pairs.values()
                        for attempt in pair["attempts"] if name in attempt]
        sides[name] = {
            "valid_answerable": len(answerable),
            "rule_pass": sum(not row["needs_human_review"] for row in answerable),
            "valid_unanswerable": len(unanswerable),
            "refused_unanswerable": sum(bool(row.get("refused_unanswerable")) for row in unanswerable),
            "empty_attempts": sum(bool(row.get("model_response_empty")) for row in all_attempts),
            "timeout_attempts": sum(row.get("model_diagnostics", {}).get("provider_exception_type")
                                    in ("APITimeoutError", "TimeoutException") for row in all_attempts),
            "fallback_attempts": sum(row.get("generated_by") == "grounded-fallback"
                                     for row in all_attempts),
            "input_tokens": sum(row.get("model_input_tokens") or 0 for row in all_attempts),
            "output_tokens": sum(row.get("model_output_tokens") or 0 for row in all_attempts),
            "latency_p50_ms": percentile([row["model_elapsed_ms"] for row in rows], .5),
            "latency_p95_ms": percentile([row["model_elapsed_ms"] for row in rows], .95),
            "by_category": {category: {
                "passed": sum(not row["needs_human_review"] for row in answerable
                              if row["category"] == category),
                "total": sum(row["category"] == category for row in answerable),
            } for category in sorted({row["category"] for row in answerable})},
        }
    return {"valid_pairs": len(valid), "attempted_pairs": len(pairs), "sides": sides,
            "cost_usd_including_reserves": round(state["spent_or_reserved_usd"], 6),
            "actual_reported_cost_usd": round(state["actual_reported_cost_usd"], 6),
            "invalid_ids": [case_id for case_id, pair in pairs.items() if not pair["valid"]]}


def run(mode: str, output: Path, review_output: Path) -> dict:
    benchmark = Path("evals/regulations/real.jsonl")
    old_report = Path("evals/regulations/model_full_74.json")
    old_ids = {row["id"] for row in json.loads(old_report.read_text(encoding="utf-8"))["cases"]}
    cases = {case["id"]: case for case in load_cases(benchmark) if case["id"] in old_ids}
    if len(old_ids) != 74 or len(cases) != 74 or not set(TRIAL_IDS) <= old_ids:
        raise ValueError("Expected exactly the 74 original benchmark IDs and six trial IDs")
    config = AppSettings(graph_enabled=False)
    if not config.deepseek_api_key:
        raise RuntimeError("Configured answer-model key is missing")
    services = {
        "bm25": StudentAdvisoryService(replace(
            config, embedding_hybrid_enabled=False, regulations_context_variant="off")),
        "a3": StudentAdvisoryService(replace(
            config, embedding_hybrid_enabled=True, regulations_context_variant="a3")),
    }
    probe = services["a3"].retriever.search(cases[TRIAL_IDS[0]]["question"], 6)
    if len(probe) != 6 or any(item.score_kind != "rrf" for item in probe):
        raise RuntimeError("A3 local hybrid index/model unavailable; no answer-model calls made")
    state = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {
        "benchmark": str(benchmark), "old_case_count": 74,
        "model": config.advisory_model, "graph_enabled": False,
        "sdk_retries": 0, "prices_usd_per_million": {"input": INPUT_PRICE, "output": OUTPUT_PRICE},
        "max_cost_usd": MAX_COST, "actual_reported_cost_usd": 0.0,
        "spent_or_reserved_usd": 0.0, "pairs": {},
    }
    if state["benchmark"] != str(benchmark) or state["old_case_count"] != 74 or state["model"] != config.advisory_model:
        raise ValueError("Checkpoint benchmark or model differs from this run")
    remaining = old_ids - set(TRIAL_IDS)
    # Check the no-answer gate before spending the remaining budget on long
    # answerable cases. This changes evaluation order, never the paired inputs.
    requested = TRIAL_IDS if mode == "trial" else (
        *TRIAL_IDS,
        *sorted(case_id for case_id in remaining if cases[case_id]["unanswerable"]),
        *sorted(case_id for case_id in remaining if not cases[case_id]["unanswerable"]),
    )
    for case_id in requested:
        if case_id in state["pairs"]:
            continue
        attempts = []
        for _ in range(2):  # A failed side requires one fresh, complete pair.
            pair_rows = {}
            for name in ("bm25", "a3"):
                if state["spent_or_reserved_usd"] + REQUEST_RESERVE > MAX_COST:
                    _save(output, state)
                    raise RuntimeError("Cost cap reserve reached; stopped before next request")
                row = evaluate_case(
                    services[name], cases[case_id], with_model=True,
                    input_price_per_million=INPUT_PRICE,
                    output_price_per_million=OUTPUT_PRICE,
                )
                row["unanswerable"] = cases[case_id]["unanswerable"]
                pair_rows[name] = row
                state["spent_or_reserved_usd"] += _cost(row)
                if row.get("model_cost_usd") is not None:
                    state["actual_reported_cost_usd"] += _cost(row)
                # Persist even a half-pair so an interruption cannot hide usage.
                state["incomplete_pair"] = {"id": case_id, "attempts": attempts, "current": pair_rows}
                _save(output, state)
            attempts.append(pair_rows)
            if all(_valid(row) for row in pair_rows.values()):
                break
        state["pairs"][case_id] = {"valid": all(_valid(row) for row in attempts[-1].values()),
                                   "rows": attempts[-1], "attempts": attempts}
        state.pop("incomplete_pair", None)
        _save(output, state)
    summary = _summarize(state)
    review = []
    for case_id, pair in state["pairs"].items():
        if not pair["valid"]:
            continue
        baseline, a3 = pair["rows"]["bm25"], pair["rows"]["a3"]
        if baseline["answer"] == a3["answer"]:
            continue
        review.append({"id": case_id, "question": cases[case_id]["question"],
                       "bm25_answer": baseline["answer"], "a3_answer": a3["answer"],
                       "bm25_missing_points": baseline.get("missing_points", []),
                       "a3_missing_points": a3.get("missing_points", []),
                       "bm25_outside_evidence": baseline.get("outside_evidence", []),
                       "a3_outside_evidence": a3.get("outside_evidence", [])})
    priority = {"hv001": 0, "cb001": 1}
    review.sort(key=lambda item: (priority.get(item["id"], 2), item["id"]))
    _save(review_output, {"count": len(review), "cases": review})
    return summary | {"review_output": str(review_output), "different_answers": len(review)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("trial", "full"))
    parser.add_argument("--output", type=Path,
                        default=Path("reports/eval_runs/a3_model_pair.json"))
    parser.add_argument("--review-output", type=Path,
                        default=Path("reports/eval_runs/a3_model_differences.json"))
    args = parser.parse_args()
    if args.output.resolve() == args.review_output.resolve():
        parser.error("checkpoint and review output must differ")
    print(json.dumps(run(args.mode, args.output, args.review_output), ensure_ascii=False))


if __name__ == "__main__":
    main()
