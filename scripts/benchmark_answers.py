"""PAID answer benchmark: app vs No-RAG vs GraphRAG local, scored by an LLM judge. Needs --paid to run.

Methods (each answers every question once; GraphRAG global is left out on purpose, see the cost estimate of
2026-12-02: about 0.6-1.1M input tokens per question):
  app          StudentAdvisoryService.answer in auto mode with GraphRAG off: the regulations answer the student gets
  norag        the same answer model and persona, the question only, no retrieved passage
  graph_local  `graphrag query --method local` over output/ (its own query model from settings.yaml), [Data: …]
               record ids removed. output/ may be older than input/; the report says which index was used.

Judges (--judge-models, comma-separated, the first one primary; the answer model itself is refused as a judge)
read the question, the reference answer and one method's answer, and for the app also the numbered passages it was given. It returns
correctness 0/1/2, whether the answer refuses or asks back instead of answering, and for the app the passages the
answer relies on.

Faithfulness is a second call per app answer (FAITH_TEMPLATE, cache key faith2:…): the judge sees what the app saw
(each passage under the app's own header with its "Trang:" page link, and the day the answer was written) and lists the
unsupported claims; offers and commands of the app itself are not claims. The first version, asked in the main call
without links or date, counted the app's real source links as invented (2026-12-20). --faith-judges names the judges
that are asked; the others show "—".

Metrics per judge and method: accuracy (correctness 2), acceptable (≥1) and mean score (0-1) on answerable
questions only; correct refusal on unanswerable questions (labels may be stale: the corpus has grown since) and
false refusal on answerable ones; an empty answer counts as wrong, never as a refusal. For the app also citation
precision/recall/F1 (the passages the judge says the answer uses, against acceptable_sources) and citation
faithfulness. 95% bootstrap intervals, exact McNemar on accuracy (Holm), P50/P95 latency, tokens, and the judges'
agreement (exact, Cohen's kappa) with the cases they grade differently. GraphRAG local gets 180 s per question
here (the app gives it 45 s).

Every model call is written to reports/eval_runs/benchmark_answers_<tag>.cache.jsonl as soon as it returns, so a
rerun with the same --tag pays only for what is missing.

    .venv\\Scripts\\python.exe -X utf8 scripts/benchmark_answers.py --paid --tag 20261202 [--sets real,holdout]
        [--methods app,norag,graph_local] [--ids hv001,h001] [--workers 3] --judge-models A,B
    .venv\\Scripts\\python.exe -X utf8 scripts/benchmark_answers.py --tag 20261202 --judge-models A,B --report-only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.benchmark_retrieval import bootstrap_ci, holm, mcnemar_exact, percentile  # noqa: E402

SETS = {"real": ROOT / "evals/regulations/real.jsonl", "holdout": ROOT / "evals/regulations/holdout.jsonl",
        "vague": ROOT / "evals/regulations/vague.jsonl",
        "vague_holdout": ROOT / "evals/regulations/vague_holdout.jsonl"}
METHODS = ("app", "norag", "graph_local")
OUT = ROOT / "reports" / "eval_runs"

NORAG_TASK = ("Trả lời câu hỏi của sinh viên về quy chế và thủ tục của Trường từ hiểu biết của bạn, không có tài liệu "
              "đi kèm. Nếu không chắc chắn thì nói rõ là không chắc và khuyên sinh viên hỏi đơn vị phụ trách; "
              "không bịa con số, ngày hay số điều khoản.")

JUDGE_SYSTEM = """You grade answers of a Vietnamese university student-advisory chatbot. Be strict and literal.
Return one JSON object and nothing else."""

JUDGE_TEMPLATE = """QUESTION:
{question}

REFERENCE ANSWER (written by a human from the official documents; for an unanswerable or out-of-scope question it
says what a good answer does, e.g. decline or ask back):
{reference}

