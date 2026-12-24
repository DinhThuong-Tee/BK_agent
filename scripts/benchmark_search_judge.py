"""Grade the answers of scripts/benchmark_search.py with Claude Sonnet 5.6 in one blind pass, and write the report.

Eight answers per question: BM25, E5, linear, GraphRAG local and global run directly, hybrid, and the application's own
local and global modes. They are graded together because the judge's level moves between passes (linear got 0.854 in one
and 0.787 in another): figures of two passes cannot stand in one table.

grade   one `claude -p` call per question (Claude Code's account, no tools, no project files). The judge sees the
        question, the reference answer and the eight answers in a shuffled order under the letters A-H, never a method's
        name. Verdicts are kept in reports/eval_runs/benchmark_search_judge.<tag>.jsonl; a rerun asks only what is missing.
report  evals/report/benchmark_search_<tag>.{json,md}.

    .venv\\Scripts\\python.exe -X utf8 scripts/benchmark_search_judge.py grade --tag 20261224 --paid
    .venv\\Scripts\\python.exe -X utf8 scripts/benchmark_search_judge.py report --tag 20261224
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import benchmark_answers as answers  # noqa: E402
from scripts.benchmark_search import CACHE  # noqa: E402

REPORT = ROOT / "evals/report"
JUDGE = "claude-sonnet-5-6"
METHODS = {"bm25": "BM25", "e5": "E5", "linear": "Linear (BM25 + E5 + entity graph)",
           "local": "GraphRAG local, chạy trực tiếp", "global": "GraphRAG global, chạy trực tiếp",
           "hybrid": "Hybrid (linear + local, router chọn)", "local_app": "Local search của app (có citation)",
           "global_app": "Global search của app (có citation)"}
LETTERS = "ABCDEFGH"
SYSTEM = " ".join(answers.JUDGE_SYSTEM.split())  # one line: the Windows launcher refuses a line break in an argument

RULES = """Grade EACH answer on its own against the REFERENCE:
- "correctness": 2 = every key point and number of the reference is present and nothing contradicts it;
  1 = partly right (some key points or numbers missing, or a minor error); 0 = wrong, contradicts the reference,
  misses the main point, or answers when the reference says to decline/ask back.
  Extra correct detail is fine. A clarifying question counts as correct only if the reference asks for one.
