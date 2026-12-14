"""Offline accuracy of the keyword routing layers in front of the intent model (no model calls).

Runs the skills' keyword routes from skills/registry.py (the same table app/core/chat/api.py uses, in
the same order: connections, skills listing, projects, skills management, forms), then the task/advisory split
of task_intents.is_task, which the API uses when no chat session is given. In the chat UI the next step is the
intent model, which this script does not measure.

Usage: .venv\\Scripts\\python.exe -X utf8 scripts/eval_routing_keywords.py [--cases evals/routing/keyword_cases.jsonl] [--json out.json]
Hand-written holdout v2: .venv\\Scripts\\python.exe -X utf8 scripts/eval_routing_keywords.py --cases evals/routing/holdout_v2.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.tasks import intents as task_intents  # noqa: E402
from app.core.chat import dispatcher  # noqa: E402
from skills import registry  # noqa: E402

def route(text: str) -> str:
    label = dispatcher.keyword_label(registry.keyword_routes(), text)
    if label is not None:
        return label
    return "task" if task_intents.is_task(text) else "advisory"


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def evaluate(cases: list[dict]) -> dict:
    rows = [{**case, "got": route(case["text"])} for case in cases]
    wrong = [row for row in rows if row["got"] != row["expect"]]
    by_expect = Counter(row["expect"].split(":")[0] for row in rows)
    wrong_by_expect = Counter(row["expect"].split(":")[0] for row in wrong)
    return {
        "total": len(rows), "correct": len(rows) - len(wrong),
        "accuracy": round((len(rows) - len(wrong)) / len(rows), 4) if rows else None,
        "by_expected": {key: f"{by_expect[key] - wrong_by_expect[key]}/{by_expect[key]}" for key in sorted(by_expect)},
        "wrong": [{key: row[key] for key in ("id", "text", "expect", "got")} for row in wrong],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cases", type=Path, default=ROOT / "evals" / "routing" / "keyword_cases.jsonl")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    report = evaluate(load(args.cases))
    print(f"accuracy {report['correct']}/{report['total']} = {report['accuracy']}  by expected route: {report['by_expected']}")
    for row in report["wrong"]:
        print(f"  {row['id']}: expected {row['expect']:<18} got {row['got']:<18} {row['text']}")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if not report["wrong"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
