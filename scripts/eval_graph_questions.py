"""Ask the graph-mode questions against one GraphRAG output dir and score topic coverage.

Without --with-model it only lists the plan: `graphrag query` calls the completion and
embedding models (paid). Topic coverage is a word-share proxy; must_not_claim hits are
flagged for a human to read, never auto-judged.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.skill_runtime.student_qa.regulations.graphrag_adapter import MicrosoftGraphRAGAdapter  # noqa: E402
from scripts.check_entity_grounding import fold  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TOPIC_SHARE = 0.5
STOP = {"va", "cua", "cho", "theo", "la", "co", "cac", "nhung", "mot", "khi", "duoc", "trong", "tai", "the", "hoac", "khong"}


def words(text: str) -> set[str]:
    return {w for w in fold(text).split() if w not in STOP and len(w) > 1}


def topic_covered(topic: str, answer: str) -> bool:
    want = words(topic)
    return bool(want) and len(want & words(answer)) / len(want) >= TOPIC_SHARE


def score(case: dict, answer: str | None) -> dict:
    answer = answer or ""
    covered = [topic_covered(t, answer) for t in case["expected_topics"]]
    flags = [c for c in case.get("must_not_claim", []) if topic_covered(c, answer)]
    return {"topics_covered": sum(covered), "topics_total": len(covered),
            "missing_topics": [t for t, ok in zip(case["expected_topics"], covered) if not ok],
            "must_not_claim_review": flags, "cites_data": "[Data:" in answer}


def staged_root(vectors: Path | None, temp: Path, model: str | None = None) -> Path:
    """`graphrag query --data` swaps tables but still reads vectors from settings.yaml's
    db_uri; a scratch root points both at the staged run. `model` swaps the query model
    (default_completion_model) for a comparison run. Keys stay in the environment."""
    text = (ROOT / "settings.yaml").read_text(encoding="utf-8")
    db_uri = (vectors.resolve() if vectors else ROOT / re.search(r"(?m)^\s*db_uri:\s*(\S+)", text)[1]).as_posix()
    text = re.sub(r"(?m)^(\s*db_uri:).*$", lambda m: f"{m[1]} {db_uri}", text)
    if model:
        text, count = re.subn(r"(?m)^(  default_completion_model:\n(?:    .*\n)*?    model:)[^\n]*",
                              lambda m: f"{m[1]} {model}", text)
        if count != 1:
            raise ValueError("default_completion_model.model not found in settings.yaml")
    text = text.replace('"prompts/', '"' + (ROOT / "prompts").as_posix() + "/")
    (temp / "settings.yaml").write_text(text, encoding="utf-8")
    return temp


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=ROOT / "evals/regulations/graph_questions.jsonl")
    parser.add_argument("--data", type=Path, required=True, help="GraphRAG output dir (output/ or output_runs/...)")
    parser.add_argument("--vectors", type=Path, help="LanceDB dir of a staged run (default: settings.yaml db_uri)")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", help="query model id to compare (default: settings.yaml default_completion_model)")
    parser.add_argument("--with-model", action="store_true", help="opt in to paid graphrag query calls")
    args = parser.parse_args()
    cases = [json.loads(line) for line in args.cases.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not args.with_model:
        print(json.dumps({"plan": "graphrag query --method local", "data": str(args.data), "questions": len(cases)}))
        return
    load_dotenv(ROOT / ".env")
    temp = tempfile.TemporaryDirectory()
    root = staged_root(args.vectors, Path(temp.name), args.model) if args.vectors or args.model else ROOT
    adapter = MicrosoftGraphRAGAdapter(root, args.data.resolve(), True)
    results = []
    for case in cases:
        started = time.monotonic()
        answer, error = adapter.query(case["input"])
        results.append({"id": case["id"], "question": case["input"], "error": error, "answer": answer,
                        "expected_topics": case["expected_topics"], "must_not_claim": case.get("must_not_claim", []),
                        "seconds": round(time.monotonic() - started, 1), **score(case, answer)})
        print(case["id"], error or f"{results[-1]['topics_covered']}/{results[-1]['topics_total']}", flush=True)
    summary = {"data": str(args.data), "model": args.model or "settings.yaml", "answered": sum(1 for r in results if not r["error"]),
               "topics_covered": sum(r["topics_covered"] for r in results),
               "topics_total": sum(r["topics_total"] for r in results),
               "must_not_claim_review": sum(1 for r in results if r["must_not_claim_review"])}
    args.output.write_text(json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
