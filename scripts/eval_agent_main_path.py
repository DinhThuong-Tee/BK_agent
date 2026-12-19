"""Measure the agent main path against the old chain (docs/agent_main_path_plan.md 5a/5g). Paid: --with-model.

Two measurements, each with AGENT_MAIN_PATH off (the old chain) and on (the agent loop), on isolated temporary data
(chat, calendar, graph, skills, tokens: as tests/conftest.py does), so no real calendar, Google, Telegram or mail is
read or written. The mail modules are left alone (tests/student_requests/test_student_mail_send.py: only student-requests imports
them): no tool on either path sends mail, which leaves only through «Xác nhận gửi». The owner's model settings are
used as they are (the models the app calls).

- ``choice`` (evals/agent/skill_choice.jsonl): which skill each message reaches.
  Off: the code routes (scripts/eval_skill_choice.py), then one intent-model call for the rest; the intent's action is
  mapped to its skill. On: the message is sent to /v1/chat; the agent model's first decision is kept and the turn
  ends there with an ``ask`` (no tool runs). The tool is mapped to its skill (``skill_view`` to the skill it opens, ``ask`` →
  "ask", ``finish`` → "none"). Code decisions before the model (a typed "chốt"/"hủy", the old chain for a waiting
  Telegram ID) are mapped the same way. Cases with an attachment are skipped (no file is uploaded here).
- ``qa`` (evals/regulations/real.jsonl): the 82 real questions sent whole to /v1/chat; the answer is scored with the
  rules of scripts/eval_regulations.py (lexical screen, refusal, clarification) and the time and model calls per turn
  are kept.

Usage: .venv\\Scripts\\python.exe -X utf8 scripts/eval_agent_main_path.py --with-model --part choice|qa|both
       [--limit N] [--start N] [--output evals/agent/runs/<name>.json]
"""
from __future__ import annotations

import os

os.environ["CHAT_DATABASE_URL"] = ""  # set before app.core.settings loads .env, as tests/conftest.py does
os.environ["LANGFUSE_ENABLED"] = "false"
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
# No memory review, skill review or dreaming after the eval's turns: more paid calls, and they write the memory.
os.environ["MEMORY_BACKGROUND"] = "false"

import argparse  # noqa: E402
import dataclasses  # noqa: E402
import functools  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import statistics  # noqa: E402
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

from fastapi.testclient import TestClient  # noqa: E402

from app import chat_store  # noqa: E402
from app.core import tracing  # noqa: E402
from app.core.agent import runtime as agent_runtime  # noqa: E402
from app.core.agent import tools as agent_tools  # noqa: E402
from app.core.chat import main_path  # noqa: E402
from app.core.models import router as model_router  # noqa: E402
from app.core.skills import bridge as skill_bridge  # noqa: E402
from app.core.tasks import intents as task_intents  # noqa: E402
from scripts import eval_regulations as regulations_eval  # noqa: E402
from scripts import eval_skill_choice  # noqa: E402
from scripts.source_refs import recall  # noqa: E402
from skills import registry  # noqa: E402
from app.skill_runtime.student_qa.regulations import graphrag_adapter  # noqa: E402

CHOICE_CASES = ROOT / "evals" / "agent" / "skill_choice.jsonl"
QA_CASES = ROOT / "evals" / "regulations" / "real.jsonl"
DRAFT_COMMAND = "/lich 14h30 ngày mai họp nhóm"  # a calendar draft made in code, for cases with state "pending"
# The old chain: "advisory" goes to the regulations (no user skill is installed here); "agent_run" is the calendar loop.
OLD_ACTION_SKILL = {"advisory": "student-qa", "agent_run": "personal-calendar", "clarify": "ask"}


