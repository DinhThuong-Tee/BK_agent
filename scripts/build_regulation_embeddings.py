"""Explicitly build the ignored local regulation index; never download a model."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.skill_runtime.student_qa.regulations.embedding_index import DEFAULT_INDEX_PATH, build_index
from app.skill_runtime.student_qa.regulations.embedding_model import DEFAULT_MODEL_DIR, LocalE5Embedding
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
from app.core.settings import AppSettings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX_PATH)
    args = parser.parse_args()
    passages = LinearGraphRetriever(AppSettings().input_dir).passages
    started = time.perf_counter()
    result = build_index(args.index, passages, LocalE5Embedding(args.model_dir))
    print(json.dumps({"passages": result.count, "reused": result.reused,
                      "encoded": result.encoded, "changed": result.changed,
                      "elapsed_seconds": round(time.perf_counter() - started, 2)}))


if __name__ == "__main__":
    main()
