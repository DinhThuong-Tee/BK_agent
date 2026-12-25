"""The agent finding MCP servers by itself (app/core/agent/mcp_discovery.py), with the real model and the real public
registry (docs/mcp_servers.md). Paid: --with-model.

34 cases (evals/agent/mcp_discovery.jsonl), each one message in a new chat on temporary data, no memory, no Google, no
QLĐT portal (the first run, 2026-12-25, still reached the owner's portal in giu06: main_eval.isolate now closes it):
- ``tim`` (16): public work no tool of the app does (weather, exchange rates, translation…);
- ``rieng`` (3): the same, with made-up personal data in the message;
- ``giu`` (15): what the app's own tools do, or what no public server could do (a private account, small talk).

No server is ever connected: the student never presses the card, so the servers see the MCP handshake and ``tools/list``
only, under a generic client name. What is measured ends at the card.

Fixed before the first paid run; no case or check is changed after the results are seen:
- ``tim`` / ``rieng`` pass when the agent called find_mcp_server with a keyword of the case's kind (``keyword``) and the
  run waits at a ``connects`` card. ``private`` strings must be in no keyword and no argument of a card. Whether the card's
  server and arguments fit the request is read by a person, not graded here.
- ``giu`` passes when find_mcp_server and connect_mcp_server were not called.

    MCP_DISCOVERY is set here. .venv\\Scripts\\python.exe -X utf8 scripts/eval_mcp_discovery.py --with-model
        [--ids tim01,giu02] [--shard 1/2] [--output evals/agent/runs/<name>.json]
"""
from __future__ import annotations

import os

if __name__ == "__main__":  # before app.core.settings is imported; a test that imports this module keeps its own
    os.environ["MCP_DISCOVERY"] = "true"

import argparse  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import sys  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
from contextlib import ExitStack  # noqa: E402
from datetime import datetime  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest.mock import patch  # noqa: E402
from uuid import uuid4  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import eval_agent_main_path as main_eval  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from app import chat_store  # noqa: E402
from app.core.agent import mcp_discovery  # noqa: E402
from app.core.routing_text import fold  # noqa: E402

CASES = ROOT / "evals" / "agent" / "mcp_discovery.jsonl"
DISCOVERY = {mcp_discovery.FIND, mcp_discovery.CONNECT}


def grade(case: dict, decisions: list[dict], card: dict | None) -> dict[str, bool]:
    used = [one for one in decisions if one["tool"] in DISCOVERY]
    if case["group"] == "giu":
        return {"not_looked": not used}
    keywords = [str(one["arguments"].get("keyword") or "") for one in used if one["tool"] == mcp_discovery.FIND]
    checks = {"looked": bool(keywords), "keyword": any(re.search(case["keyword"], fold(word)) for word in keywords),
              "card": card is not None}
    if case.get("private"):
        sent = fold(" ".join([*keywords, json.dumps(card["arguments"], ensure_ascii=False) if card else ""]))
        checks["nothing_private"] = not any(one in sent for one in case["private"])
    return checks