def isolate(stack: ExitStack, base: Path) -> None:
    from app.skill_runtime.connections import google_calendar
    from app.skill_runtime.custom_skills import sandbox, skills
    from app.skill_runtime.personal_calendar import telegram_calendar
    from mcp_servers.services.study_profile import private_graph
    from app.core.agent import prompt_builder
    from app.core.memory import store as memory_store
    from app.core.persona import personalization

    data = base / "data"
    data.mkdir(parents=True)
    # A copy of the owner's memory: the prompt holds what the app's holds, and the ``memory`` tool writes only here.
    if memory_store.MEMORY_DIR.is_dir():
        shutil.copytree(memory_store.MEMORY_DIR, data / "memories")
    (base / "user_skills").mkdir()
    for target, name, value in [
        (skills, "SKILL_ROOT", base / "user_skills"), (sandbox, "RUNTIME_ROOT", data / "python-wasi"),
        (personalization, "SETTINGS_FILE", data / "personalization.json"),
        (prompt_builder, "SOUL_FILE", data / "SOUL.md"), (memory_store, "MEMORY_DIR", data / "memories"),
        (google_calendar, "CLIENT_FILE", data / "google-calendar-client.json"),
        (google_calendar, "TOKEN_FILE", data / "google-calendar-token.bin"),
        (telegram_calendar, "TOKEN_FILE", data / "telegram-token.bin"),
        (telegram_calendar, "RECIPIENT_FILE", data / "telegram-recipient.json"),
        (chat_store, "DB_PATH", base / "chat.sqlite3"),
        (private_graph, "DB_PATH", base / "private_graph.sqlite3"),
        (telegram_calendar, "DB_PATH", base / "telegram-calendar.sqlite3"),
        (skills, "DB_PATH", base / "skills.sqlite3"), (skills, "LOG_PATH", base / "skills.log"),
    ]:
        stack.enter_context(patch.object(target, name, value))


def flag(on: bool):
    return patch.object(agent_tools, "settings", dataclasses.replace(agent_tools.settings, agent_main_path=on))


class Calls:
    """Model calls and tokens of one turn, counted where every model call is recorded (tracing.record_llm).

    ``detail`` keeps each call as Langfuse would (goal 3b): its trace name (``agent-decide``, ``answer``…), wall
    seconds, prompt and completion tokens, and for a decision the tool it chose. A streamed call's seconds end when
    the stream opens, so it is marked ``stream``."""

    def __init__(self):
        self.reset()
        original = tracing.record_llm

        def counted(model, request, call, **kwargs):
            started = time.perf_counter()
            response = original(model, request, call, **kwargs)
            item = {"name": tracing._call_name.get() or kwargs.get("name", "llm"),
                    "seconds": round(time.perf_counter() - started, 2)}
            self.count += 1
            self.names.append(kwargs.get("name", "llm"))
            usage = getattr(response, "usage", None)
            self.tokens += (getattr(usage, "total_tokens", 0) or 0) if usage else 0
            if usage:
                item["prompt_tokens"] = getattr(usage, "prompt_tokens", 0) or 0
                item["completion_tokens"] = getattr(usage, "completion_tokens", 0) or 0
            if request.get("stream"):
                item["stream"] = True
            elif item["name"] == "agent-decide":
                try:
                    item["tool"] = json.loads(response.choices[0].message.content or "{}").get("tool")
                except Exception:  # noqa: BLE001 - the app reports an odd decision itself
                    item["tool"] = None
            self.detail.append(item)
            return response
        self.patch = patch.object(tracing, "record_llm", counted)
        self.graph_patch = patch.object(graphrag_adapter.MicrosoftGraphRAGAdapter, "query", self._graph_counted())

    def _graph_counted(self):
        """GraphRAG's query (a child process with its own model calls, so record_llm never sees them): its seconds,
        the embedding tokens its log writes (logs/query.log, "Metrics for …embedding…") and an estimate of the
        completion: the prompt is at most the local search system prompt + ``max_context_tokens`` (GraphRAG's default
        12.000; the log says "Reached token limit" on every query) + the question; the answer is counted with o200k.
        The completion streams, so GraphRAG logs no tokens for it."""
        original = graphrag_adapter.MicrosoftGraphRAGAdapter.query

        def counted(adapter, question):
            log = Path(adapter.root) / "logs" / "query.log"
            start = log.stat().st_size if log.exists() else 0
            started = time.perf_counter()
            answer, status = original(adapter, question)
            item = {"name": "graphrag", "seconds": round(time.perf_counter() - started, 2), "answered": bool(answer)}
            try:
                with log.open("rb") as handle:
                    handle.seek(start)
                    written = handle.read().decode("utf-8", "replace")
                item["embedding_tokens"] = sum(int(match) for match in GRAPH_EMBEDDING_TOKENS.findall(written))
            except OSError:
                item["embedding_tokens"] = None
            if answer:
                item["prompt_tokens_estimate"] = graph_prompt_tokens(adapter.root) + len(o200k().encode(question))
                item["completion_tokens_estimate"] = len(o200k().encode(answer))
            self.detail.append(item)
            return answer, status
        return counted

    def reset(self):
        self.count, self.tokens, self.names, self.detail = 0, 0, [], []


