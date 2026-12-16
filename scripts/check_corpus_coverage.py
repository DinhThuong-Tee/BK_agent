"""Offline corpus completeness gate. No indexing or model calls."""

from collections import Counter
import json
from pathlib import Path
import re
import sys

import tiktoken
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
from scripts.source_refs import hit, reference

ROOT = Path(__file__).resolve().parents[1]


REPORT = ROOT / "reports/corpus_gate.json"


def check(input_dir: Path | None = None, report_path: Path | None = REPORT) -> dict:
    """Gate the corpus in input_dir (default input/; pass data/input_prepared to gate a dry rebuild).
    The report goes to report_path (None: not written), so tests never overwrite the committed report."""
    input_dir = Path(input_dir or ROOT / "input")
    requirements = yaml.safe_load((ROOT / "config/corpus_requirements.yaml").read_text(encoding="utf-8"))["requirements"]
    questions = [json.loads(line) for line in (ROOT / "evals/corpus_questions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    paths = sorted(input_dir.glob("*.md"))
    texts = {path.name: path.read_text(encoding="utf-8") for path in paths}
    all_text = "\n".join(texts.values())
    source_ids = set(re.findall(r"Nguồn:\s*([A-Za-z0-9-]+)\s*;", all_text))
    errors = []
    pending = [item["id"] for item in requirements if item["priority"] in {"P0", "P1"} and item["status"] == "todo"]
    if pending:
        errors.append({"check": "priority_requirements", "count": len(pending), "items": pending})
    absent = [item["id"] for item in requirements if item["status"] == "imported" and item.get("source_id") not in source_ids]
    if absent:
        errors.append({"check": "imported_source_ids", "count": len(absent), "items": absent})
    missing_reason = [item["id"] for item in requirements if item["status"] in {"blocked", "not_applicable"} and not item.get("reason")]
    if missing_reason:
        errors.append({"check": "requirement_reason", "count": len(missing_reason), "items": missing_reason})
    retriever = LinearGraphRetriever(input_dir)
    misses, unchecked = [], []
    for question in questions:
        expected = question["expected"]
        if not expected:
            if not question.get("gap"):
                misses.append(question["id"] + ": missing gap")
            else:  # no expected label, so retrieval is not measured; listed so the gap is not forgotten
                unchecked.append(question["id"])
            continue
        found = [reference(item.passage.source, item.passage.section, item.passage.text)
                 for item in retriever.search(question["question"], 5)]
        if not any(hit(label, actual) for label in expected for actual in found):
            misses.append(question["id"])
    if misses:
        errors.append({"check": "retrieval_top5", "count": len(misses), "items": misses})
    encode = tiktoken.get_encoding("o200k_base").encode
    oversized = [name for name, content in texts.items() if len(encode(content)) > 640]
    if oversized:
        errors.append({"check": "token_budget", "count": len(oversized), "items": oversized})
    no_applies, broken_starts, hard_wraps = [], [], []
    for name, content in texts.items():
        if "DA_DOI_CHIEU" not in content:
            continue
        sections = re.split(r"(?m)^## ", content)[1:]
        for section in sections:
            heading = section.splitlines()[0]
            if "DA_DOI_CHIEU" not in section:
                continue
            if "> Áp dụng:" not in section:
                no_applies.append(f"{name}: {heading}")
            match = re.search(r"> Nguồn:[^\n]+\n\n([^\n]+)", section)
            if match and match[1][0].islower() and not re.match(r"^[a-zđ][.)]\s", match[1], re.I):
                broken_starts.append(f"{name}: {heading}: {match[1][:30]}")
            body = match[1] + section[match.end():] if match else ""
            if re.search(r"(?m)^[^#>|\n\-+\d][^\n.!?:;|]{35,}\n(?=[a-zà-ỹ][^\n]{20,})", body):
                hard_wraps.append(f"{name}: {heading}")
    for check_name, values in (("missing_applies_to", no_applies), ("broken_starts", broken_starts), ("hard_pdf_wraps", hard_wraps)):
        if values:
            errors.append({"check": check_name, "count": len(values), "items": values})
    result = {"passed": not errors, "requirements": dict(Counter(item["status"] for item in requirements)),
              "priorities": dict(Counter(item["priority"] for item in requirements)),
              "questions": len(questions), "files": len(paths), "indexed_source_ids": len(source_ids),
              "unchecked_gap_questions": unchecked, "errors": errors}
    if report_path is not None:
        Path(report_path).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="gate another folder (e.g. data/input_prepared); the report is not saved")
    args = parser.parse_args()
    report = check(args.input, None) if args.input else check()
    print(json.dumps({key: value for key, value in report.items() if key != "errors"}, ensure_ascii=False, indent=2))
    for error in report["errors"]:
        print(f"{error['check']}: {error['count']}")
    sys.exit(0 if report["passed"] else 1)