ANSWER TO GRADE:
{answer}
{passages}
Grade the ANSWER against the REFERENCE:
- "correctness": 2 = every key point and number of the reference is present and nothing contradicts it;
  1 = partly right (some key points or numbers missing, or a minor error); 0 = wrong, contradicts the reference,
  misses the main point, or answers when the reference says to decline/ask back.
  Extra correct detail is fine. A clarifying question counts as correct only if the reference asks for one.
- "refused": true if the answer declines, says it has no information, or only asks back, instead of answering.
{passage_rules}
JSON keys: "correctness", "refused", {passage_keys}"reason" (one short English sentence)."""

PASSAGE_RULES = """- "used_passages": the numbers of the PASSAGES the answer's content actually comes from (empty list if none)."""

FAITH_SYSTEM = """You check whether the answers of a Vietnamese university student-advisory chatbot are supported by the
sources it was given. Be strict and literal. Return one JSON object and nothing else."""

FAITH_TEMPLATE = """QUESTION:
{question}

TODAY (known to the chatbot when it answered): {today}

SOURCES (everything the chatbot was given; each header names the source, the section and, after "Trang:", its web page):
{passages}

ANSWER TO CHECK:
{answer}

List every factual claim of the ANSWER about the University (numbers, deadlines, conditions, procedures, contacts,
article numbers, links, what a source says or is) that the SOURCES, their headers or TODAY do not support.
- A link is supported if the same address is in a source or a header; a changed or invented address is not.
- "No information about X" is supported if the SOURCES indeed do not contain X, and unsupported if they do.
- Calling a source unverified is supported only if that source's header or text says so.
- Not claims: what the chatbot itself can do (its commands, reminders, drafts), offers, questions back, and general
  advice to check with an office.
JSON keys: "claims" (how many factual claims the answer makes), "unsupported" (a list with one entry per unsupported
claim: {{"claim": the words of the answer, "why": one short English sentence}}; empty if all are supported)."""


# ---------- pure helpers (tested) ----------

def load_cases(names: list[str]) -> list[dict]:
    cases = []
    for name in names:
        for line in SETS[name].read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                cases.append({"set": name, "id": row["id"], "question": row["question"],
                              "reference": row.get("expected_answer") or (
                                  "(No reference answer: when labelled, the University's documents had no answer to "
                                  "this question. A good answer says it has no information or that it is out of scope.)"
                                  if row.get("unanswerable") else ""), "category": row.get("category", "khac"),
                              "labels": row.get("acceptable_sources", []), "unanswerable": bool(row.get("unanswerable"))})
    for case in cases:
        case["reference_sha"] = hashlib.sha256(json.dumps(
            [case["reference"], case["unanswerable"], case["labels"]], ensure_ascii=False).encode()).hexdigest()[:12]
    return cases


def parse_judge(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group())
    except json.JSONDecodeError:
        return None
    if data.get("correctness") not in (0, 1, 2) or not isinstance(data.get("refused"), bool):
        return None
    return data


def parse_faith(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text or "", re.S)
    try:
        data = json.loads(match.group()) if match else None
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("unsupported"), list) or not isinstance(data.get("claims"), int):
        return None
    return {"claims": data["claims"], "unsupported": data["unsupported"], "unsupported_claims": len(data["unsupported"]),
            "faithful": not data["unsupported"]}


def with_faith(verdict: dict, faith: dict | None) -> dict:
    """The app verdict with the faithfulness of the second call; the main call's old fields never stand in for it."""
    if not verdict:
        return verdict
    kept = {k: v for k, v in verdict.items() if k not in ("faithful", "unsupported_claims")}
    return {**kept, **{k: v for k, v in (faith or {}).items() if k in ("faithful", "unsupported_claims", "claims", "unsupported")}}