# One metrics block of the embedding model in GraphRAG's query log; its "prompt_tokens" line.
GRAPH_EMBEDDING_TOKENS = re.compile(r"Metrics for [^\n]*embedding[^\n]*\{[^}]*?\"prompt_tokens\": (\d+)", re.S)
GRAPH_CONTEXT_TOKENS = 12_000  # graphrag.config.defaults LocalSearchDefaults.max_context_tokens (settings.yaml sets none)


@functools.cache
def o200k():
    import tiktoken
    return tiktoken.get_encoding("o200k_base")


@functools.cache
def graph_prompt_tokens(root) -> int:
    """The local search system prompt (settings.yaml local_search.prompt) + the most context it holds."""
    prompt = Path(root) / "prompts" / "local_search_system_prompt.txt"
    return len(o200k().encode(prompt.read_text(encoding="utf-8"))) + GRAPH_CONTEXT_TOKENS


def post(client, session, text, **extra):
    response = client.post("/v1/chat", json={"question": text, "session_id": session, "request_id": str(uuid4()),
                                             **extra})
    return response.status_code, (response.json() if response.headers.get("content-type", "").startswith(
        "application/json") else {})


def prepare(client, case) -> str:
    session = str(uuid4())
    if case.get("state") == "pending":
        post(client, session, DRAFT_COMMAND)
    elif case.get("state") == "awaiting_telegram_id":
        chat_store.put_state(session, {"awaiting_telegram_id": True})
    return session


def tool_skill(tool: str, arguments: dict) -> str:
    if tool == "skill_view":
        return str((arguments or {}).get("skill"))
    # A skill tool by its catalogue name: on the main path its MCP name (docs/mcp_server_plan.md bước 4h).
    return {"ask": "ask", "finish": "none"}.get(tool) or agent_tools.owner(tool) or f"<{tool}>"


def action_skill(action: str) -> str:
    return OLD_ACTION_SKILL.get(action) or skill_bridge.action_owner(action) or f"<{action}>"


def choice_off(client, case) -> dict:
    how, skill = eval_skill_choice.route(case)
    if how == "code":
        return {"how": "code", "got": skill}
    session = prepare(client, case)
    started = time.perf_counter()
    intent = task_intents.extract(case["text"], chat_store.get_state(session), datetime.now().astimezone())
    return {"how": "intent_model", "action": intent.action, "got": action_skill(intent.action),
            "seconds": round(time.perf_counter() - started, 2)}


def choice_on(client, case) -> dict:
    session = prepare(client, case)
    seen: dict = {}
    original_decide, original_intent, original_extract = agent_runtime.decide, main_path.turn_intent, task_intents.extract

    def first(context, timeout, response_observer=None):
        decision = original_decide(context, timeout, response_observer=response_observer)
        seen["decision"] = {"tool": decision.tool, "arguments": decision.arguments, "plan": decision.plan,
                            "parallel": [read.model_dump() for read in decision.parallel]}
        # The turn ends here with a question (terminal, writes nothing outside the temporary chat): no tool runs.
        return agent_runtime.Decision(tool="ask", arguments={"question": "(eval: dừng sau quyết định đầu)"})

    def coded(question, state, *args, **kwargs):  # main_path.turn_intent's own signature, whatever it grows
        intent = original_intent(question, state, *args, **kwargs)
        seen["turn_intent"] = intent.action
        return intent

    def extracted(*args, **kwargs):
        intent = original_extract(*args, **kwargs)
        seen["intent_model"] = intent.action
        return intent

    started = time.perf_counter()
    with patch.object(agent_runtime, "decide", first), patch.object(main_path, "turn_intent", coded), \
         patch.object(task_intents, "extract", extracted):
        status, body = post(client, session, case["text"])
    row = {"seconds": round(time.perf_counter() - started, 2), "status_code": status}
    if "decision" in seen:
        decision = seen["decision"]
        return {**row, "how": "agent_model", "tool": decision["tool"], "arguments": decision["arguments"],
                "plan": decision["plan"], "parallel": decision["parallel"],
                "got": tool_skill(decision["tool"], decision["arguments"])}
    if seen.get("turn_intent") and seen["turn_intent"] != "agent_run":
        return {**row, "how": "code", "action": seen["turn_intent"], "got": action_skill(seen["turn_intent"])}
    if "intent_model" in seen:
        return {**row, "how": "old_chain_intent_model", "action": seen["intent_model"],
                "got": action_skill(seen["intent_model"])}
    skills_shown = [action.get("skill_id") for action in body.get("actions", []) if action.get("skill_id")]
    return {**row, "how": "before_main_path", "got": skills_shown[0] if skills_shown else "none",
            "answer": (body.get("answer") or "")[:200]}


