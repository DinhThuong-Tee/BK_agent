"""Compare BM25 and local E5 RRF on any regulation JSONL; never call answer APIs."""

from __future__ import annotations

import argparse
import ctypes
import json
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.skill_runtime.student_qa.regulations.embedding_index import DEFAULT_INDEX_PATH
from app.skill_runtime.student_qa.regulations.hybrid_retrieval import HybridRegulationRetriever
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
from app.core.settings import AppSettings
from scripts.eval_regulations import load_cases
from scripts.source_refs import reference


FOCUS_IDS = ("hv004", "hv007", "bl001", "bl003", "ng008")


def working_set_bytes() -> int | None:
    if sys.platform != "win32":
        return None

    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
            (name, ctypes.c_size_t) for name in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                "PagefileUsage", "PeakPagefileUsage",
            )
        ]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    ctypes.windll.kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                                        ctypes.c_ulong]
    handle = ctypes.windll.kernel32.GetCurrentProcess()
    if not ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
        return None
    return counters.WorkingSetSize


def percentile_ms(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return round(ordered[int((len(ordered) - 1) * fraction)], 2) if ordered else 0.0


def metrics(rows: list[dict], key: str, k: int) -> dict:
    from scripts.source_refs import reference, recall
    scores = defaultdict(list)
    for row in rows:
        case = row["case"]
        items = row[key][:k]
        sources = [reference(item.passage.source, item.passage.section, item.passage.text) for item in items]
        sections = {item.passage.section.casefold() for item in items}
        expected_sources = case["acceptable_sources"]
        expected_sections = case["expected_sections"]
        if expected_sources:
            score = recall(expected_sources, sources)
            scores["source_recall"].append(score)
            scores["source_hit"].append(bool(score))
        if expected_sections:
            found = [any(section.casefold() in actual for actual in sections)
                     for section in expected_sections]
            scores["section_recall"].append(sum(found) / len(found))
            scores["section_hit"].append(any(found))
    return {name: round(sum(values) / len(values), 4) if values else None
            for name, values in scores.items()}


def summarize(rows: list[dict]) -> dict:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["case"]["category"]].append(row)
    return {
        "count": len(rows),
        "overall": {key: {f"top{k}": metrics(rows, key, k) for k in (3, 6)}
                    for key in ("bm25", "rrf60", "rrf20")},
        "by_category": {category: {
            "count": len(group),
            **{key: {f"top{k}": metrics(group, key, k) for k in (3, 6)}
               for key in ("bm25", "rrf60", "rrf20")},
        } for category, group in sorted(grouped.items())},
        "latency_ms": {key: {"p50": round(statistics.median(
            row["duration_ms"][key] for row in rows), 2),
            "p95": percentile_ms([row["duration_ms"][key] for row in rows], .95)}
            for key in ("bm25", "rrf60", "rrf20")} if rows else {},
    }


def acceptance(group: dict, cases: list[dict], method: str) -> dict:
    from scripts.source_refs import recall
    def refs(items):
        return [{"source_id": item.get("source_id", item["source"]), "section": item["section"]} for item in items]
    """Apply the pre-agreed quality and latency gates without tuning ranks."""
    violations = []
    score_names = ("source_recall", "source_hit", "section_recall", "section_hit")
    for k in (3, 6):
        label = f"top{k}"
        old = group["overall"]["bm25"][label]
        new = group["overall"][method][label]
        for score in score_names:
            if old.get(score) is not None and new.get(score) is not None and new[score] < old[score]:
                violations.append(f"overall {label} {score}: {old[score]} -> {new[score]}")
        for category, values in group["by_category"].items():
            old = values["bm25"][label]
            new = values[method][label]
            for score in score_names:
                if old.get(score) is not None and new.get(score) is not None and old[score] - new[score] > .05:
                    violations.append(f"{category} {label} {score}: {old[score]} -> {new[score]}")
            lost = []
            for case in cases:
                if case["category"] != category:
                    continue
                expected_sources = case["expected_sources"]
                expected_sections = case["expected_sections"]
                baseline = case["bm25"][:k]
                candidate = case[method][:k]
                source_lost = (bool(recall(expected_sources, refs(baseline)))
                               and not bool(recall(expected_sources, refs(candidate))))
                section_lost = (any(any(section.casefold() in item["section"].casefold()
                                        for item in baseline) for section in expected_sections)
                                and not any(any(section.casefold() in item["section"].casefold()
                                                for item in candidate) for section in expected_sections))
                if source_lost or section_lost:
                    lost.append(case["id"])
            if len(lost) > 1:
                violations.append(f"{category} {label} lost hits in {len(lost)} cases: {lost}")
    for case in cases:
        if case["id"] not in FOCUS_IDS:
            continue
        expected = case["expected_sources"]
        for k in (3, 6):
            baseline = recall(expected, refs(case["bm25"][:k]))
            candidate = recall(expected, refs(case[method][:k]))
            if baseline and (candidate is None or candidate < baseline):
                violations.append(f"{case['id']} top{k} lost sources: {baseline} -> {candidate}")
    if group["latency_ms"][method]["p95"] > 500:
        violations.append(f"warm retrieval p95 exceeds 500 ms: {group['latency_ms'][method]['p95']}")
    return {"passed": not violations, "violations": violations}