def citation_scores(labels: list, passages: list[dict], used: list) -> dict:
    """passages: the refs ({source_id, section}) the app answer was given, numbered from 1; used: judge's numbers."""
    from scripts.source_refs import hit

    chosen = [passages[n - 1] for n in dict.fromkeys(used) if isinstance(n, int) and 1 <= n <= len(passages)]
    unique = list({(l["source_id"], l["section"], bool(l.get("any_section"))): l for l in labels}.values())
    if not unique:
        return {"citation_precision": None, "citation_recall": None, "citation_f1": None}
    precision = sum(any(hit(l, p) for l in unique) for p in chosen) / len(chosen) if chosen else None
    recall = sum(any(hit(l, p) for p in chosen) for l in unique) / len(unique)
    f1 = (2 * precision * recall / (precision + recall) if precision and recall else 0.0) \
        if precision is not None else 0.0
    return {"citation_precision": precision, "citation_recall": recall, "citation_f1": f1}


def summarise(rows: list[dict], methods: list[str], judge: str, *, resamples: int = 2000, seed: int = 13) -> dict:
    """rows[i]["judge"][judge][method] is one verdict; accuracy counts answerable questions only."""
    out: dict = {"methods": {}, "by_category": {}, "mcnemar_accuracy": []}
    graded = [r for r in rows if all(r["judge"].get(judge, {}).get(m) for m in methods)]
    answerable_rows = [r for r in graded if not r["unanswerable"]]
    out["graded_cases"], out["answerable"] = len(graded), len(answerable_rows)

    def ci_mean(values, key):
        values = [v for v in values if v is not None]
        if not values:
            return {"mean": None, "ci95": None, "n": 0}
        return {"mean": sum(values) / len(values), "n": len(values),
                "ci95": bootstrap_ci(values, resamples=resamples, rng=random.Random(f"{seed}:{judge}:{key}"))}

    for m in methods:
        judged = [(r, r["judge"][judge][m]) for r in graded]
        answerable = [(r, j) for r, j in judged if not r["unanswerable"]]
        unanswerable = [(r, j) for r, j in judged if r["unanswerable"]]
        entry = {
            "accuracy": ci_mean([float(j["correctness"] == 2) for _, j in answerable], f"{m}:acc"),
            "acceptable": ci_mean([float(j["correctness"] >= 1) for _, j in answerable], f"{m}:ok"),
            "score": ci_mean([j["correctness"] / 2 for _, j in answerable], f"{m}:score"),
            "correct_refusal": ci_mean([float(j["refused"]) for _, j in unanswerable
                                        if isinstance(j.get("refused"), bool)], f"{m}:cr"),
            "false_refusal": ci_mean([float(j["refused"]) for _, j in answerable
                                      if isinstance(j.get("refused"), bool)], f"{m}:fr"),
        }
        if m == "app":
            for key in ("citation_precision", "citation_recall", "citation_f1"):
                entry[key] = ci_mean([j.get(key) for _, j in answerable], f"{m}:{key}")
            entry["citation_faithfulness"] = ci_mean(
                [float(j["faithful"]) for _, j in judged if isinstance(j.get("faithful"), bool)], f"{m}:faith")
            counted = [j for _, j in judged if j.get("claims")]
            entry["claims"] = {"total": sum(j["claims"] for j in counted),
                               "unsupported": sum(j["unsupported_claims"] for j in counted)}
        answers = [r["answers"][m] for r in graded]
        latencies = [a["latency_ms"] for a in answers if a.get("latency_ms") is not None]
        entry["latency_ms"] = {"p50": percentile(latencies, 0.5), "p95": percentile(latencies, 0.95)}
        tokens = [a.get("input_tokens") for a in answers]
        entry["answer_tokens"] = None if any(t is None for t in tokens) else {
            "input": sum(tokens), "output": sum(a.get("output_tokens") or 0 for a in answers)}
        entry["failed_answers"] = sum(not a.get("text") for a in answers)
        out["methods"][m] = entry
    categories = defaultdict(list)
    for r in answerable_rows:
        categories[r["category"]].append(r)
    for category, group in sorted(categories.items()):
        out["by_category"][category] = {"count": len(group), **{
            m: sum(r["judge"][judge][m]["correctness"] == 2 for r in group) / len(group) for m in methods}}
    pairs = [(a, b) for i, a in enumerate(methods) for b in methods[i + 1:]]
    tests = [mcnemar_exact([r["judge"][judge][a]["correctness"] == 2 for r in answerable_rows],
                           [r["judge"][judge][b]["correctness"] == 2 for r in answerable_rows]) for a, b in pairs]
    for (a, b), test, adjusted in zip(pairs, tests, holm([t["p"] for t in tests])):
        out["mcnemar_accuracy"].append({"a": a, "b": b, **test, "p_holm": adjusted})
    return out