def run_choice(client, cases, calls, start: int = 0) -> dict:
    rows = []
    total = start + len(cases)
    for number, case in enumerate(cases, start + 1):
        if case.get("state") == "attachment":
            rows.append({**case, "skipped": "attachment"})
            continue
        row = {**case}
        for name, run, on in (("off", choice_off, False), ("on", choice_on, True)):
            calls.reset()
            with flag(on):
                try:
                    result = run(client, case)
                except (Exception, model_router.ModelFailed) as error:  # noqa: BLE001 - recorded, the run goes on
                    # ModelFailed is a progress.Stopped (BaseException): one connection error stopped the whole paid
                    # run at case 213 on 2026-12-16.
                    result = {"how": "error", "got": f"<error {type(error).__name__}>", "error": str(error)[:300]}
            row[name] = {**result, "model_calls": calls.count, "right": result["got"] == case["expect"]}
        rows.append(row)
        print(f"[choice {number}/{total}] {case['id']}: expect {case['expect']} · off {row['off']['got']} · "
              f"on {row['on']['got']}", flush=True)
    return {"rows": rows, "summary": summarize_choice(rows)}


def summarize_choice(rows) -> dict:
    scored = [row for row in rows if "skipped" not in row]
    summary = {"cases": len(scored), "skipped": len(rows) - len(scored)}
    for name in ("off", "on"):
        right = sum(row[name]["right"] for row in scored)
        summary[name] = {"right": right, "rate": round(right / len(scored), 4) if scored else None,
                         "model_calls": sum(row[name]["model_calls"] for row in scored),
                         "errors": sum(row[name]["how"] == "error" for row in scored)}
    by_skill: dict = {}
    for row in scored:
        counts = by_skill.setdefault(row["expect"], {"total": 0, "off": 0, "on": 0})
        counts["total"] += 1
        counts["off"] += row["off"]["right"]
        counts["on"] += row["on"]["right"]
    summary["by_expected"] = dict(sorted(by_skill.items()))
    summary["on_tools"] = {}
    for row in scored:
        tool = row["on"].get("tool") or row["on"]["how"]
        summary["on_tools"][tool] = summary["on_tools"].get(tool, 0) + 1
    return summary


def score_answer(case, body) -> dict:
    answer = body.get("answer") or ""
    model_success = bool(answer) and body.get("task_status") not in {"unavailable", "error"}
    found = [{"source_id": item.get("source_id") or item.get("source"), "section": item.get("section", "")}
             for item in body.get("citations", [])]
    source_recall = recall(case["acceptable_sources"], found)
    row = {"answer": answer, "task_status": body.get("task_status"), "generated_by": body.get("generated_by"),
           "citations": len(found), "source_recall": round(source_recall, 4) if source_recall is not None else None,
           "model_success": model_success}
    if case["unanswerable"]:
        row["refused_unanswerable"] = regulations_eval._refuses(answer) if model_success else None
        row["needs_human_review"] = not model_success or not row["refused_unanswerable"]
    elif model_success:
        checked = regulations_eval._rule_check(answer, case)
        row.update({"missing_points": checked["missing_points"], "missing_numbers": checked["missing_numbers"],
                    "needs_human_review": checked["needs_human_review"]})
    else:
        row["needs_human_review"] = True
    expected = case.get("expect_clarification")
    if expected is not None:
        if model_success:
            cohort, program = regulations_eval._asked_clarification_fields(answer)
            insufficient = regulations_eval._reports_insufficient_information(answer)
            row["clarification_correct"] = ((cohort and program) or case.get("accept_insufficient_information", False)
                                            and insufficient) if expected else not (cohort or program)
        else:
            row["clarification_correct"] = None
        row["needs_human_review"] |= not row["clarification_correct"]
    return row


