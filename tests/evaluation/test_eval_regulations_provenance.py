"""The eval fingerprint tracks the actual relocated retrieval modules."""

from pathlib import Path

from app.core.settings import AppSettings
from scripts.eval_regulations import (
    RETRIEVAL_CODE_FILES,
    RETRIEVAL_CODE_HASH_VERSION,
    _retrieval_code_fingerprint,
    evaluate,
)


ROOT = Path(__file__).resolve().parents[2]


def test_retrieval_fingerprint_changes_for_each_listed_file(tmp_path):
    for name in RETRIEVAL_CODE_FILES:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"baseline")
    baseline = _retrieval_code_fingerprint(tmp_path)
    for name in RETRIEVAL_CODE_FILES:
        path = tmp_path / name
        path.write_bytes(b"changed")
        assert _retrieval_code_fingerprint(tmp_path) != baseline
        path.write_bytes(b"baseline")
    assert _retrieval_code_fingerprint(tmp_path) == baseline


def test_eval_reports_versioned_retrieval_fingerprint():
    report = evaluate(ROOT / "evals/regulations/sample.jsonl",
                      AppSettings(root=ROOT, input_dir=ROOT / "input", graph_enabled=False,
                                  embedding_hybrid_enabled=False))
    assert report["retrieval_code_hash_version"] == RETRIEVAL_CODE_HASH_VERSION
    assert report["retrieval_code_files"] == list(RETRIEVAL_CODE_FILES)
    assert report["retrieval_code_sha256"] == _retrieval_code_fingerprint(ROOT)