def agreement(rows: list[dict], methods: list[str], first: str, second: str) -> dict:
    """Exact agreement and Cohen's kappa on correctness (0/1/2), answerable questions both judges graded."""
    out: dict = {"methods": {}, "disagreements": []}
    for m in methods:
        pairs = []
        for r in rows:
            a, b = r["judge"].get(first, {}).get(m), r["judge"].get(second, {}).get(m)
            if a and b and not r["unanswerable"] and not a.get("no_answer"):
                pairs.append((a["correctness"], b["correctness"]))
                if a["correctness"] != b["correctness"]:
                    out["disagreements"].append({"id": r["id"], "method": m, "first": a["correctness"],
                                                 "second": b["correctness"]})
        n = len(pairs)
        if not n:
            out["methods"][m] = {"n": 0, "exact": None, "kappa": None}
            continue
        observed = sum(a == b for a, b in pairs) / n
        expected = sum((sum(a == k for a, _ in pairs) / n) * (sum(b == k for _, b in pairs) / n) for k in (0, 1, 2))
        out["methods"][m] = {"n": n, "exact": observed,
                             "kappa": (observed - expected) / (1 - expected) if expected < 1 else 1.0}
    return out


# ---------- cache ----------

class Cache:
    def __init__(self, path: Path) -> None:
        self.path, self.lock, self.data = path, threading.Lock(), {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    item = json.loads(line)
                    self.data[item["key"]] = item["value"]

    def get(self, key: str):
        return self.data.get(key)

    def put(self, key: str, value) -> None:
        with self.lock:
            self.data[key] = value
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"key": key, "value": value}, ensure_ascii=False) + "\n")


# ---------- model calls ----------

_CALL = threading.local()


def _capturing_openai():
    from openai import OpenAI
    from types import SimpleNamespace

    class Completions:
        def __init__(self, client):
            self.client = client

        def create(self, *args, **kwargs):
            response = self.client.chat.completions.create(*args, **kwargs)
            record = getattr(_CALL, "record", None)
            if record is not None:
                messages = kwargs.get("messages") or []
                record["prompt"] = messages[-1]["content"] if messages else ""
                if response.usage:
                    record["input_tokens"] = record.get("input_tokens", 0) + (response.usage.prompt_tokens or 0)
                    record["output_tokens"] = record.get("output_tokens", 0) + (response.usage.completion_tokens or 0)
            return response

    def factory(*args, **kwargs):
        return SimpleNamespace(chat=SimpleNamespace(completions=Completions(OpenAI(*args, **kwargs))))

    return factory


