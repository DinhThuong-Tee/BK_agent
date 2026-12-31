"""One-time conversion of legacy filename labels to source/section references.

Uses the frozen Prompt A snapshot as evidence. Ambiguous cases are reported,
never assigned to an arbitrary section.
"""

import json
from pathlib import Path
import re
import subprocess

from scripts.migrate_corpus_b import ROOT, SOURCE_BY_STEM

SNAPSHOT = "0185666"


def old_registry():
    raw = subprocess.check_output(["git", "show", f"{SNAPSHOT}:data/source_registry.json"], cwd=ROOT)
    return json.loads(raw.decode("utf-8"))


def source_id(old_id, registry):
    if re.fullmatch(r"S0[0-6]\d", old_id) and int(old_id[1:]) <= 60:
        return old_id
    stem = Path(registry[old_id]["file"]).stem
    return "qd5445-2025" if stem.startswith("qd5445_") else SOURCE_BY_STEM[stem]


def old_sections(path: Path, registry):
    text = subprocess.check_output(["git", "show", f"{SNAPSHOT}:input/{path.name}"], cwd=ROOT).decode("utf-8")
    headings = list(re.finditer(r"(?m)^##\s+(.+)$", text))
    result = []
    for i, match in enumerate(headings):
        block = text[match.end():headings[i + 1].start() if i + 1 < len(headings) else len(text)]
        ids = re.findall(r"Nguồn:\s*(S\d+)", block)
        if ids:
            result.append({"source_id": source_id(ids[0], registry), "section": match[1].strip()})
    return result


def convert():
    registry = old_registry()
    report = []
    total, mapped = 0, 0
    for path in sorted((ROOT / "evals/regulations").glob("*.jsonl")):
        output = []
        for line in path.read_text(encoding="utf-8").splitlines():
            case = json.loads(line)
            field = "acceptable_sources" if field_exists(case, "acceptable_sources") else "expected_sources"
            refs = []
            unmapped = []
            for old_name in case.get(field, []):
                total += 1
                candidates = old_sections(ROOT / "input" / old_name, registry)
                expected = [v.casefold() for v in case.get("expected_sections", [])]
                matched = [v for v in candidates if any(term in v["section"].casefold() for term in expected)]
                choices = matched or (candidates if len(candidates) == 1 else [])
                if not choices:
                    unmapped.append(old_name)
                    report.append({"case": case["id"], "file": old_name,
                                   "reason": "No unique section matching expected_sections",
                                   "candidates": candidates})
                    continue
                for value in choices:
                    if value not in refs:
                        refs.append(value)
                mapped += 1
            case[field] = refs
            if unmapped:
                case["unmapped_expected_sources"] = unmapped
            output.append(json.dumps(case, ensure_ascii=False))
        path.write_text("\n".join(output) + "\n", encoding="utf-8")
    dest = ROOT / "reports/corpus_eval_migration.json"
    dest.write_text(json.dumps({"snapshot": SNAPSHOT, "labels_total": total,
                                "labels_mapped": mapped, "unmapped": report},
                               ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Mapped {mapped}/{total} labels; unresolved {len(report)}; report {dest}")


def field_exists(case, name):
    return name in case


if __name__ == "__main__":
    convert()
