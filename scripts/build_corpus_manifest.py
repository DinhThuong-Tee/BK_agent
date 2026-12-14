"""Pin the exact offline corpus used by regulation holdout evaluations."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    paths = sorted((ROOT / "input").glob("*.md"))
    aggregate = hashlib.sha256()
    entries = []
    for path in paths:
        raw = hashlib.sha256(path.read_bytes()).digest()
        aggregate.update(path.name.encode("utf-8") + b"\0" + raw)
        entries.append({"name": path.name, "sha256": raw.hex()})
    report = {"schema_version": 1, "corpus_version": "hust-source-isolated-v4-2026-11-14",
              "reason": "Prompt B: stable source IDs, source-isolated chunks and section context",
              "aggregate_algorithm": "sha256(sorted(filename_utf8 + NUL + raw_file_sha256_digest))",
              "aggregate_sha256": aggregate.hexdigest(), "files": entries}
    (ROOT / "evals/regulations/corpus_manifest.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Pinned {len(entries)} corpus files: {aggregate.hexdigest()}")


if __name__ == "__main__":
    main()