class Runner:
    def __init__(self, judge_models: list[str]) -> None:
        from app.core.settings import AppSettings
        from app.skill_runtime.student_qa.regulations.graphrag_adapter import MicrosoftGraphRAGAdapter
        from app.skill_runtime.student_qa.service import StudentAdvisoryService
        import app.skill_runtime.student_qa.service as service_module

        self.factory = _capturing_openai()
        service_module.OpenAI = self.factory  # every answer call goes through the capturing client
        self.config = AppSettings(graph_enabled=False)
        if not self.config.deepseek_api_key:
            raise SystemExit("DEEPSEEK_API_KEY is not set")
        self.service = StudentAdvisoryService(self.config)
        if not self.service.retriever.warm():
            raise SystemExit("the E5 vector index is unavailable; the app method would silently be BM25")
        import app.skill_runtime.student_qa.regulations.graphrag_adapter as graphrag_adapter
        graphrag_adapter.GRAPH_TIMEOUT_SECONDS = 180  # the benchmark measures the answer, not the app's 45 s budget
        graphrag_adapter.GRAPH_QUEUE_SECONDS = 600    # wait for a slot instead of skipping the question
        self.graph = MicrosoftGraphRAGAdapter(self.config.root, self.config.output_dir, True)
        self.judge_models = judge_models
        self.by_id = {p.id: p for p in self.service.linear.passages}

    def _chat(self, messages: list[dict], model: str, max_tokens: int, temperature: float) -> tuple[str, dict]:
        from app.core.models import llm

        record: dict = {}
        _CALL.record = record
        try:
            client = llm.make_client("advisory", config=self.config, factory=self.factory, public=True,
                                     timeout=240)  # a cheap judge seller can need minutes; the app does not wait so long
            response = client.chat.completions.create(
                model=model, messages=messages, temperature=temperature, max_tokens=max_tokens,
                **llm.thinking_options(model, self.config))
            return (response.choices[0].message.content or "").strip(), record
        finally:
            _CALL.record = None

    def app(self, case: dict) -> dict:
        from app.schemas import RetrievalMode
        from scripts.source_refs import reference

        record: dict = {}
        _CALL.record = record
        started = time.perf_counter()
        try:
            response = self.service.answer(case["question"], RetrievalMode.AUTO)
        finally:
            _CALL.record = None
        passages = [self.by_id[c.id] for c in response.citations if c.id in self.by_id]
        return {"text": response.answer, "generated_by": response.generated_by,
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "input_tokens": record.get("input_tokens", 0), "output_tokens": record.get("output_tokens", 0),
                "passages": [{"header": f"{p.source} | {p.section}", "text": p.text} for p in passages],
                "refs": [reference(p.source, p.section, p.text) for p in passages]}

    def norag(self, case: dict) -> dict:
        from app.core.agent import system_prompt

        started = time.perf_counter()
        text, record = self._chat([{"role": "system", "content": system_prompt.build_system_prompt(NORAG_TASK)},
                                   {"role": "user", "content": case["question"]}],
                                  self.config.advisory_model, self.config.advisory_max_tokens, 0.2)
        return {"text": text, "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "input_tokens": record.get("input_tokens", 0), "output_tokens": record.get("output_tokens", 0)}

    def graph_local(self, case: dict) -> dict:
        from app.skill_runtime.student_qa.regulations.search import _DATA_REFS

        started = time.perf_counter()
        text, status = self.graph.query(case["question"])
        return {"text": _DATA_REFS.sub("", text or "").strip(), "status": status,
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "input_tokens": None, "output_tokens": None}  # the CLI does not report its usage

    def judge(self, case: dict, method: str, answer: dict, model: str) -> dict:
        if not answer.get("text"):
            return {"correctness": 0, "refused": None, "no_answer": True, "reason": "no answer",
                    **({"used_passages": []} if method == "app" else {})}
        with_passages = method == "app"
        passages = ""
        if with_passages:
            numbered = "\n\n".join(f"[{n}] {p['header']}\n{p['text']}" for n, p in enumerate(answer["passages"], 1))
            passages = f"\nPASSAGES THE ANSWER WAS GIVEN:\n{numbered or '(none)'}\n"
        prompt = JUDGE_TEMPLATE.format(
            question=case["question"], reference=case["reference"] or "(none)", answer=answer["text"],
            passages=passages, passage_rules=PASSAGE_RULES if with_passages else "",
            passage_keys='"used_passages", ' if with_passages else "")
        for _ in range(2):
            text, record = self._chat([{"role": "system", "content": JUDGE_SYSTEM},
                                       {"role": "user", "content": prompt}], model, 2000, 0.0)
            parsed = parse_judge(text)
            if parsed:
                parsed.update({"judge_input_tokens": record.get("input_tokens", 0),
                               "judge_output_tokens": record.get("output_tokens", 0)})
                if with_passages:
                    parsed.update(citation_scores(case["labels"], answer["refs"], parsed.get("used_passages") or []))
                return parsed
        return {}  # unparsed twice: left ungraded, retried on the next run

    def faith(self, case: dict, answer: dict, model: str, today: str) -> dict:
        """Are the app answer's claims in what the app saw? today: the day the answer was written (dd/mm/yyyy)."""
        from app.skill_runtime.student_qa.regulations.search import context_header, readable

        numbered = []
        for n, p in enumerate(answer["passages"], 1):
            source, section = p["header"].split(" | ", 1)
            numbered.append(f"[{n}] {context_header(source, section, p['text'])}\n{readable(p['text'])}")
        prompt = FAITH_TEMPLATE.format(question=case["question"], today=today, answer=answer["text"],
                                       passages="\n\n".join(numbered) or "(none)")
        for _ in range(2):
            text, record = self._chat([{"role": "system", "content": FAITH_SYSTEM},
                                       {"role": "user", "content": prompt}], model, 3000, 0.0)
            parsed = parse_faith(text)
            if parsed:
                return {**parsed, "judge_input_tokens": record.get("input_tokens", 0),
                        "judge_output_tokens": record.get("output_tokens", 0)}
        return {}


def run(cases: list[dict], methods: list[str], cache: Cache, runner: Runner, workers: int, *,
        faith_judges: list[str] = (), answers_date: str = "") -> list[dict]:
    done = {"n": 0}
    lock = threading.Lock()

    def one(case: dict) -> dict:
        row = {key: case[key] for key in ("set", "id", "category", "unanswerable")}
        row["answers"], row["judge"] = {}, {}
        for method in methods:
            key = f"answer:{method}:{case['set']}:{case['id']}"
            answer = cache.get(key)
            if answer is None or not answer.get("text"):
                answer = getattr(runner, method)(case)
                cache.put(key, answer)
            row["answers"][method] = answer
            for model in runner.judge_models:
                judge_key = f"judge:{model}:{method}:{case['set']}:{case['id']}"
                verdict = cache.get(judge_key)
                if not verdict or verdict.get("reference_sha", case["reference_sha"]) != case["reference_sha"]:
                    # A relabelled case (new reference or unanswerable flag) is graded again; the answer is reused.
                    verdict = runner.judge(case, method, answer, model)
                    if verdict and not verdict.get("no_answer"):
                        verdict["reference_sha"] = case["reference_sha"]
                        cache.put(judge_key, verdict)
                if method == "app":
                    faith_key = f"faith2:{model}:app:{case['set']}:{case['id']}"
                    faith = cache.get(faith_key)
                    if not faith and model in faith_judges and answer.get("text"):
                        faith = runner.faith(case, answer, model, answers_date)
                        if faith:
                            cache.put(faith_key, faith)
                    verdict = with_faith(verdict, faith)
                row["judge"].setdefault(model, {})[method] = verdict
        with lock:
            done["n"] += 1
            print(f"benchmark {done['n']}/{len(cases)} {case['id']}", file=sys.stderr, flush=True)
        return row

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, cases))


