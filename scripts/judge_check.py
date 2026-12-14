"""Hand check of the LLM judges of scripts/benchmark_answers.py: a blind sheet to grade, then agreement with each judge.

make   Pick graded answers from a benchmark report (answerable questions only): `--disagree` of the ones the two judges
       graded differently and `--agree` of the ones they graded the same, spread over the methods, in a shuffled order.
       Writes a CSV for Excel (UTF-8 with BOM) that shows only the question, the reference answer and the answer, with an
       empty `diem` column, and a key file (JSON) with the case, the method and both judges' grades. Free: no model call.
score  Reads the graded CSV and the key: for each judge, exact agreement with the hand grade, Cohen's kappa (0/1/2),
       its mean grade minus the hand grade (positive = more lenient), and the rows where it differs by 2.

Grade (the same rubric the judges got): 2 = every key point and number of the reference, nothing contradicts it;
1 = partly right (a key point or number missing, or a minor error); 0 = wrong, contradicts the reference or misses
the main point. Extra correct detail is fine; a question asked back counts only if the reference asks for one.

    .venv\\Scripts\\python.exe -X utf8 scripts/judge_check.py make --report reports/eval_runs/benchmark_answers_20261202.json
        --out evals/report/judge_check_20261202
    .venv\\Scripts\\python.exe -X utf8 scripts/judge_check.py score --out evals/report/judge_check_20261202
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

COLUMNS = ["stt", "cau_hoi", "dap_an_mau", "cau_tra_loi", "diem", "ghi_chu"]
SHARE = {"app": 0.45, "graph_local": 0.35, "norag": 0.2}  # of each pool; app and GraphRAG matter most


def pick(rows: list[dict], judges: list[str], disagree: int, agree: int, seed: int) -> list[dict]:
    """rows: report["cases"]. Returns sampled items with their grades, in a shuffled order."""
    from scripts.benchmark_answers import load_cases

    references = {(c["set"], c["id"]): c["reference"] for c in load_cases(["real", "holdout"])}
    questions = {(c["set"], c["id"]): c["question"] for c in load_cases(["real", "holdout"])}
    pools: dict[bool, dict[str, list[dict]]] = {True: defaultdict(list), False: defaultdict(list)}
    for row in rows:
        if row["unanswerable"]:
            continue
        for method, answer in row["answers"].items():
            grades = [row["judge"][j].get(method, {}).get("correctness") for j in judges]
            if None in grades or not answer.get("text"):
                continue
            pools[grades[0] != grades[1]][method].append({
                "set": row["set"], "id": row["id"], "method": method, "grades": dict(zip(judges, grades)),
                "question": questions[(row["set"], row["id"])], "reference": references[(row["set"], row["id"])],
                "answer": answer["text"]})
    rng = random.Random(seed)
    chosen = []
    for differs, total in ((True, disagree), (False, agree)):
        pool = pools[differs]
        wanted = {m: round(total * share) for m, share in SHARE.items()}
        wanted["app"] += total - sum(wanted.values())
        spare = []
        for method, count in wanted.items():
            items = sorted(pool.get(method, []), key=lambda x: (x["set"], x["id"]))
            rng.shuffle(items)
            chosen += items[:count]
            spare += items[count:]
        short = total - sum(1 for c in chosen if (c["grades"][judges[0]] != c["grades"][judges[1]]) == differs)
        rng.shuffle(spare)
        chosen += spare[:max(short, 0)]
    rng.shuffle(chosen)
    return chosen


def write_sheet(items: list[dict], judges: list[str], out: Path) -> None:
    with out.with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        for number, item in enumerate(items, 1):
            writer.writerow([number, item["question"], item["reference"], item["answer"], "", ""])
    key = {"judges": judges, "items": [{"stt": n, **{k: item[k] for k in ("set", "id", "method", "grades")}}
                                       for n, item in enumerate(items, 1)]}
    out.with_suffix(".key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def kappa(pairs: list[tuple[int, int]]) -> float | None:
    if not pairs:
        return None
    n = len(pairs)
    observed = sum(a == b for a, b in pairs) / n
    expected = sum((sum(a == k for a, _ in pairs) / n) * (sum(b == k for _, b in pairs) / n) for k in (0, 1, 2))
    return (observed - expected) / (1 - expected) if expected < 1 else 1.0


def read_grades(sheet: Path) -> dict[int, int]:
    """Grades by stt, from the `<out>_diem.txt` lines ("12: 2  # note") or else the CSV's `diem` column."""
    grades: dict[int, str] = {}
    if sheet.suffix == ".txt":
        for line in sheet.read_text(encoding="utf-8-sig").splitlines():
            line = line.split("#", 1)[0].strip()
            if ":" in line:
                number, value = line.split(":", 1)
                if value.strip():
                    grades[int(number)] = value.strip()
    else:
        with sheet.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if (row.get("diem") or "").strip():
                    grades[int(row["stt"])] = row["diem"].strip()
    for number, value in grades.items():
        if value not in {"0", "1", "2"}:
            raise ValueError(f"stt {number}: diem must be 0, 1 or 2, got {value!r}")
    return {number: int(value) for number, value in grades.items()}