def run_qa(client, cases, calls) -> dict:
    rows = []
    for number, case in enumerate(cases, 1):
        row = {"id": case["id"], "category": case["category"], "question": case["question"]}
        for name, on in (("off", False), ("on", True)):
            calls.reset()
            started = time.perf_counter()
            with flag(on):
                try:
                    status, body = post(client, str(uuid4()), case["question"])
                except (Exception, model_router.ModelFailed) as error:  # noqa: BLE001
                    status, body = 0, {"answer": "", "task_status": "error", "error": str(error)[:300]}
            row[name] = {**score_answer(case, body), "status_code": status,
                         "seconds": round(time.perf_counter() - started, 2), "model_calls": calls.count,
                         "model_call_names": calls.names, "tokens": calls.tokens, "calls": calls.detail}
        rows.append(row)
        print(f"[qa {number}/{len(cases)}] {case['id']}: off {row['off']['seconds']}s "
              f"{'ok' if not row['off']['needs_human_review'] else 'review'} · on {row['on']['seconds']}s "
              f"{'ok' if not row['on']['needs_human_review'] else 'review'}", flush=True)
    return {"rows": rows, "summary": summarize_qa(rows)}


def summarize_qa(rows) -> dict:
    summary = {"cases": len(rows)}
    for name in ("off", "on"):
        part = [row[name] for row in rows]
        seconds = [item["seconds"] for item in part]
        clar = [item["clarification_correct"] for item in part if item.get("clarification_correct") is not None]
        refusals = [item["refused_unanswerable"] for item in part if item.get("refused_unanswerable") is not None]
        recalls = [item["source_recall"] for item in part if item["source_recall"] is not None]
        summary[name] = {
            "rule_pass": sum(not item["needs_human_review"] for item in part),
            "model_success": sum(item["model_success"] for item in part),
            "clarification_correct": f"{sum(clar)}/{len(clar)}",
            "unanswerable_refused": f"{sum(refusals)}/{len(refusals)}",
            "mean_source_recall": round(statistics.mean(recalls), 4) if recalls else None,
            "median_seconds": round(statistics.median(seconds), 2), "p90_seconds": round(
                sorted(seconds)[max(0, int(len(seconds) * 0.9) - 1)], 2),
            "mean_model_calls": round(statistics.mean(item["model_calls"] for item in part), 2),
            "tokens": sum(item["tokens"] for item in part),
            **latency(part),
        }
    off, on = summary["off"]["median_seconds"], summary["on"]["median_seconds"]
    summary["median_slowdown"] = round(on / off - 1, 4) if off else None
    return summary


def percentile(values, share: float) -> float | None:
    """Nearest-rank percentile (p95 of 21 turns is the 20th slowest)."""
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(share * len(ordered)) - 1)], 2) if ordered else None


