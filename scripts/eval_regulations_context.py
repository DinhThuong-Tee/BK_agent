"""Offline BM25/RRF context-citation comparison; never generates model answers."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.skill_runtime.student_qa.regulations.hybrid_retrieval import HybridRegulationRetriever
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
from app.core.settings import AppSettings
from app.skill_runtime.student_qa.regulations.context_selection import RegulationSelection, select_regulation_passages


METRICS = ("source_recall", "section_recall", "source_hit", "section_hit")
VARIANTS = ("current_bm25_6", "compare_bm25_3", "a", "a_bm25_6", "a2", "a3")


def score_selection(case: dict, selection: RegulationSelection) -> dict:
    """Score citations and context independently using the existing label rules."""
    from scripts.source_refs import reference, recall
    def score(passages):
        sources = [reference(item.passage.source, item.passage.section, item.passage.text) for item in passages]
        sections = {item.passage.section.casefold() for item in passages}
        expected_sources = case["acceptable_sources"]
        source_recall = recall(expected_sources, sources)
        expected_sections = case["expected_sections"]
        section_hits = [any(expected.casefold() in found for found in sections)
                        for expected in expected_sections]
        return {
            "source_recall": source_recall,
            "section_recall": sum(section_hits) / len(section_hits) if section_hits else None,
            "source_hit": int(bool(source_recall)) if source_recall is not None else None,
            "section_hit": int(any(section_hits)) if section_hits else None,
        }

    context_ids = {item.passage.id for item in selection.context}
    citation_ids = {item.passage.id for item in selection.citations}
    if not citation_ids <= context_ids:
        raise AssertionError("Citation outside model context")
    return {"citation": score(selection.citations), "context": score(selection.context)}


def _passages(items):
    return [{"id": item.passage.id, "source": item.passage.source,
             "section": item.passage.section,
             "excerpt": item.passage.text[:280].replace("\n", " "),
             "score": item.score, "retriever": item.score_kind}
            for item in items]


def _summary(rows: list[dict], variant: str, field: str) -> dict:
    result = {}
    for metric in METRICS:
        values = [row["variants"][variant]["scores"][field][metric] for row in rows]
        present = [value for value in values if value is not None]
        result[metric] = round(sum(present) / len(present), 4) if present else None
        if metric.endswith("_hit"):
            result[metric + "_count"] = sum(present)
            result[metric + "_denominator"] = len(present)
    return result


def _changes(rows: list[dict], baseline: str, candidate: str, field: str) -> dict:
    changes = {}
    for metric in METRICS:
        wins, losses = [], []
        for row in rows:
            old = row["variants"][baseline]["scores"][field][metric]
            new = row["variants"][candidate]["scores"][field][metric]
            if old is None or new is None:
                continue
            if new > old + 1e-9:
                wins.append(row["id"])
            elif new < old - 1e-9:
                losses.append(row["id"])
        changes[metric] = {"wins": wins, "losses": losses}
    return changes


def _percentile(values: list[float], proportion: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(proportion * len(ordered)) - 1)], 2)


def _group(rows: list[dict]) -> dict:
    categories = defaultdict(list)
    for row in rows:
        categories[row["category"]].append(row)
    summaries = {}
    for name, group in {"overall": rows, **dict(sorted(categories.items()))}.items():
        a_rows = [row["variants"]["a"] for row in group]
        valid_overlap = [item["bm25_overlap"] for item in a_rows
                         if item["bm25_overlap"] is not None]
        summaries[name] = {
            "count": len(group),
            "scores": {variant: {field: _summary(group, variant, field)
                                 for field in ("citation", "context")}
                       for variant in VARIANTS},
            "a_overlap_lt3": sum(value < 3 for value in valid_overlap),
            "a_empty_intersection": sum(item["fallback_reason"] == "empty_intersection"
                                        for item in a_rows),
            "a_hybrid_unavailable": sum(item["fallback_reason"] == "hybrid_unavailable"
                                        for item in a_rows),
            "a_overlap_denominator": len(valid_overlap),
            "displayed_citations_current": sum(len(row["variants"]["current_bm25_6"]["citations"])
                                               for row in group),
            "displayed_citations_a": sum(len(item["citations"]) for item in a_rows),
            "displayed_citations_a_bm25_6": sum(len(row["variants"]["a_bm25_6"]["citations"])
                                                   for row in group),
        }
    return summaries


def evaluate(cases_path: Path, old_report: Path, output: Path) -> dict:
    cases = [json.loads(line) for line in cases_path.read_text(encoding="utf-8").splitlines()
             if line.strip()]
    old_ids = {row["id"] for row in json.loads(old_report.read_text(encoding="utf-8"))["cases"]}
    if len(old_ids) != 74 or len(cases) != 82 or len({case["id"] for case in cases}) != 82:
        raise ValueError("Expected exactly 74 old IDs and 8 new IDs")
    if len({case["id"] for case in cases} - old_ids) != 8:
        raise ValueError("The eight new IDs are not distinct from the old set")
    config = AppSettings()
    bm25 = LinearGraphRetriever(config.input_dir)
    hybrid = HybridRegulationRetriever(bm25, config.embedding_index_path,
                                       enabled=True, rrf_k=config.embedding_rrf_k,
                                       model_dir=config.embedding_model_dir)
    model_started = time.perf_counter()
    hybrid._ready()[1].encode_query("kiểm tra model local")
    model_load_ms = round((time.perf_counter() - model_started) * 1000, 2)
    rows = []
    latency = defaultdict(list)
    for case in cases:
        question = case["question"]
        started = time.perf_counter()
        lexical = bm25.search(question, 6)
        latency["current_bm25_6"].append((time.perf_counter() - started) * 1000)
        selections = {
            "current_bm25_6": RegulationSelection(lexical, lexical, "off"),
            "compare_bm25_3": RegulationSelection(lexical, lexical[:3], "off"),
        }
        for variant, citation_limit in (("a", 3), ("a_bm25_6", 6), ("a2", 3), ("a3", 6)):
            started = time.perf_counter()
            selections[variant] = select_regulation_passages(
                question, hybrid, bm25, 6,
                variant=variant if variant in ("a2", "a3") else "a", hybrid_enabled=True,
                bm25_citation_limit=citation_limit,
            )
            latency[variant].append((time.perf_counter() - started) * 1000)
            if selections[variant].fallback_reason == "hybrid_unavailable":
                raise RuntimeError("Local hybrid model/index unavailable; refusing a misleading eval")
        rows.append({
            "id": case["id"], "category": case["category"],
            "group": "old_74" if case["id"] in old_ids else "new_8",
            "unanswerable": case["unanswerable"],
            "variants": {name: {
                "context": _passages(selected.context),
                "citations": _passages(selected.citations),
                "scores": score_selection(case, selected),
                "fallback_reason": selected.fallback_reason,
                "bm25_overlap": selected.bm25_overlap,
                "bm25_candidates": selected.bm25_candidates,
            } for name, selected in selections.items()},
        })
    old_rows = [row for row in rows if row["group"] == "old_74"]
    new_rows = [row for row in rows if row["group"] == "new_8"]
    report = {
        "evaluation": "retrieval_only_context_citation_split",
        "cases_sha256": hashlib.sha256(cases_path.read_bytes()).hexdigest(),
        "rrf_k": config.embedding_rrf_k,
        "graph_enabled": False,
        "model_answer_calls": 0,
        "model_load_ms": model_load_ms,
        "passage_count": len(bm25.passages),
        "groups": {"old_74": _group(old_rows), "new_8": _group(new_rows)},
        "latency_ms": {name: {"p50": _percentile(values, .5),
                              "p95": _percentile(values, .95)}
                       for name, values in latency.items()},
        "changes_old_74": {
            "a_citation_top3": _changes(old_rows, "compare_bm25_3", "a", "citation"),
            "a_bm25_6_citation_top6": _changes(old_rows, "current_bm25_6", "a_bm25_6", "citation"),
            "a_context_top6": _changes(old_rows, "current_bm25_6", "a", "context"),
            "a2_citation_top3": _changes(old_rows, "compare_bm25_3", "a2", "citation"),
            "a2_context_top6": _changes(old_rows, "current_bm25_6", "a2", "context"),
            "a3_citation_top6": _changes(old_rows, "current_bm25_6", "a3", "citation"),
            "a3_context_top6": _changes(old_rows, "current_bm25_6", "a3", "context"),
        },
        "changes_new_8": {
            "a_citation_top3": _changes(new_rows, "compare_bm25_3", "a", "citation"),
            "a_bm25_6_citation_top6": _changes(new_rows, "current_bm25_6", "a_bm25_6", "citation"),
            "a_context_top6": _changes(new_rows, "current_bm25_6", "a", "context"),
            "a3_citation_top6": _changes(new_rows, "current_bm25_6", "a3", "citation"),
            "a3_context_top6": _changes(new_rows, "current_bm25_6", "a3", "context"),
        },
        "focus": {row["id"]: row["variants"] for row in rows if row["id"] in
                  {"hv004", "hv007", "bl001", "bl003", "ng008", "ct002", "ct003", "cb002"}},
        "cases": rows,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=Path("evals/regulations/real.jsonl"))
    parser.add_argument("--old-report", type=Path,
                        default=Path("evals/regulations/model_full_74.json"))
    parser.add_argument("--output", type=Path,
                        default=Path("reports/eval_runs/hybrid_context_round2_a3.json"))
    args = parser.parse_args()
    if args.output.resolve() in {args.cases.resolve(), args.old_report.resolve()}:
        parser.error("output must be separate from benchmark and previous report")
    report = evaluate(args.cases, args.old_report, args.output)
    print(json.dumps({"output": str(args.output), "old_cases": report["groups"]["old_74"]["overall"]["count"],
                      "new_cases": report["groups"]["new_8"]["overall"]["count"],
                      "model_answer_calls": 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()