def score(sheet: Path, key_file: Path) -> dict:
    key = json.loads(key_file.read_text(encoding="utf-8"))
    items = {item["stt"]: item for item in key["items"]}
    hand = read_grades(sheet)
    result = {"graded": len(hand), "total": len(items), "judges": {}}
    for judge in key["judges"]:
        pairs = [(items[n]["grades"][judge], grade) for n, grade in hand.items()]
        by_method = defaultdict(list)
        for n, grade in hand.items():
            by_method[items[n]["method"]].append(items[n]["grades"][judge] == grade)
        result["judges"][judge] = {
            "exact": sum(a == b for a, b in pairs) / len(pairs) if pairs else None,
            "kappa": kappa(pairs),
            "bias": sum(a - b for a, b in pairs) / len(pairs) if pairs else None,
            "exact_by_method": {m: sum(v) / len(v) for m, v in sorted(by_method.items())},
            "off_by_two": [{"stt": n, "id": items[n]["id"], "method": items[n]["method"], "judge": items[n]["grades"][judge],
                            "hand": grade} for n, grade in hand.items() if abs(items[n]["grades"][judge] - grade) == 2],
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("make")
    make.add_argument("--report", type=Path, required=True)
    make.add_argument("--out", type=Path, required=True, help="path without extension")
    make.add_argument("--disagree", type=int, default=16)
    make.add_argument("--agree", type=int, default=14)
    make.add_argument("--seed", type=int, default=20261202)
    grade = sub.add_parser("score")
    grade.add_argument("--out", type=Path, required=True, help="the same path given to make")
    args = parser.parse_args()
    if args.command == "make":
        report = json.loads(args.report.read_text(encoding="utf-8"))
        judges = report["judge_models"][:2]
        if len(judges) < 2:
            parser.error("the report needs two judges")
        if args.out.with_suffix(".csv").exists():
            parser.error(f"{args.out.with_suffix('.csv')} exists; a graded sheet is never overwritten")
        items = pick(report["cases"], judges, args.disagree, args.agree, args.seed)
        write_sheet(items, judges, args.out)
        counts = defaultdict(int)
        for item in items:
            counts[(item["method"], item["grades"][judges[0]] != item["grades"][judges[1]])] += 1
        print(f"{len(items)} rows -> {args.out.with_suffix('.csv')}; key {args.out.with_suffix('.key.json')}")
        print({f"{m}{' (lệch)' if d else ''}": n for (m, d), n in sorted(counts.items())})
    else:
        text_file = args.out.with_name(args.out.name + "_diem.txt")
        sheet = text_file if text_file.exists() else args.out.with_suffix(".csv")
        print(f"grades from {sheet}", file=sys.stderr)
        print(json.dumps(score(sheet, args.out.with_suffix(".key.json")), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