def evaluate(cases_path: Path, baseline_report: Path | None = None,
             index_path: Path = DEFAULT_INDEX_PATH) -> dict:
    cases = load_cases(cases_path)
    baseline_ids = None
    if baseline_report is not None:
        prior = json.loads(baseline_report.read_text(encoding="utf-8"))
        baseline_ids = {row["id"] for row in prior["cases"]}
        missing = baseline_ids - {case["id"] for case in cases}
        if missing:
            raise ValueError(f"Baseline IDs missing from cases: {sorted(missing)}")
    settings = AppSettings()
    bm25 = LinearGraphRetriever(settings.input_dir)
    rrf60 = HybridRegulationRetriever(bm25, index_path, enabled=True, rrf_k=60,
                                      model_dir=settings.embedding_model_dir)
    memory_before = working_set_bytes()
    started = time.perf_counter()
    _, embedder = rrf60._ready()
    embedder._load()
    model_load_ms = round((time.perf_counter() - started) * 1000, 2)
    memory_after = working_set_bytes()
    rrf20 = HybridRegulationRetriever(bm25, index_path, enabled=True, rrf_k=20,
                                      embedder=embedder)
    rows = []
    durations = defaultdict(list)
    for case in cases:
        question = case["question"]
        item = {"case": case}
        item["duration_ms"] = {}
        for key, retriever in (("bm25", bm25), ("rrf60", rrf60), ("rrf20", rrf20)):
            started = time.perf_counter()
            item[key] = retriever.search(question, 6)
            elapsed = (time.perf_counter() - started) * 1000
            durations[key].append(elapsed)
            item["duration_ms"][key] = elapsed
        rows.append(item)
    groups = {"baseline_74": [row for row in rows if row["case"]["id"] in baseline_ids],
              "new_8": [row for row in rows if row["case"]["id"] not in baseline_ids]} if baseline_ids else {
        "all": rows}
    report = {
        "cases_path": str(cases_path), "baseline_report": str(baseline_report) if baseline_report else None,
        "passage_count": len(bm25.passages),
        "model_load_ms": model_load_ms,
        "model_ram_increase_mb": round((memory_after - memory_before) / 1048576, 2)
        if memory_after is not None and memory_before is not None else None,
        "latency_ms": {key: {"p50": round(statistics.median(values), 2),
                             "p95": percentile_ms(values, .95), "max": round(max(values), 2)}
                       for key, values in durations.items()},
        "groups": {name: summarize(group) for name, group in groups.items()},
        "focus": {},
        "cases": [{"id": row["case"]["id"], "category": row["case"]["category"],
                   "expected_sources": row["case"]["acceptable_sources"],
                   "expected_sections": row["case"]["expected_sections"],
                   **{key: [{"id": item.passage.id, "source": item.passage.source,
                             "source_id": reference(item.passage.source, item.passage.section, item.passage.text)["source_id"],
                             "section": item.passage.section} for item in row[key]]
                      for key in ("bm25", "rrf60", "rrf20")}}
                  for row in rows],
        "case_ids": {name: [row["case"]["id"] for row in group] for name, group in groups.items()},
    }
    for row in rows:
        if row["case"]["id"] in FOCUS_IDS:
            report["focus"][row["case"]["id"]] = {
                key: [item.passage.source for item in row[key]]
                for key in ("bm25", "rrf60", "rrf20")
            }
    if baseline_ids:
        old_cases = [case for case in report["cases"] if case["id"] in baseline_ids]
        report["acceptance"] = {method: acceptance(report["groups"]["baseline_74"], old_cases, method)
                                for method in ("rrf60", "rrf20")}
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True, help="any JSONL in the benchmark schema")
    parser.add_argument("--baseline-report", type=Path, help="saved report that freezes the baseline case IDs")
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX_PATH)
    parser.add_argument("--output", type=Path, help="optional local JSON summary")
    args = parser.parse_args()
    report = evaluate(args.cases, args.baseline_report, args.index)
    encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
        print(json.dumps({"case_count": sum(group["count"] for group in report["groups"].values()),
                          "output": str(args.output)}))
    else:
        print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