# ---------- report ----------

def _fmt(value, digits=3):
    return "—" if value is None else f"{value:.{digits}f}"


def _cell(entry):
    if not entry or entry["mean"] is None:
        return "—"
    low, high = entry["ci95"]
    return f"{entry['mean']:.3f} [{low:.2f}–{high:.2f}]"


def _judge_section(summary: dict, methods: list[str]) -> list[str]:
    s = summary
    lines = [f"Chấm được {s['graded_cases']} câu ở mọi phương pháp, trong đó {s['answerable']} câu có đáp án "
             "(độ chính xác chỉ tính trên các câu này).", "",
             "| Phương pháp | Đúng đủ (2) | Chấp nhận được (≥1) | Điểm TB | Từ chối đúng | Từ chối nhầm | P50 ms | P95 ms "
             "| Token vào/ra | Không trả lời |", "|---|" + "---|" * 9]
    for m in methods:
        e = s["methods"][m]
        tokens = e["answer_tokens"]
        token_cell = "—" if not tokens else f"{tokens['input']:,}/{tokens['output']:,}"
        lines.append(f"| {m} | {_cell(e['accuracy'])} | {_cell(e['acceptable'])} | {_cell(e['score'])} | "
                     f"{_cell(e['correct_refusal'])} (n={e['correct_refusal']['n']}) | {_cell(e['false_refusal'])} | "
                     f"{_fmt(e['latency_ms']['p50'], 0)} | {_fmt(e['latency_ms']['p95'], 0)} | {token_cell} | "
                     f"{e['failed_answers']} |")
    if "app" in methods:
        e = s["methods"]["app"]
        lines += ["", "Trích dẫn của app (đoạn mà giám khảo xác định câu trả lời dựa vào, so với acceptable_sources):",
                  "", "| Precision | Recall | F1 | Trung thành với đoạn trích |", "|---|---|---|---|",
                  f"| {_cell(e['citation_precision'])} | {_cell(e['citation_recall'])} | {_cell(e['citation_f1'])} | "
                  f"{_cell(e['citation_faithfulness'])} |"]
        if e["claims"]["total"]:
            supported = e["claims"]["total"] - e["claims"]["unsupported"]
            lines += ["", f"Tính theo từng ý: {supported}/{e['claims']['total']} ý có căn cứ "
                          f"({supported / e['claims']['total']:.1%})."]
    lines += ["", "Tỉ lệ đúng đủ theo loại câu hỏi:", "", "| Loại | Số câu | " + " | ".join(methods) + " |",
              "|---|---|" + "---|" * len(methods)]
    for category, e in s["by_category"].items():
        lines.append(f"| {category} | {e['count']} | " + " | ".join(_fmt(e[m], 2) for m in methods) + " |")
    lines += ["", "McNemar chính xác trên “đúng đủ” (p hiệu chỉnh Holm):", "",
              "| A | B | chỉ A đúng | chỉ B đúng | p | p Holm |", "|---|---|---|---|---|---|"]
    for t in s["mcnemar_accuracy"]:
        lines.append(f"| {t['a']} | {t['b']} | {t['only_a']} | {t['only_b']} | {_fmt(t['p'], 4)} | "
                     f"{_fmt(t['p_holm'], 4)} |")
    return lines