- "refused": true if the answer declines, says it has no information, or only asks back, instead of answering.
Do not rank the answers against each other; several may get the same grade.
Return one JSON object with exactly the keys %s, each {"correctness": 0|1|2, "refused": true|false}."""


def load_answers() -> dict[str, dict[str, dict]]:
    """method -> "set:id" -> answer, from the reports and the cache the answers were kept in."""
    scope = json.loads((REPORT / "benchmark_answers_20261220_scope.json").read_text(encoding="utf-8"))["cases"]
    hybrid = json.loads((REPORT / "benchmark_answers_20261223_graph.json").read_text(encoding="utf-8"))["answers"]
    kept = json.loads((REPORT / "benchmark_search.json").read_text(encoding="utf-8"))["answers"]
    found = {method: dict(kept[method]) for method in ("bm25", "e5", "global")}
    keys = {case["id"]: f"{case['set']}:{case['id']}" for case in scope}
    found["linear"] = {keys[case["id"]]: case["answers"]["app"] for case in scope}
    found["local"] = {keys[case["id"]]: case["answers"]["graph_local"] for case in scope}
    found["hybrid"] = {keys[one]: answer for one, answer in hybrid.items()}
    for path in [CACHE, *sorted(CACHE.parent.glob("benchmark_search.cache.[0-9]*.jsonl"))]:
        for key, answer in answers.Cache(path).data.items():
            _, method, name, one = key.split(":")
            if method in ("local_app", "global_app"):
                found.setdefault(method, {})[f"{name}:{one}"] = answer
    return found


def order(key: str) -> dict[str, str]:
    """letter -> method, shuffled for this question."""
    methods = list(METHODS)
    random.Random(f"search-judge:{key}").shuffle(methods)
    return dict(zip(LETTERS, methods))


def prompt(case: dict, texts: dict[str, str]) -> str:
    parts = [f"QUESTION:\n{case['question']}",
             "REFERENCE ANSWER (written by a human from the official documents; for an unanswerable or out-of-scope "
             f"question it says what a good answer does, e.g. decline or ask back):\n{case['reference']}"]
    parts += [f"===== ANSWER {letter} =====\n{text}" for letter, text in texts.items()]
    return "\n\n".join([*parts, "=====", RULES % ", ".join(f'"{letter}"' for letter in texts)])


def parse(text: str, letters) -> dict | None:
    """The verdict of every letter, or None when one is missing or malformed."""
    start, end = text.find("{"), text.rfind("}")
    try:
        read = json.loads(text[start:end + 1])
        verdicts = {letter: {"correctness": read[letter]["correctness"], "refused": read[letter]["refused"]}
                    for letter in letters}
    except (ValueError, KeyError, TypeError):
        return None
    good = all(one["correctness"] in (0, 1, 2) and isinstance(one["refused"], bool) for one in verdicts.values())
    return verdicts if good else None


def ask(text: str, folder: str) -> tuple[str, dict]:
    command = [shutil.which("claude"), "-p", "--model", JUDGE, "--system-prompt", SYSTEM, "--tools", "",
               "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--output-format", "json"]
    done = subprocess.run(command, input=text, capture_output=True, text=True, encoding="utf-8", cwd=folder, timeout=400)
    reply = json.loads(done.stdout[done.stdout.find("{"):])
    if reply.get("is_error"):
        raise RuntimeError(str(reply.get("result"))[:200])
    return reply["result"], reply.get("modelUsage", {}).get(JUDGE, {})


def grade(tag: str, ids: set[str] | None, workers: int) -> None:
    found, cache = load_answers(), answers.Cache(answers.OUT / f"benchmark_search_judge.{tag}.jsonl")
    cases = [case for case in answers.load_cases(["real", "holdout"]) if not ids or case["id"] in ids]
    missing = [(method, case["id"]) for method in METHODS for case in cases
               if not (found.get(method, {}).get(f"{case['set']}:{case['id']}") or {}).get("text")]
    if missing:
        raise SystemExit(f"{len(missing)} answers are missing, nothing graded: {missing[:8]}")

    def one(case: dict) -> None:
        key = f"{case['set']}:{case['id']}"
        if cache.get(key):
            return
        letters = order(key)
        text = prompt(case, {letter: found[method][key]["text"] for letter, method in letters.items()})
        for _ in range(3):
            try:
                reply, usage = ask(text, folder)
            except (RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
                print(f"{key}: {type(error).__name__} {str(error)[:200]}", file=sys.stderr, flush=True)
                continue
            verdicts = parse(reply, letters)
            if verdicts:
                cache.put(key, {"order": letters, "usage": usage,
                                "verdicts": {letters[letter]: one for letter, one in verdicts.items()}})
                print(key, "ok", file=sys.stderr, flush=True)
                return
        print(f"{key}: not graded", file=sys.stderr, flush=True)

    with tempfile.TemporaryDirectory(prefix="search-judge-") as folder, ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, cases))
    print(f"{sum(bool(cache.get(c['set'] + ':' + c['id'])) for c in cases)}/{len(cases)} questions graded")


def hand_grades() -> dict[str, dict[str, int]]:
    """The author's grades of the linear and direct local answers (the same answers the judge reads)."""
    items = {str(item["stt"]): item for item in
             json.loads((REPORT / "phieu_cham_full.key.json").read_text(encoding="utf-8"))["items"]}
    grades: dict = {"linear": {}, "local": {}}
    for line in (REPORT / "phieu_cham_full_A_goc.txt").read_text(encoding="utf-8").splitlines():
        number, _, value = line.partition("#")[0].partition(":")
        item = items.get(number.strip())
        name = {"app": "linear", "graph_local": "local"}.get(item["method"]) if item else None
        if name and value.strip():
            grades[name][f"{item['set']}:{item['id']}"] = int(value)
    return grades


