"""Offline, free retrieval benchmark: one row per method, one column per question category, with statistics.

Methods (all over the live input/ and the local E5 vectors; GraphRAG is off, nothing calls a paid API):
  bm25    LinearGraphRetriever.search alone (the BM25/LinearRAG ranking with its score rules)
  vector  E5 cosine similarity alone, without the hybrid retriever's down-weighting rules
  hybrid  HybridRegulationRetriever.search (BM25 + vector, reciprocal rank fusion)
  app     RegulationsSearchTool.search in auto mode with GraphRAG off: router, context selection, official and
          form passages, exactly the evidence the answer model gets
Every method gets the question with diacritics restored, as the app does, and is cut to the same k.

Metrics per method, over the questions that have labels (acceptable_sources): hit@1, hit@3, hit@k, recall@k
(the share of labels found), MRR@k and nDCG@k (binary gain, a position counts only for a label not yet found),
P50/P95 latency, a 95% bootstrap interval for every mean, and an exact McNemar test (Holm-adjusted) of hit@k for
every pair of methods. Unanswerable questions have no labels; for them the report gives how often a method returns
nothing.

Sets: real, holdout, vague, vague_holdout (evals/regulations/*.jsonl, hand-labelled) and corpus
(evals/corpus_questions.jsonl, heading-copy questions that favour lexical matching; reported alone, never pooled).

    .venv\\Scripts\\python.exe -X utf8 scripts/benchmark_retrieval.py [--sets real,holdout] [--methods bm25,app]
        [--k 6] [--bootstrap 2000] [--seed 13] [--tag name]

Writes reports/eval_runs/benchmark_retrieval_<tag or time>.json and .md.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SETS = {
    "real": ROOT / "evals/regulations/real.jsonl",
    "holdout": ROOT / "evals/regulations/holdout.jsonl",
    "vague": ROOT / "evals/regulations/vague.jsonl",
    "vague_holdout": ROOT / "evals/regulations/vague_holdout.jsonl",
    "corpus": ROOT / "evals/corpus_questions.jsonl",
}
POOLED = ("real", "holdout", "vague", "vague_holdout")  # hand-labelled sets only
METHODS = ("bm25", "vector", "hybrid", "app")
METRICS = ("hit@1", "hit@3", "hit@k", "recall@k", "mrr@k", "ndcg@k")


# ---------- pure metric helpers (tested in tests/evaluation/test_benchmark_retrieval.py) ----------

def load_cases(name: str, path: Path) -> list[dict]:
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        labels = row.get("acceptable_sources", row.get("expected", []))
        cases.append({
            "set": name, "id": row["id"], "question": row["question"],
            "category": row.get("category") or row.get("topic") or "khac",
            "labels": labels, "unanswerable": bool(row.get("unanswerable")),
        })
    return cases


def score_ranking(labels: list, found: list[dict], k: int) -> dict:
    """Score one ranked list of {source_id, section} against the case's labels."""
    from scripts.source_refs import hit

    found = found[:k]
    unique = list({(l["source_id"], l["section"], bool(l.get("any_section"))): l for l in labels}.values())
    covered: set[int] = set()
    first = None
    dcg = 0.0
    for rank, item in enumerate(found, 1):
        matched = [i for i, label in enumerate(unique) if hit(label, item)]
        if matched and first is None:
            first = rank
        new = [i for i in matched if i not in covered]
        if new:
            covered.add(new[0])
            dcg += 1 / math.log2(rank + 1)
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(len(unique), k) + 1))
    return {
        "hit@1": float(first == 1), "hit@3": float(first is not None and first <= 3),
        "hit@k": float(first is not None), "recall@k": len(covered) / len(unique),
        "mrr@k": 1 / first if first else 0.0, "ndcg@k": dcg / ideal if ideal else 0.0,
        "first_rank": first,
    }


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low, high = math.floor(position), math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def bootstrap_ci(values: list[float], *, resamples: int, rng: random.Random) -> tuple[float, float] | None:
    if not values:
        return None
    n = len(values)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(resamples))
    return percentile(means, 0.025), percentile(means, 0.975)


def mcnemar_exact(a: list[bool], b: list[bool]) -> dict:
    """Two-sided exact McNemar test on paired outcomes."""
    only_a = sum(x and not y for x, y in zip(a, b))
    only_b = sum(y and not x for x, y in zip(a, b))
    n = only_a + only_b
    if n == 0:
        p = 1.0
    else:
        tail = sum(math.comb(n, i) for i in range(min(only_a, only_b) + 1)) / 2 ** n
        p = min(1.0, 2 * tail)
    return {"only_a": only_a, "only_b": only_b, "p": p}