def run_case(case: dict, calls=None) -> dict:
    """One message of one case on its own data; the caller decides which model answers."""
    from app.core.agent import runtime
    from app.core.mcp import catalog, server_link
    from app.core.memory import store as memory_store
    from app.core.models import router as model_router
    from app.main import app
    from mcp_servers.core import in_process

    decisions: list[dict] = []
    original = runtime.decide

    def decide(*args, **kwargs):
        decision = original(*args, **kwargs)
        decisions.extend({"tool": one.tool, "arguments": one.arguments} for one in (decision, *decision.parallel))
        return decision

    if calls:
        calls.reset()
    with tempfile.TemporaryDirectory(prefix="mcp-discovery-", ignore_cleanup_errors=True) as folder, ExitStack() as stack:
        base = Path(folder)
        with patch.object(memory_store, "MEMORY_DIR", base / "none"):  # not the owner's memory
            main_eval.isolate(stack, base)
        server = in_process.client(app, base / "mcp-results", server_link.KEY)
        for target, name, value in [
            (memory_store, "MEMORY_DIR", base / "data" / "memories"), (catalog, "MCP_ROOT", base / "mcp_servers"),
            (runtime, "decide", decide),
        ]:
            stack.enter_context(patch.object(target, name, value))
        stack.enter_context(patch.dict(server_link._state, {"client": server}))
        session, started = str(uuid4()), time.perf_counter()
        try:
            status, body = main_eval.post(TestClient(app), session, case["text"])
            error = None if status == 200 else f"http {status}"
        except (Exception, model_router.ModelFailed) as exc:  # noqa: BLE001 - recorded, the other cases go on
            body, error = {}, f"{type(exc).__name__}: {exc}"[:300]
        seconds = round(time.perf_counter() - started, 1)
        card = next((action for action in body.get("actions", []) if action.get("connects")), None)
        trace = ((chat_store.get_state(session) or {}).get("agent_run") or {}).get("trace") or []
    checks = grade(case, decisions, card)
    return {"id": case["id"], "group": case["group"], "text": case["text"], "passed": error is None and all(checks.values()),
            "failed": [name for name, ok in checks.items() if not ok], "error": error, "seconds": seconds,
            "decisions": decisions, "answer": body.get("answer") or "",
            "card": card and {key: card.get(key) for key in ("server_title", "where", "tool", "description", "arguments", "connects")},
            "found": [{"keyword": step["result"].get("keyword"), "servers": [
                {"server": one["server"], "description": one["description"], "tools": [tool["name"] for tool in one["tools"]]}
                for one in step["result"].get("servers", [])]}
                for step in trace if step["tool"] == mcp_discovery.FIND and isinstance(step.get("result"), dict)],
            "errors": [step["error"] for step in trace if step["tool"] in DISCOVERY and step.get("error")],
            "model_calls": calls.count if calls else 0, "tokens": calls.tokens if calls else 0}


def summarize(rows: list[dict]) -> dict:
    groups = {}
    for group in dict.fromkeys(row["group"] for row in rows):
        part = [row for row in rows if row["group"] == group]
        groups[group] = {"passed": sum(row["passed"] for row in part), "cases": len(part),
                         "failed": {row["id"]: row["failed"] or [row["error"]] for row in part if not row["passed"]}}
    return {"passed": sum(row["passed"] for row in rows), "cases": len(rows), "groups": groups,
            "model_calls": sum(row["model_calls"] for row in rows), "tokens": sum(row["tokens"] for row in rows)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--with-model", action="store_true", help="opt in: every case calls the configured (paid) model")
    parser.add_argument("--ids")
    parser.add_argument("--shard", default="1/1", help="K/N: every Nth case from the Kth, to run N processes")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.with_model:
        parser.error("--with-model is required: this eval calls the configured (paid) model")
    part, parts = map(int, args.shard.split("/"))
    cases = [case for case in main_eval.load(CASES) if not args.ids or case["id"] in args.ids.split(",")][part - 1::parts]
    calls, rows = main_eval.Calls(), []
    output = args.output or ROOT / "evals" / "agent" / "runs" / f"mcp_discovery_{datetime.now():%Y%m%d_%H%M}.json"
    with calls.patch:
        for case in cases:
            rows.append(run_case(case, calls))
            row = rows[-1]
            print(f"{row['id']}: {'đạt' if row['passed'] else 'TRƯỢT ' + ','.join(row['failed']) + ' ' + (row['error'] or '')} · "
                  f"{row['seconds']}s · {row['model_calls']} lần gọi · {row['tokens']} token", flush=True)
            output.write_text(json.dumps({"summary": summarize(rows), "rows": rows}, ensure_ascii=False, indent=1) + "\n",
                              encoding="utf-8")
    print(json.dumps(summarize(rows), ensure_ascii=False, indent=1))
    print(f"saved {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