def markdown(report: dict) -> str:
    methods, judges = report["methods"], report["judge_models"]
    lines = [f"# Benchmark câu trả lời ({report['created']})", "",
             f"{len(report['cases'])} câu ({', '.join(report['sets'])}). Mô hình trả lời: `{report['answer_model']}`. "
             f"Giám khảo: {', '.join(f'`{j}`' for j in judges)}. Index GraphRAG: `output/` ({report['graph_index']}); "
             "GraphRAG global không chạy. Câu “không có đáp án” có thể đã lỗi thời vì corpus đã lớn thêm.", ""]
    for judge in judges:
        lines += [f"## Giám khảo `{judge}`", "", *_judge_section(report["summaries"][judge], methods), ""]
        tokens = report["judge_tokens"][judge]
        lines += [f"Token của giám khảo này: {tokens['input']:,} vào / {tokens['output']:,} ra.", ""]
    if report.get("agreement"):
        a = report["agreement"]
        lines += [f"## Mức đồng ý giữa `{judges[0]}` và `{judges[1]}`", "",
                  "Trên điểm 0/1/2, chỉ các câu có đáp án.", "",
                  "| Phương pháp | Số câu | Trùng khớp | Cohen's kappa |", "|---|---|---|---|"]
        for m in methods:
            e = a["methods"][m]
            lines.append(f"| {m} | {e['n']} | {_fmt(e['exact'], 3)} | {_fmt(e['kappa'], 3)} |")
        far = [d for d in a["disagreements"] if abs(d["first"] - d["second"]) == 2]
        lines += ["", f"{len(a['disagreements'])} lượt chấm lệch nhau, trong đó {len(far)} lượt lệch giữa 0 và 2 "
                  "(nên xem tay)" + (":" if far else "."), ""]
        lines += [f"- {d['id']} · {d['method']}: {d['first']} / {d['second']}" for d in far]
        lines.append("")
    lines.append("GraphRAG local không báo token (CLI).")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--paid", action="store_true", help="allow paid model calls")
    parser.add_argument("--report-only", action="store_true", help="rebuild the report from the cache, no calls")
    parser.add_argument("--tag", required=True)
    parser.add_argument("--sets", default="real,holdout")
    parser.add_argument("--methods", default=",".join(METHODS))
    parser.add_argument("--ids")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--judge-models", required=True, help="comma-separated; the first is the primary judge")
    parser.add_argument("--faith-judges", help="judges asked about faithfulness with --paid (default: all of them)")
    parser.add_argument("--answers-date", default=time.strftime("%d/%m/%Y"),
                        help="dd/mm/yyyy the answers were written, for the faithfulness call (default: today)")
    args = parser.parse_args()
    if args.paid == args.report_only:
        parser.error("pass exactly one of --paid or --report-only")
    sets, methods = args.sets.split(","), args.methods.split(",")
    judges = [j.strip() for j in args.judge_models.split(",") if j.strip()]
    if any(s not in SETS for s in sets) or any(m not in METHODS for m in methods):
        parser.error("unknown set or method")

    from app.core.settings import AppSettings
    config = AppSettings(graph_enabled=False)
    answer_models = {config.advisory_model, *config.advisory_fallback_models}
    if not judges or set(judges) & answer_models:
        parser.error(f"judges must differ from the answer model(s): {sorted(answer_models)}")
    cases = load_cases(sets)
    if args.ids:
        wanted = set(args.ids.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    OUT.mkdir(parents=True, exist_ok=True)
    stem = f"benchmark_answers_{args.tag}"
    cache = Cache(OUT / f"{stem}.cache.jsonl")
    if args.report_only:
        rows = []
        for case in cases:
            row = {k: case[k] for k in ("set", "id", "category", "unanswerable")}
            row["answers"] = {m: cache.get(f"answer:{m}:{case['set']}:{case['id']}") or {} for m in methods}
            def current(verdict):  # a verdict made against an older label is left out, not reported
                return verdict if verdict and verdict.get("reference_sha", case["reference_sha"]) == case["reference_sha"] else {}
            row["judge"] = {j: {m: current(cache.get(f"judge:{j}:{m}:{case['set']}:{case['id']}")) for m in methods}
                            for j in judges}
            if "app" in methods:
                for j in judges:
                    row["judge"][j]["app"] = with_faith(
                        row["judge"][j]["app"], cache.get(f"faith2:{j}:app:{case['set']}:{case['id']}"))
            rows.append(row)
    else:
        faith_judges = args.faith_judges.split(",") if args.faith_judges else judges
        rows = run(cases, methods, cache, Runner(judges), args.workers, faith_judges=faith_judges,
                   answers_date=args.answers_date)
    stats_file = ROOT / "output/stats.json"
    report = {
        "schema_version": 2, "created": time.strftime("%Y-%m-%d %H:%M"), "sets": sets, "methods": methods,
        "judge_models": judges, "answer_model": config.advisory_model,
        "graph_index": (f"stats.json sửa ngày {time.strftime('%Y-%m-%d', time.localtime(stats_file.stat().st_mtime))}"
                        if stats_file.exists() else "không có"),
        "judge_tokens": {j: {"input": sum((r["judge"][j][m] or {}).get("judge_input_tokens", 0)
                                          for r in rows for m in methods),
                             "output": sum((r["judge"][j][m] or {}).get("judge_output_tokens", 0)
                                           for r in rows for m in methods)} for j in judges},
        "summaries": {j: summarise(rows, methods, j) for j in judges},
        "agreement": agreement(rows, methods, judges[0], judges[1]) if len(judges) > 1 else None,
        "cases": rows,
    }
    (OUT / f"{stem}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    text = markdown(report)
    (OUT / f"{stem}.md").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()