def holm(p_values: list[float]) -> list[float]:
    order = sorted(range(len(p_values)), key=lambda i: p_values[i])
    adjusted = [0.0] * len(p_values)
    running = 0.0
    for position, index in enumerate(order):
        running = max(running, min(1.0, (len(p_values) - position) * p_values[index]))
        adjusted[index] = running
    return adjusted


def summarise(rows: list[dict], methods: list[str], *, resamples: int, seed: int) -> dict:
    """rows: one per case, each with row["results"][method] = scores + latency_ms."""
    labelled = [row for row in rows if row["labels"]]
    unanswerable = [row for row in rows if row["unanswerable"] and not row["labels"]]
    summary: dict = {"labelled": len(labelled), "unanswerable": len(unanswerable), "methods": {}, "by_category": {},
                     "mcnemar_hit@k": []}
    for method in methods:
        rng = random.Random(f"{seed}:{method}")
        entry = {}
        for metric in METRICS:
            values = [row["results"][method][metric] for row in labelled]
            ci = bootstrap_ci(values, resamples=resamples, rng=rng)
            entry[metric] = {"mean": sum(values) / len(values) if values else None, "ci95": ci}
        latencies = [row["results"][method]["latency_ms"] for row in rows]
        entry["latency_ms"] = {"p50": percentile(latencies, 0.5), "p95": percentile(latencies, 0.95)}
        entry["empty_on_unanswerable"] = (sum(row["results"][method]["returned"] == 0 for row in unanswerable)
                                          / len(unanswerable)) if unanswerable else None
        summary["methods"][method] = entry
    categories = defaultdict(list)
    for row in labelled:
        categories[row["category"]].append(row)
    for category, group in sorted(categories.items()):
        summary["by_category"][category] = {
            "count": len(group),
            **{method: sum(row["results"][method]["hit@k"] for row in group) / len(group) for method in methods},
        }
    pairs = [(a, b) for i, a in enumerate(methods) for b in methods[i + 1:]]
    tests = [mcnemar_exact([row["results"][a]["hit@k"] == 1 for row in labelled],
                           [row["results"][b]["hit@k"] == 1 for row in labelled]) for a, b in pairs]
    for (a, b), test, adjusted in zip(pairs, tests, holm([t["p"] for t in tests])):
        summary["mcnemar_hit@k"].append({"a": a, "b": b, **test, "p_holm": adjusted})
    return summary


# ---------- running the methods ----------

def build_runners(k: int):
    from app.contracts.regulations import RegulationSearchInput
    from app.core.settings import AppSettings
    from app.schemas import RetrievalMode
    from app.skill_runtime.student_qa.service import StudentAdvisoryService
    from scripts.source_refs import reference

    import numpy as np

    service = StudentAdvisoryService(AppSettings(graph_enabled=False))
    if not service.retriever.warm():
        raise SystemExit("the E5 vector index or model is unavailable; vector/hybrid/app would silently be BM25")
    linear = service.linear
    by_id = {passage.id: passage for passage in linear.passages}
    index, embedder = service.retriever._ready(wait=True)

    def refs(passages) -> list[dict]:
        return [reference(p.source, p.section, p.text) for p in passages]

    def bm25(question: str):
        return refs(item.passage for item in linear.search(linear.restore_diacritics(question), k))

    def vector(question: str):
        query = np.asarray(embedder.encode_query(linear.restore_diacritics(question)), dtype=np.float32)
        order = np.argsort(-(index.vectors @ query), kind="stable")[:k]
        return refs(by_id[index.ids[int(i)]] for i in order)

    def hybrid(question: str):
        return refs(item.passage for item in service.retriever.search(linear.restore_diacritics(question), k))

    def app(question: str):
        result = service.regulations_tool.search(RegulationSearchInput(query=question, mode=RetrievalMode.AUTO))
        return refs(by_id[c.id] for c in result.citations if c.id in by_id)

    return {"bm25": bm25, "vector": vector, "hybrid": hybrid, "app": app}, service


def run_cases(cases: list[dict], runners: dict, methods: list[str], k: int) -> list[dict]:
    rows = []
    for number, case in enumerate(cases, 1):
        row = {key: case[key] for key in ("set", "id", "category", "labels", "unanswerable")}
        row["results"] = {}
        for method in methods:
            started = time.perf_counter()
            found = runners[method](case["question"])
            latency = (time.perf_counter() - started) * 1000
            scores = score_ranking(case["labels"], found, k) if case["labels"] else {}
            row["results"][method] = {**scores, "latency_ms": round(latency, 2), "returned": len(found[:k]),
                                      "found": found[:k]}
        rows.append(row)
        if number % 25 == 0:
            print(f"benchmark {number}/{len(cases)}", file=sys.stderr, flush=True)
    return rows


