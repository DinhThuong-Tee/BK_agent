"""Compare read-only shadow decisions with the frozen offline routing cases."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    baseline = json.loads((ROOT / "evals/routing_state_after.json").read_text(encoding="utf-8"))
    expected = [item["expected"] for item in baseline["details"]]
    env = os.environ.copy()
    env.update(SKILL_ROUTER_ENABLED="true", CHAT_DATABASE_URL="")
    env.pop("BK_ROUTING_EVAL_LOG", None)
    command = [sys.executable, "-m", "pytest", "-q", "--tb=no",
               "-o", "log_cli=true", "--log-cli-level=INFO",
               "tests/test_routing_conversations_eval.py", "-k",
               "not test_edit_invalidates_old_draft_id and not test_incomplete_draft_expires_before_followup"]
    run = subprocess.run(command, cwd=ROOT, env=env, capture_output=True,
                         text=True, encoding="utf-8", errors="replace", check=False)
    observed = []
    for line in run.stdout.splitlines():
        if "app.skill_router_shadow" not in line or '"rule_version"' not in line:
            continue
        match = re.search(r'\{"rule_version":.*\}', line)
        if match:
            observed.append(json.loads(match.group()))
    by_branch = defaultdict(lambda: Counter(total=0, matched=0, deferred=0))
    wrong_legacy = 0
    for label, event in zip(expected, observed):
        # TaskAgent's advisory handoff is followed by regulations in chat_api.
        if label != event["old_branch"] and not (
            label == "advisory" and event["old_branch"] == "regulations"
        ):
            wrong_legacy += 1
        group = by_branch[label]
        group["total"] += 1
        group["matched"] += event["match"] is True
        group["deferred"] += event["match"] is None
    report = {
        "conversations": baseline["conversations"]["total"],
        "expected_turns": len(expected), "observed_turns": len(observed),
        "matched": sum(row["matched"] for row in by_branch.values()),
        "deferred": sum(row["deferred"] for row in by_branch.values()),
        "mismatched": sum(row["total"] - row["matched"] - row["deferred"]
                          for row in by_branch.values()),
        "legacy_label_mismatches": wrong_legacy,
        "by_branch": {name: dict(counts) for name, counts in sorted(by_branch.items())},
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(run.returncode != 0 or len(expected) != 205 or len(observed) != 205
               or wrong_legacy != 0 or report["mismatched"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