def report(tag: str) -> None:
    found, cache = load_answers(), answers.Cache(answers.OUT / f"benchmark_search_judge.{tag}.jsonl")
    hand, rows = hand_grades(), []
    for case in answers.load_cases(["real", "holdout"]):
        key = f"{case['set']}:{case['id']}"
        verdicts = (cache.get(key) or {}).get("verdicts")
        if not verdicts:
            raise SystemExit(f"{key} is not graded")
        rows.append({"id": key, "category": case["category"], "unanswerable": case["unanswerable"],
                     "answers": {method: found[method][key] for method in METHODS},
                     "judge": {"judge": verdicts, "hand": {method: {"correctness": hand[method][key]} for method in hand}}})
    summary = answers.summarise(rows, list(METHODS), "judge")
    answerable = [row for row in rows if not row["unanswerable"]]
    by_hand = {}
    for method, value in answers.agreement(rows, list(hand), "hand", "judge")["methods"].items():
        pairs = [(row["judge"]["hand"][method]["correctness"], row["judge"]["judge"][method]["correctness"])
                 for row in answerable]
        by_hand[method] = {**value, "hand_full": sum(a == 2 for a, _ in pairs), "judge_full": sum(b == 2 for _, b in pairs),
                           "judge_lower": sum(b < a for a, b in pairs), "judge_higher": sum(b > a for a, b in pairs),
                           "off_by_two": sum(abs(a - b) == 2 for a, b in pairs), "pairs": pairs}
    modes = {}
    for method in ("local_app", "global_app"):
        part = [row["answers"][method] for row in rows]
        modes[method] = {"graph_used": sum(one["graph_used"] for one in part), "cited": sum(one["citations"] > 0 for one in part),
                         "citations": sorted(one["citations"] for one in part)}
    out = {"tag": tag, "judge": f"{JUDGE}, claude -p, one blind pass, eight answers per question", "summary": summary,
           "hand_agreement": by_hand, "app_modes": modes,
           "grades": [{"id": row["id"], "unanswerable": row["unanswerable"], **row["judge"]["judge"]} for row in rows],
           "answers": {method: {row["id"]: row["answers"][method] for row in rows} for method in modes}}
    path = REPORT / f"benchmark_search_{tag}"
    path.with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    path.with_suffix(".md").write_text(markdown(out), encoding="utf-8")
    print(markdown(out))


def markdown(out: dict) -> str:
    def cell(entry):
        return f"{entry['mean']:.3f} [{entry['ci95'][0]:.2f}–{entry['ci95'][1]:.2f}]"

    lines = [f"# Benchmark search, chấm lại một lượt ({out['tag']})", "",
             f"98 câu, tám câu trả lời mỗi câu; điểm tính trên {out['summary']['answerable']} câu có đáp án. Giám khảo: "
             f"{out['judge']}. Retrieval benchmark không đổi, xem `benchmark_search.md`.", "",
             "| Phương pháp | Đúng đủ | Chấp nhận được (≥1) | Điểm TB | Từ chối nhầm | Từ chối đúng (n=9) | P50 / P95 (s) |",
             "|---|---|---|---|---|---|---|"]
    for method, one in out["summary"]["methods"].items():
        lines.append(f"| {METHODS[method]} | {cell(one['accuracy'])} | {cell(one['acceptable'])} | {one['score']['mean']:.3f} "
                     f"| {one['false_refusal']['mean']:.3f} | {one['correct_refusal']['mean']:.3f} "
                     f"| {one['latency_ms']['p50'] / 1000:.1f} / {one['latency_ms']['p95'] / 1000:.1f} |")
    lines += ["", "McNemar trên “đúng đủ” (28 cặp, p hiệu chỉnh Holm):", "",
              "| A | B | chỉ A đúng | chỉ B đúng | p | p Holm |", "|---|---|---|---|---|---|"]
    lines += [f"| {t['a']} | {t['b']} | {t['only_a']} | {t['only_b']} | {t['p']:.4f} | {t['p_holm']:.4f} |"
              for t in out["summary"]["mcnemar_accuracy"]]
    lines += ["", "## So với điểm chấm tay", "", "| Phương pháp | Đúng đủ, chấm tay | Đúng đủ, judge | Trùng khớp | Kappa "
              "| Judge thấp / cao hơn | Lệch 0 với 2 |", "|---|---|---|---|---|---|---|"]
    lines += [f"| {METHODS[m]} | {a['hand_full']}/{a['n']} | {a['judge_full']}/{a['n']} | {a['exact']:.3f} | {a['kappa']:.3f} "
              f"| {a['judge_lower']} / {a['judge_higher']} | {a['off_by_two']} |" for m, a in out["hand_agreement"].items()]
    lines += ["", "## Hai chế độ GraphRAG của app", ""]
    lines += [f"- {METHODS[m]}: GraphRAG trả kết quả {a['graph_used']}/98 câu (còn lại trả lời như linear); "
              f"{a['cited']}/98 câu trả lời có citation." for m, a in out["app_modes"].items()]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("grade", "report"))
    parser.add_argument("--tag", required=True)
    parser.add_argument("--ids")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--paid", action="store_true", help="allow the judge's model calls")
    args = parser.parse_args()
    if args.command == "report":
        return report(args.tag)
    if not args.paid:
        parser.error("grade calls a model: pass --paid")
    return grade(args.tag, set(args.ids.split(",")) if args.ids else None, args.workers)


if __name__ == "__main__":
    main()
