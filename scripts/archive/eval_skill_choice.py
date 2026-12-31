# Lưu trữ 2026-12-25 (goal 4, docs/lich_su/legacy_chain_removal_plan.md R8): đo việc chọn skill bằng route từ khóa rồi mô hình ý định; chuỗi đó đã gỡ, đường agent đo bằng eval_agent_main_path.py --part choice. Không còn chạy được.
"""Which skill each labelled message reaches, and how (no model calls): the baseline for the agent main path (5a).

docs/agent_main_path_plan.md moves skill choice from code to the agent's model. This script measures today's
routing in a chat session on evals/agent/skill_choice.jsonl, before the intent model:

- ``code``: the message is decided without a model: a skill's keyword route (app/core/chat/dispatcher.py), or a
  plain question in a quiet chat that the task gate (app/core/tasks/gate.py) sends to the regulations (student-qa);
- ``model``: the message reaches the intent model, whose answer this script does not know (one paid call per message).

A case's ``state`` sets the chat it is sent in: ``pending`` (a draft is waiting) or ``attachment``
(a file is attached); each turns the gate off, so those messages go to the intent model. An enabled user skill
adds a selector call for plain questions (gate.py docstring); this script assumes none is enabled.

Usage: .venv\\Scripts\\python.exe -X utf8 scripts/eval_skill_choice.py [--cases evals/agent/skill_choice.jsonl] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.chat import dispatcher  # noqa: E402
from app.core.tasks import gate as task_gate  # noqa: E402
from skills import registry  # noqa: E402

DEFAULT_CASES = ROOT / "evals" / "agent" / "skill_choice.jsonl"
# The labels of the keyword routes (evals/routing/README.md) and the skill that owns each.
KEYWORD_SKILL = {"connections": "connections", "skills": "custom-skills", "projects": "study-projects",
                 "form": "student-requests", "wayfinding": "wayfinding",
                 "timetable": "timetable-lookup", "mailbox": "connections"}


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def route(case: dict) -> tuple[str, str | None]:
    """("code", skill) when code decides the message, ("model", None) when it reaches the intent model."""
    if case.get("state") == "attachment":
        return "model", None  # an attachment turns the gate off; keyword routes still run, but none claims these
    label = dispatcher.keyword_label(registry.keyword_routes(), case["text"])
    if label is not None:
        return "code", KEYWORD_SKILL[label.split(":")[0]]
    if case.get("state") or not task_gate.plain_question(case["text"]):
        return "model", None
    return "code", "student-qa"


def evaluate(cases: list[dict]) -> dict:
    rows = []
    for case in cases:
        how, skill = route(case)
        rows.append({**case, "how": how, "got": skill})
    by_skill: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        counts = by_skill[row["expect"]]
        counts["total"] += 1
        if row["how"] == "model":
            counts["model"] += 1
        elif row["got"] == row["expect"]:
            counts["code_right"] += 1
        else:
            counts["code_wrong"] += 1
    code = [row for row in rows if row["how"] == "code"]
    wrong = [row for row in code if row["got"] != row["expect"]]
    return {
        "total": len(rows),
        "decided_by_code": len(code),
        "code_correct": len(code) - len(wrong),
        "reach_intent_model": len(rows) - len(code),
        "by_expected": {skill: dict(counts) for skill, counts in sorted(by_skill.items())},
        "code_wrong": [{key: row.get(key) for key in ("id", "text", "expect", "got")} for row in wrong],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    report = evaluate(load(args.cases))
    print(f"{report['total']} cases: {report['decided_by_code']} decided by code "
          f"({report['code_correct']} right), {report['reach_intent_model']} reach the intent model")
    print(f"{'expected skill':<24}{'total':>6}{'code ok':>9}{'code bad':>9}{'model':>7}")
    for skill, counts in report["by_expected"].items():
        print(f"{skill:<24}{counts.get('total', 0):>6}{counts.get('code_right', 0):>9}"
              f"{counts.get('code_wrong', 0):>9}{counts.get('model', 0):>7}")
    for row in report["code_wrong"]:
        print(f"  {row['id']}: expected {row['expect']:<22} got {row['got']:<22} {row['text']}")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
