"""One signed, fail-closed BM25/A3 holdout run; never runs on import.

Preflight all cases before the first answer-model call. A partial run stays
invalid and cannot be resumed or silently counted as a completed comparison.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import secrets
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.contracts.regulations import RegulationSearchInput
from app.schemas import RetrievalMode
from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.paths import PROGRAM as ROOT
from app.core.settings import AppSettings
from app.skill_runtime.student_qa.regulations.context_selection import RegulationSelection
from scripts import eval_regulations as evaluator
from scripts import eval_regulations_holdout as gate
from scripts.eval_regulations import evaluate_case, load_cases
from scripts.eval_regulations_context import score_selection


CASE_COUNT = 16
MAX_CALLS = 32
MAX_COST_USD = 0.20
REQUEST_RESERVE_USD = 0.015
INPUT_PRICE = 0.44
OUTPUT_PRICE = 1.32
DEFAULT_CRITERIA = ROOT / "evals" / "regulations" / "holdout_decision_criteria.md"
DEFAULT_REGISTRY = ROOT / ".cache" / "embeddings" / "holdout_pair_registry"
DEFAULT_TIMEOUT_SECONDS = 45.0
DEFAULT_MAX_TOKENS = 1600


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _hash(path: Path, case_id: str, label: str) -> str:
    try:
        return gate._sha256(path)
    except OSError as exc:
        raise gate.HoldoutGateError(f"{case_id}: {label}_missing_or_unreadable") from exc


def _unchanged(paths: dict[str, Path], hashes: dict[str, str], case_id: str) -> None:
    for label, path in paths.items():
        if _hash(path, case_id, label) != hashes[label]:
            raise gate.HoldoutGateError(f"{case_id}: {label}_changed_mid_run")


def _model_answer(service, case: dict, result, *, max_tokens: int = DEFAULT_MAX_TOKENS) -> dict:
    """Run the existing service and rule checker against a frozen search result."""
    linear_case = dict(case, mode="linear")
    original_client = evaluator.OpenAI
    sent_max_tokens = []

    def client_factory(*args, **kwargs):
        client = original_client(*args, **kwargs)

        def create(*call_args, **call_kwargs):
            call_kwargs["max_tokens"] = max_tokens
            sent_max_tokens.append(call_kwargs["max_tokens"])
            return client.chat.completions.create(*call_args, **call_kwargs)

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    with patch.object(evaluator, "OpenAI", client_factory), \
         patch.object(service.regulations_tool, "search", return_value=result):
        row = evaluate_case(service, linear_case, with_model=True,
                            input_price_per_million=INPUT_PRICE,
                            output_price_per_million=OUTPUT_PRICE)
    diagnostics = row.setdefault("model_diagnostics", {})
    if len(sent_max_tokens) != 1:
        raise gate.HoldoutGateError(f"{case['id']}: answer_model_call_count_mismatch")
    diagnostics.setdefault("request_parameters", {})["max_tokens"] = sent_max_tokens[0]
    diagnostics["sdk_max_tokens"] = sent_max_tokens[0]
    return row


def _context(selection: RegulationSelection) -> str:
    return "\n\n".join(
        f"[Nguồn: {item.passage.source} | {item.passage.section}]\n{item.passage.text}"
        for item in selection.context
    )


def _verify_live_result(case_id: str, variant: str, result, selection: RegulationSelection) -> None:
    expected = [(item.passage.id, item.passage.source, item.passage.section, item.score,
                 "hybrid" if item.score_kind == "rrf" else "linear")
                for item in selection.citations]
    actual = [(item.id, item.source, item.section, item.score, item.retriever)
              for item in result.citations]
    if result.context != _context(selection) or actual != expected:
        raise gate.HoldoutGateError(f"{case_id}: {variant}_live_selection_mismatch")
    if result.retrieval.selected_mode is not RetrievalMode.LINEAR:
        raise gate.HoldoutGateError(f"{case_id}: {variant}_not_linear")


def _metrics(case: dict, selection: RegulationSelection) -> dict:
    first_three = RegulationSelection(selection.context[:3], selection.citations[:3], selection.variant)
    return {"top3": score_selection(case, first_three),
            "top6": score_selection(case, selection)}


def _blind_outputs(cases: list[dict], state: dict, seed: str) -> tuple[dict, dict]:
    rng = random.Random(int(seed, 16))
    review, mapping = [], {}
    for case in cases:
        case_id = case["id"]
        first = "bm25" if rng.getrandbits(1) == 0 else "a3"
        second = "a3" if first == "bm25" else "bm25"
        mapping[case_id] = {"A": first, "B": second}
        answers = state["cases"][case_id]["answers"]
        review.append({"id": case_id, "question": case["question"],
                       "labels": {"category": case["category"],
                                  "acceptable_sources": case["acceptable_sources"],
                                  "expected_sections": case["expected_sections"],
                                  "expected_answer": case.get("expected_answer"),
                                  "required_points": case.get("required_points"),
                                  "unanswerable": case["unanswerable"]},
                       "answer_A": answers[first]["answer"],
                       "answer_B": answers[second]["answer"]})
    return {"run_signature": state["run_signature"], "cases": review}, {
        "run_signature": state["run_signature"], "seed": seed, "mapping": mapping}


def _summary(state: dict) -> dict:
    result = {}
    for name in ("bm25", "a3"):
        records = list(state["cases"].values())
        answerable = [record for record in records if not record["unanswerable"]]
        unanswerable = [record for record in records if record["unanswerable"]]

        def scores(group):
            return {top: {
                metric: sum(record["retrieval"][name]["metrics"][top]["citation"][metric] or 0
                            for record in group)
                for metric in ("source_hit", "section_hit")}
                for top in ("top3", "top6")}

        result[name] = {
            "answerable_count": len(answerable),
            "citation_hits": scores(answerable),
            "citation_hits_by_category": {
                category: scores([record for record in answerable
                                  if record["category"] == category])
                for category in sorted({record["category"] for record in answerable})},
            "rule_pass_reference_only": sum(
                not record["answers"][name].get("needs_human_review", True)
                for record in answerable),
            "unanswerable_count": len(unanswerable),
            "refused_unanswerable": sum(
                bool(record["answers"][name].get("refused_unanswerable"))
                for record in unanswerable),
            "input_tokens": sum(record["answers"][name].get("model_input_tokens") or 0
                                for record in records),
            "output_tokens": sum(record["answers"][name].get("model_output_tokens") or 0
                                 for record in records),
        }
    return result


@dataclass(frozen=True, slots=True)
class _TimedSettings(AppSettings):
    """Keep the answer-model timeout local to this signed evaluation."""

    evaluation_timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS

    @property
    def intent_timeout_seconds(self) -> float:
        return self.evaluation_timeout_seconds


def _retry_parent(path: Path, registry_dir: Path, metadata: dict) -> dict:
    """Accept only a registered, invalid attempt of the same comparison."""
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
        prior_signature = previous["run_signature"]
        prior_metadata = previous["metadata"]
        marker = json.loads((registry_dir / f"{prior_signature}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise gate.HoldoutGateError("preflight: retry-invalid report or marker missing/invalid") from exc
    if previous.get("status") != "invalid":
        raise gate.HoldoutGateError("preflight: retry-invalid requires an invalid report")
    if marker.get("run_signature") != prior_signature or Path(marker.get("first_result", "")).resolve() != path.resolve():
        raise gate.HoldoutGateError("preflight: retry-invalid marker does not match report")
    if not isinstance(prior_metadata, dict):
        raise gate.HoldoutGateError("preflight: retry-invalid metadata invalid")
    signed = hashlib.sha256(json.dumps(prior_metadata, sort_keys=True).encode()).hexdigest()
    if signed != prior_signature:
        raise gate.HoldoutGateError("preflight: retry-invalid report signature mismatch")
    # Only these per-attempt controls may change; all data and other settings stay locked.
    def comparison(data):
        result = dict(data)
        result.pop("runner_sha256", None)
        result.pop("retry_of", None)
        result.pop("attempt_nonce", None)
        locked = dict(result["locked_config"])
        for allowed in ("timeout_seconds", "advisory_max_tokens", "cost_cap_usd"):
            locked.pop(allowed, None)
        result["locked_config"] = locked
        return result
    try:
        if comparison(prior_metadata) != comparison(metadata):
            raise gate.HoldoutGateError("preflight: retry-invalid comparison changed")
    except (KeyError, TypeError, ValueError) as exc:
        raise gate.HoldoutGateError("preflight: retry-invalid metadata invalid") from exc
    return {"run_signature": prior_signature, "report": str(path.resolve())}


def run(cases_path: Path, output: Path, review_output: Path, mapping_output: Path,
        *, corpus_dir: Path, index_path: Path, model_dir: Path,
        manifest_path: Path = gate.DEFAULT_MANIFEST_PATH,
        criteria_path: Path = DEFAULT_CRITERIA,
        registry_dir: Path = DEFAULT_REGISTRY,
        model_caller=_model_answer, seed: str | None = None,
        retry_invalid: Path | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        cost_cap_usd: float = MAX_COST_USD) -> dict:
    """Preflight 16 paired selections, then make at most 32 model calls once."""
    cases_path, output, review_output, mapping_output = map(
        Path, (cases_path, output, review_output, mapping_output))
    corpus_dir, index_path, model_dir = map(Path, (corpus_dir, index_path, model_dir))
    manifest_path, criteria_path = Path(manifest_path), Path(criteria_path)
    if not 3 <= timeout_seconds <= 300:
        raise gate.HoldoutGateError("preflight: timeout_seconds must be between 3 and 300")
    if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or max_tokens < 1:
        raise gate.HoldoutGateError("preflight: max_tokens must be a positive integer")
    if not math.isfinite(cost_cap_usd) or cost_cap_usd <= 0:
        raise gate.HoldoutGateError("preflight: cost_cap_usd must be positive and finite")
    destinations = (output, review_output, mapping_output)
    if len({path.resolve() for path in (*destinations, cases_path)}) != 4:
        raise gate.HoldoutGateError("preflight: input and output paths must differ")
    if any(path.exists() for path in destinations):
        raise gate.HoldoutGateError("preflight: output already exists; no rerun")
    cases = load_cases(cases_path)
    if len(cases) != CASE_COUNT:
        raise gate.HoldoutGateError(f"preflight: expected {CASE_COUNT} cases, got {len(cases)}")
    first_id = cases[0]["id"]
    checked = gate._validate_manifest(manifest_path, corpus_dir, first_id)
    paths = {"cases": cases_path, "manifest": manifest_path,
             "criteria": criteria_path, "index": index_path}
    hashes = {name: _hash(path, first_id, name) for name, path in paths.items()}
    if hashes["manifest"] != checked["sha256"]:
        raise gate.HoldoutGateError(f"{first_id}: manifest_changed_mid_run")
    bm25 = gate.LinearGraphRetriever(corpus_dir)
    try:
        gate.load_index(index_path, bm25.passages)
    except Exception as exc:
        raise gate.HoldoutGateError(f"{first_id}: index_invalid: {type(exc).__name__}") from exc
    hybrid = gate.HybridRegulationRetriever(bm25, index_path, enabled=True,
                                           rrf_k=gate.RRF_K, model_dir=model_dir)
    selections = {}
    for case in cases:
        case_id = case["id"]
        _unchanged(paths, hashes, case_id)
        if gate._corpus_version(corpus_dir) != checked["corpus_version"]:
            raise gate.HoldoutGateError(f"{case_id}: corpus_changed_mid_run")
        lexical = bm25.search(case["question"], gate.TOP_K)
        baseline = RegulationSelection(lexical, lexical, "off")
        selected = gate.select_regulation_passages(
            case["question"], hybrid, bm25, gate.TOP_K, variant="a3", hybrid_enabled=True)
        _unchanged(paths, hashes, case_id)
        gate._gate_selection(case_id, selected)
        selections[case_id] = {"bm25": baseline, "a3": selected}
    if gate._corpus_version(corpus_dir) != checked["corpus_version"]:
        raise gate.HoldoutGateError(f"{cases[-1]['id']}: corpus_changed_mid_run")

    config = _TimedSettings(graph_enabled=False, linear_top_k=6,
                            evaluation_timeout_seconds=float(timeout_seconds))
    if model_caller is _model_answer and not config.deepseek_api_key:
        raise gate.HoldoutGateError("preflight: answer-model key missing")
    services = {
        "bm25": StudentAdvisoryService(replace(
            config, embedding_hybrid_enabled=False, regulations_context_variant="off")),
        "a3": StudentAdvisoryService(replace(
            config, embedding_hybrid_enabled=True, regulations_context_variant="a3")),
    }
    locked = {"case_count": CASE_COUNT, "model_calls_max": MAX_CALLS,
              "cost_cap_usd": float(cost_cap_usd), "reserve_per_call_usd": REQUEST_RESERVE_USD,
              "prices_per_million_usd": {"input": INPUT_PRICE, "output": OUTPUT_PRICE},
              "graph_enabled": False, "forced_mode": "linear", "top_k": gate.TOP_K,
              "rrf_k": gate.RRF_K, "sdk_retries": 0, "model": config.advisory_model,
              "endpoint": config.deepseek_base_url,
              "timeout_seconds": float(timeout_seconds),
              "disable_thinking": config.intent_disable_thinking,
              "advisory_max_tokens": max_tokens,
              "regulations_tool_enabled": True,
              "retrieval_config": gate.LOCKED_CONFIG}
    signature_data = {"cases_sha256": hashes["cases"],
                      "manifest_sha256": hashes["manifest"],
                      "criteria_sha256": hashes["criteria"],
                      "index_sha256": hashes["index"],
                      "corpus_version": checked["corpus_version"],
                      "runner_sha256": gate._sha256(Path(__file__)),
                      "scorer_sha256": gate._sha256(ROOT / "scripts" / "eval_regulations.py"),
                      "service_sha256": gate._sha256(ROOT / "app" / "skill_runtime" / "student_qa" / "service.py"),
                      "locked_config": locked}
    parent = _retry_parent(Path(retry_invalid), Path(registry_dir), signature_data) if retry_invalid else None
    if parent:
        signature_data["retry_of"] = parent["run_signature"]
        signature_data["attempt_nonce"] = secrets.token_hex(16)
    signature = hashlib.sha256(json.dumps(signature_data, sort_keys=True).encode()).hexdigest()
    registry = Path(registry_dir) / f"{signature}.json"
    if registry.exists():
        raise gate.HoldoutGateError("preflight: configuration already run; no rerun")
    seed = seed or secrets.token_hex(16)
    if len(seed) != 32 or any(char not in "0123456789abcdef" for char in seed):
        raise gate.HoldoutGateError("preflight: invalid blinding seed")
    state = {"schema_version": 1, "status": "invalid", "reason": "incomplete",
             "run_signature": signature, "metadata": signature_data,
             "run_kind": "retry_invalid" if parent else "first_run",
             "retry_of": parent,
             "blinding_seed": seed, "calls_made": 0, "spent_or_reserved_usd": 0.0,
             "actual_reported_cost_usd": 0.0, "cases": {}}
    registry.parent.mkdir(parents=True, exist_ok=True)
    with registry.open("x", encoding="utf-8") as stream:
        json.dump({"run_signature": signature, "first_result": str(output.resolve()),
                   "retry_of": parent["run_signature"] if parent else None}, stream)
    _save(output, state)
    try:
        for case in cases:
            case_id = case["id"]
            state["cases"][case_id] = {"category": case["category"],
                "unanswerable": case["unanswerable"], "answers": {},
                "retrieval": {name: {"actual_variant": name, "fallback_reason": None,
                                     "context": gate._passages(selection.context),
                                     "citations": gate._passages(selection.citations),
                                     "metrics": _metrics(case, selection)}
                              for name, selection in selections[case_id].items()}}
            for name in ("bm25", "a3"):
                state["reason"] = f"{case_id}: {name}_incomplete"
                if state["calls_made"] >= MAX_CALLS:
                    raise gate.HoldoutGateError(f"{case_id}: model_call_limit")
                if state["spent_or_reserved_usd"] + REQUEST_RESERVE_USD > cost_cap_usd:
                    raise gate.HoldoutGateError(f"{case_id}: budget_reserve_exceeded")
                _unchanged(paths, hashes, case_id)
                if gate._corpus_version(corpus_dir) != checked["corpus_version"]:
                    raise gate.HoldoutGateError(f"{case_id}: corpus_changed_mid_run")
                service = services[name]
                result = service.regulations_tool.search(RegulationSearchInput(
                    query=case["question"], mode=RetrievalMode.LINEAR))
                _verify_live_result(case_id, name, result, selections[case_id][name])
                _unchanged(paths, hashes, case_id)
                state["calls_made"] += 1
                _save(output, state)
                row = (model_caller(service, case, result, max_tokens=max_tokens)
                       if model_caller is _model_answer else model_caller(service, case, result))
                if not isinstance(row, dict):
                    raise gate.HoldoutGateError(f"{case_id}: {name}_invalid_model_result")
                diagnostics = row.get("model_diagnostics") or {}
                parameters = diagnostics.get("request_parameters") or {}
                row["actual_max_tokens"] = diagnostics.get("sdk_max_tokens", parameters.get("max_tokens"))
                row["reasoning_tokens"] = diagnostics.get("reasoning_tokens")
                state["cases"][case_id]["answers"][name] = row
                charged = row.get("model_cost_usd")
                state["spent_or_reserved_usd"] += charged if charged is not None else REQUEST_RESERVE_USD
                if charged is not None:
                    state["actual_reported_cost_usd"] += charged
                _save(output, state)
                if (parameters and row["actual_max_tokens"] != max_tokens) or (
                    model_caller is _model_answer and row["actual_max_tokens"] != max_tokens
                ):
                    raise gate.HoldoutGateError(f"{case_id}: {name}_max_tokens_mismatch")
                if diagnostics.get("finish_reason") == "length":
                    raise gate.HoldoutGateError(
                        f"{case_id}: {name}_finish_reason=length reasoning_tokens={row['reasoning_tokens']}")
                _unchanged(paths, hashes, case_id)
                if gate._corpus_version(corpus_dir) != checked["corpus_version"]:
                    raise gate.HoldoutGateError(f"{case_id}: corpus_changed_mid_run")
                if charged is None:
                    raise gate.HoldoutGateError(f"{case_id}: {name}_usage_missing")
                if state["spent_or_reserved_usd"] > cost_cap_usd:
                    raise gate.HoldoutGateError(f"{case_id}: budget_cap_exceeded")
                if not row.get("model_success") or row.get("model_response_empty") or not row.get("answer"):
                    raise gate.HoldoutGateError(f"{case_id}: {name}_empty_or_failed")
        if state["calls_made"] != MAX_CALLS:
            raise gate.HoldoutGateError("final: incomplete_model_pairs")
        review, mapping = _blind_outputs(cases, state, seed)
        for path, data in ((review_output, review), (mapping_output, mapping)):
            with path.open("x", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
        state["status"], state["reason"] = "complete", None
        state["summary"] = _summary(state)
        state["automatic_scoring_note"] = "Bộ chấm tự động chỉ là tham khảo phụ; đọc tay ẩn nhãn quyết định trường hợp thua rõ ràng."
        _save(output, state)
    except BaseException as exc:
        state["status"] = "invalid"
        state["reason"] = f"{type(exc).__name__}: {str(exc) if isinstance(exc, gate.HoldoutGateError) else 'model_or_runtime_error'}"
        _save(output, state)
        raise
    return {"run_signature": signature, "status": state["status"],
            "calls_made": state["calls_made"], "cost_usd": state["actual_reported_cost_usd"],
            "output": str(output), "review_output": str(review_output),
            "mapping_output": str(mapping_output)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--review-output", type=Path, required=True)
    parser.add_argument("--mapping-output", type=Path, required=True)
    parser.add_argument("--retry-invalid", type=Path,
                        help="Path to the registered invalid report; use new output paths")
    parser.add_argument("--timeout-seconds", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS)
    parser.add_argument("--cost-cap-usd", type=float, default=MAX_COST_USD)
    args = parser.parse_args()
    config = AppSettings()
    result = run(args.cases, args.output, args.review_output, args.mapping_output,
                 corpus_dir=config.input_dir, index_path=config.embedding_index_path,
                 model_dir=config.embedding_model_dir,
                 retry_invalid=args.retry_invalid, timeout_seconds=args.timeout_seconds,
                 max_tokens=args.max_tokens, cost_cap_usd=args.cost_cap_usd)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