# ---------- report ----------

def _fmt(value, digits=3):
    return "—" if value is None else f"{value:.{digits}f}"


def markdown(report: dict) -> str:
    methods = report["methods"]
    lines = [f"# Benchmark retrieval ({report['created']})", "",
             f"k = {report['k']}; bootstrap {report['bootstrap']} lần (seed {report['seed']}); GraphRAG tắt; "
             "không gọi API trả phí.", ""]
    for name, summary in report["summaries"].items():
        lines += [f"## {name}", "",
                  f"{summary['labelled']} câu có nhãn, {summary['unanswerable']} câu không có đáp án.", "",
                  "| Phương pháp | " + " | ".join(METRICS) + " | P50 ms | P95 ms | Rỗng khi không có đáp án |",
                  "|---|" + "---|" * (len(METRICS) + 3)]
        for method in methods:
            entry = summary["methods"][method]
            cells = []
            for metric in METRICS:
                value, ci = entry[metric]["mean"], entry[metric]["ci95"]
                cells.append(f"{_fmt(value)} [{_fmt(ci[0], 2)}–{_fmt(ci[1], 2)}]" if ci else "—")
            lines.append(f"| {method} | " + " | ".join(cells) + f" | {_fmt(entry['latency_ms']['p50'], 1)} | "
                         f"{_fmt(entry['latency_ms']['p95'], 1)} | {_fmt(entry['empty_on_unanswerable'], 2)} |")
        lines += ["", "hit@k theo loại câu hỏi:", "",
                  "| Loại | Số câu | " + " | ".join(methods) + " |", "|---|---|" + "---|" * len(methods)]
        for category, entry in summary["by_category"].items():
            lines.append(f"| {category} | {entry['count']} | " + " | ".join(_fmt(entry[m], 2) for m in methods) + " |")
        lines += ["", "McNemar chính xác trên hit@k (p đã hiệu chỉnh Holm):", "",
                  "| A | B | chỉ A đúng | chỉ B đúng | p | p Holm |", "|---|---|---|---|---|---|"]
        for test in summary["mcnemar_hit@k"]:
            lines.append(f"| {test['a']} | {test['b']} | {test['only_a']} | {test['only_b']} | "
                         f"{_fmt(test['p'], 4)} | {_fmt(test['p_holm'], 4)} |")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sets", default=",".join(SETS))
    parser.add_argument("--methods", default=",".join(METHODS))
    parser.add_argument("--k", type=int)
    parser.add_argument("--bootstrap", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=13)
    parser.add_argument("--tag")
    args = parser.parse_args()
    sets = [name.strip() for name in args.sets.split(",") if name.strip()]
    methods = [name.strip() for name in args.methods.split(",") if name.strip()]
    for name in sets:
        if name not in SETS:
            parser.error(f"unknown set {name!r}; choose from {', '.join(SETS)}")
    for name in methods:
        if name not in METHODS:
            parser.error(f"unknown method {name!r}; choose from {', '.join(METHODS)}")

    from app.core.settings import AppSettings
    k = args.k or AppSettings().linear_top_k
    runners, _ = build_runners(k)
    rows_by_set = {name: run_cases(load_cases(name, SETS[name]), runners, methods, k) for name in sets}
    summaries = {name: summarise(rows, methods, resamples=args.bootstrap, seed=args.seed)
                 for name, rows in rows_by_set.items()}
    pooled = [row for name in POOLED if name in rows_by_set for row in rows_by_set[name]]
    if sum(name in rows_by_set for name in POOLED) > 1:
        summaries["gộp (" + ", ".join(n for n in POOLED if n in rows_by_set) + ")"] = summarise(
            pooled, methods, resamples=args.bootstrap, seed=args.seed)
    created = time.strftime("%Y-%m-%d %H:%M")
    report = {"schema_version": 1, "created": created, "k": k, "bootstrap": args.bootstrap, "seed": args.seed,
              "methods": methods, "sets": sets, "summaries": summaries,
              "cases": [row for rows in rows_by_set.values() for row in rows]}
    out = ROOT / "reports" / "eval_runs"
    out.mkdir(parents=True, exist_ok=True)
    stem = f"benchmark_retrieval_{args.tag or time.strftime('%Y%m%d-%H%M%S')}"
    (out / f"{stem}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    text = markdown(report)
    (out / f"{stem}.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\nwrote reports/eval_runs/{stem}.json and .md", file=sys.stderr)


if __name__ == "__main__":
    main()
