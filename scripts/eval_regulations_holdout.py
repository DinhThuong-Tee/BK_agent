"""Fail-closed, retrieval-only paired BM25/A3 evaluation of an explicit JSONL file.

No answer model is called. Supply --cases and --output explicitly; this module
does not open any benchmark on import. A3 fallback invalidates the entire run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.skill_runtime.student_qa.regulations.embedding_index import INDEX_VERSION, load_index
from app.skill_runtime.student_qa.regulations.embedding_model import MODEL_REVISION, MODEL_SHA256
from app.skill_runtime.student_qa.regulations.hybrid_retrieval import HybridRegulationRetriever
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
from app.core.paths import PROGRAM as ROOT
from app.core.settings import AppSettings
from app.skill_runtime.student_qa.regulations.context_selection import RegulationSelection, select_regulation_passages
from scripts.eval_regulations import load_cases
from scripts.eval_regulations_context import score_selection


TOP_K = 6
RRF_K = 60
DEFAULT_REGISTRY_DIR = ROOT / ".cache" / "embeddings" / "holdout_run_registry"
DEFAULT_MANIFEST_PATH = ROOT / "evals" / "regulations" / "corpus_manifest.json"
LOCKED_CONFIG = {
    "graph_enabled": False,
    "bm25_hybrid_enabled": False,
    "a3_hybrid_enabled": True,
    "a3_context_variant": "a3",
    "top_k": TOP_K,
    "rrf_k": RRF_K,
    "embedding_index_version": INDEX_VERSION,
    "embedding_model_revision": MODEL_REVISION,
    "embedding_model_sha256": MODEL_SHA256,
    "answer_model_calls": 0,
}


class HoldoutGateError(RuntimeError):
    """A comparison would not measure the requested BM25/A3 pair."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _index_sha_for_case(path: Path, case_id: str) -> str:
    try:
        return _sha256(path)
    except OSError as exc:
        raise HoldoutGateError(f"{case_id}: index_missing_or_unreadable: {exc}") from exc


def _corpus_version(corpus_dir: Path) -> dict:
    paths = sorted(corpus_dir.glob("*.md"))
    if not paths:
        raise HoldoutGateError("preflight: corpus has no Markdown files")
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode("utf-8") + b"\0")
        digest.update(bytes.fromhex(_sha256(path)))
    return {"sha256": digest.hexdigest(), "file_count": len(paths)}