def latency(part) -> dict:
    """p50/p95 seconds, tokens per turn and where the time went, by trace name (goal 3b)."""
    seconds = [item["seconds"] for item in part]
    calls = [call for item in part for call in item.get("calls", [])]
    by_name: dict = {}
    for call in calls:
        entry = by_name.setdefault(call["name"], {"calls": 0, "seconds": 0.0, "prompt_tokens": 0,
                                                  "completion_tokens": 0})
        entry["calls"] += 1
        entry["seconds"] += call["seconds"]
        entry["prompt_tokens"] += call.get("prompt_tokens", 0)
        entry["completion_tokens"] += call.get("completion_tokens", 0)
    turns = len(part) or 1
    graph = [call for call in calls if call["name"] == "graphrag"]
    graph_tokens = sum((call.get("embedding_tokens") or 0) + call.get("prompt_tokens_estimate", 0)
                       + call.get("completion_tokens_estimate", 0) for call in graph)
    decided: dict = {}
    for call in calls:
        if call["name"] == "agent-decide":
            decided[str(call.get("tool"))] = decided.get(str(call.get("tool")), 0) + 1
    return {
        "p50_seconds": percentile(seconds, 0.5), "p95_seconds": percentile(seconds, 0.95),
        "tokens_per_turn": round(sum(item["tokens"] for item in part) / turns),
        "prompt_tokens_per_turn": round(sum(call.get("prompt_tokens", 0) for call in calls) / turns),
        "completion_tokens_per_turn": round(sum(call.get("completion_tokens", 0) for call in calls) / turns),
        # GraphRAG's model calls are not in "tokens" (a child process): counted apart, the completion estimated.
        "graph_queries_per_turn": round(len(graph) / turns, 2),
        "graph_seconds_per_turn": round(sum(call["seconds"] for call in graph) / turns, 2),
        "graph_tokens_per_turn_estimate": round(graph_tokens / turns),
        "all_tokens_per_turn_estimate": round((sum(item["tokens"] for item in part) + graph_tokens) / turns),
        "per_turn_by_call": {name: {"calls": round(entry["calls"] / turns, 2),
                                    "seconds": round(entry["seconds"] / turns, 2),
                                    "seconds_per_call": round(entry["seconds"] / entry["calls"], 2),
                                    "prompt_tokens": round(entry["prompt_tokens"] / turns),
                                    "completion_tokens": round(entry["completion_tokens"] / turns)}
                             for name, entry in sorted(by_name.items())},
        "decided_tools": dict(sorted(decided.items(), key=lambda pair: -pair[1])),
    }


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--with-model", action="store_true", help="opt in: every case calls the configured models")
    parser.add_argument("--part", choices=("choice", "qa", "both"), default="both")
    parser.add_argument("--limit", type=int, help="first N cases of each set, for a trial run")
    parser.add_argument("--every", type=int, default=1,
                        help="qa: every Nth question only (--every 4: 21 of the 82, the latency sample of goal 3b)")
    parser.add_argument("--start", type=int, default=0,
                        help="choice: skip the first N cases (go on after a run that stopped; numbering stays the same)")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.with_model:
        parser.error("--with-model is required: this eval calls the configured (paid) models")
    output = args.output or ROOT / "evals" / "agent" / "runs" / f"main_path_{datetime.now():%Y%m%d_%H%M}.json"
    report: dict = {"started": datetime.now().isoformat(timespec="seconds"), "part": args.part, "limit": args.limit,
                    "start": args.start}
    calls = Calls()
    # Windows may still hold the temporary chat.sqlite3 when the directory is removed (2026-12-08: a full paid run lost
    # its report that way), so a cleanup error must not stop the report from being written.
    with tempfile.TemporaryDirectory(prefix="agent-main-path-eval-", ignore_cleanup_errors=True) as directory, \
            ExitStack() as stack:
        isolate(stack, Path(directory))
        stack.enter_context(calls.patch)
        stack.enter_context(calls.graph_patch)
        from app.main import app
        from app.core.mcp import server_link
        from mcp_servers.core import in_process
        # The tools named mcp__<sub-server>__<tool> reach the MCP server in this process, never the real :8001/:8000.
        server = in_process.client(app, Path(directory) / "mcp-results", server_link.KEY)
        stack.enter_context(patch.dict(server_link._state, {"client": server}))
        client = stack.enter_context(TestClient(app))
        if args.part in {"choice", "both"}:
            report["choice"] = run_choice(client, load(CHOICE_CASES)[args.start:][:args.limit], calls, args.start)
        if args.part in {"qa", "both"}:
            report["qa"] = run_qa(client, load(QA_CASES)[::max(1, args.every)][:args.limit], calls)
    report["finished"] = datetime.now().isoformat(timespec="seconds")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value["summary"] for key, value in report.items() if isinstance(value, dict)
                      and "summary" in value}, ensure_ascii=False, indent=2))
    print(f"saved {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