def _validate_manifest(manifest_path: Path, corpus_dir: Path, case_id: str) -> dict:
    """Check every declared corpus file before loading the embedding index."""
    if not manifest_path.is_file():
        raise HoldoutGateError(f"{case_id}: manifest_missing: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HoldoutGateError(f"{case_id}: manifest_invalid: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get("schema_version") != 1:
        raise HoldoutGateError(f"{case_id}: manifest_invalid: schema_version")
    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        raise HoldoutGateError(f"{case_id}: manifest_invalid: files")
    try:
        names = [entry["name"] for entry in entries]
        hashes = [entry["sha256"] for entry in entries]
        valid = (names == sorted(set(names)) and
                 all(isinstance(name, str) and Path(name).name == name and name.endswith(".md")
                     for name in names) and
                 all(isinstance(value, str) and len(value) == 64 and
                     len(bytes.fromhex(value)) == 32 for value in hashes) and
                 isinstance(manifest["corpus_version"], str) and
                 isinstance(manifest["reason"], str) and
                 isinstance(manifest["aggregate_sha256"], str))
    except (KeyError, TypeError, ValueError):
        valid = False
    if not valid:
        raise HoldoutGateError(f"{case_id}: manifest_invalid: entries")
    actual = {path.name: path for path in corpus_dir.glob("*.md")}
    declared = set(names)
    if declared - actual.keys():
        raise HoldoutGateError(f"{case_id}: corpus_file_missing: {min(declared - actual.keys())}")
    if actual.keys() - declared:
        raise HoldoutGateError(f"{case_id}: corpus_file_extra: {min(actual.keys() - declared)}")
    for name, expected in zip(names, hashes):
        if _sha256(actual[name]) != expected:
            raise HoldoutGateError(f"{case_id}: corpus_hash_mismatch: {name}")
    version = _corpus_version(corpus_dir)
    if version["sha256"] != manifest["aggregate_sha256"]:
        raise HoldoutGateError(f"{case_id}: corpus_aggregate_mismatch")
    return {"sha256": _sha256(manifest_path), "corpus_version": version}


def _rerun_path(output: Path) -> Path:
    number = 1
    while True:
        candidate = output.with_name(f"{output.stem}.rerun-{number}{output.suffix}")
        if not candidate.exists():
            return candidate
        number += 1


def _passages(items) -> list[dict]:
    return [{"id": item.passage.id, "source": item.passage.source,
             "section": item.passage.section, "score": item.score,
             "score_kind": item.score_kind} for item in items]


def _gate_selection(case_id: str, selected: RegulationSelection) -> None:
    if selected.variant != "a3" or selected.fallback_reason is not None:
        raise HoldoutGateError(f"{case_id}: a3_fallback: {selected.fallback_reason or selected.variant}")
    if len(selected.context) != TOP_K or len(selected.citations) != TOP_K:
        raise HoldoutGateError(f"{case_id}: a3_count: expected {TOP_K} context/citations")
    if any(item.score_kind != "rrf" for item in (*selected.context, *selected.citations)):
        raise HoldoutGateError(f"{case_id}: score_kind_not_rrf")
    context_ids = {item.passage.id for item in selected.context}
    citation_ids = {item.passage.id for item in selected.citations}
    if not citation_ids <= context_ids:
        raise HoldoutGateError(f"{case_id}: citation_outside_context")
    if [item.passage.id for item in selected.citations] != [item.passage.id for item in selected.context]:
        raise HoldoutGateError(f"{case_id}: a3_order_mismatch")


def evaluate(cases_path: Path, output: Path, *, corpus_dir: Path, index_path: Path,
             model_dir: Path, rerun: bool = False,
             registry_dir: Path = DEFAULT_REGISTRY_DIR,
             manifest_path: Path = DEFAULT_MANIFEST_PATH) -> Path:
    """Write a report only after every case passes the provenance gates."""
    cases_path, output = Path(cases_path), Path(output)
    corpus_dir, index_path, model_dir = Path(corpus_dir), Path(index_path), Path(model_dir)
    if output.resolve() == cases_path.resolve():
        raise HoldoutGateError("preflight: output must differ from cases")
    cases = load_cases(cases_path)
    first_id = cases[0]["id"]
    checked_manifest = _validate_manifest(Path(manifest_path), corpus_dir, first_id)
    corpus_version = checked_manifest["corpus_version"]
    if not index_path.is_file():
        raise HoldoutGateError(f"{first_id}: index_missing: {index_path}")
    initial_index_hash = _index_sha_for_case(index_path, first_id)
    signature_data = {"cases_sha256": _sha256(cases_path),
                      "corpus_version": corpus_version, "index_sha256": initial_index_hash,
                      "manifest_sha256": checked_manifest["sha256"],
                      "locked_config": LOCKED_CONFIG}
    signature = hashlib.sha256(json.dumps(signature_data, sort_keys=True).encode()).hexdigest()
    registry = Path(registry_dir) / f"{signature}.json"
    if registry.exists():
        registered = json.loads(registry.read_text(encoding="utf-8"))
        if Path(registered["first_result"]).resolve() != output.resolve():
            raise HoldoutGateError("preflight: configuration already measured at another output path")
        if not rerun:
            raise HoldoutGateError("preflight: result exists for this configuration; pass --rerun explicitly")
    if output.exists():
        previous = json.loads(output.read_text(encoding="utf-8"))
        if previous.get("run_signature") != signature:
            raise HoldoutGateError("preflight: output exists for another configuration; choose a new path")
        if not rerun:
            raise HoldoutGateError("preflight: result exists for this configuration; pass --rerun explicitly")
        destination = _rerun_path(output)
    else:
        if rerun or registry.exists():
            raise HoldoutGateError("preflight: --rerun requires the existing matching first result")
        destination = output

    bm25 = LinearGraphRetriever(corpus_dir)
    try:
        load_index(index_path, bm25.passages)
    except Exception as exc:
        raise HoldoutGateError(f"{first_id}: index_invalid: {type(exc).__name__}: {exc}") from exc
    hybrid = HybridRegulationRetriever(bm25, index_path, enabled=True,
                                       rrf_k=RRF_K, model_dir=model_dir)
    rows = []
    for case in cases:
        case_id = case["id"]
        if _index_sha_for_case(index_path, case_id) != initial_index_hash:
            raise HoldoutGateError(f"{case_id}: index_changed_mid_run")
        if _corpus_version(corpus_dir) != corpus_version:
            raise HoldoutGateError(f"{case_id}: corpus_changed_mid_run")
        if _sha256(Path(manifest_path)) != checked_manifest["sha256"]:
            raise HoldoutGateError(f"{case_id}: manifest_changed_mid_run")
        question = case["question"]
        lexical = bm25.search(question, TOP_K)
        baseline = RegulationSelection(lexical, lexical, "off")
        selected = select_regulation_passages(
            question, hybrid, bm25, TOP_K, variant="a3", hybrid_enabled=True)
        if _index_sha_for_case(index_path, case_id) != initial_index_hash:
            raise HoldoutGateError(f"{case_id}: index_changed_mid_run")
        _gate_selection(case_id, selected)
        rows.append({
            "id": case_id, "category": case["category"],
            "bm25": {"requested_variant": "bm25", "actual_variant": "bm25",
                     "index_sha256": initial_index_hash, "context": _passages(baseline.context),
                     "citations": _passages(baseline.citations),
                     "scores": score_selection(case, baseline)},
            "a3": {"requested_variant": "a3", "actual_variant": "a3",
                   "fallback_reason": None, "index_sha256": initial_index_hash,
                   "context": _passages(selected.context), "citations": _passages(selected.citations),
                   "scores": score_selection(case, selected)},
        })
    if _index_sha_for_case(index_path, cases[-1]["id"]) != initial_index_hash:
        raise HoldoutGateError(f"{cases[-1]['id']}: index_changed_mid_run")
    if _corpus_version(corpus_dir) != corpus_version:
        raise HoldoutGateError(f"{cases[-1]['id']}: corpus_changed_mid_run")
    if _sha256(Path(manifest_path)) != checked_manifest["sha256"]:
        raise HoldoutGateError(f"{cases[-1]['id']}: manifest_changed_mid_run")
    report = {"schema_version": 1, "run_kind": "rerun" if rerun else "first_run",
              "run_label": "lần chạy lại" if rerun else "lần chạy đầu",
              "run_signature": signature, "metadata": signature_data,
              "case_count": len(rows), "cases": rows}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    if not registry.exists():
        registry.parent.mkdir(parents=True, exist_ok=True)
        with registry.open("x", encoding="utf-8") as stream:
            json.dump({"run_signature": signature, "first_result": str(output.resolve())}, stream)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rerun", action="store_true")
    args = parser.parse_args()
    config = AppSettings()
    destination = evaluate(args.cases, args.output, corpus_dir=config.input_dir,
                           index_path=config.embedding_index_path,
                           model_dir=config.embedding_model_dir, rerun=args.rerun)
    print(json.dumps({"output": str(destination), "run_kind": "rerun" if args.rerun else "first_run"}))


if __name__ == "__main__":
    main()
