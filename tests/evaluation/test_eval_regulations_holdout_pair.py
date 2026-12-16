"""Paired holdout runner gates use only temporary synthetic cases and fake models."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.skill_runtime.student_qa.regulations.retrieval import RetrievedPassage
from app.skill_runtime.student_qa.regulations.search import RegulationsSearchTool
from scripts import eval_regulations_holdout_pair as pair


@pytest.fixture
def fake(tmp_path, monkeypatch):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "fake.md").write_text("# Test\nSynthetic content.\n", encoding="utf-8")
    index = tmp_path / "fake.npz"
    index.write_bytes(b"synthetic index")
    manifest = tmp_path / "manifest.json"
    version = pair.gate._corpus_version(corpus)
    manifest.write_text(json.dumps({
        "schema_version": 1, "corpus_version": "fake", "reason": "test",
        "aggregate_sha256": version["sha256"],
        "files": [{"name": "fake.md", "sha256": pair.gate._sha256(corpus / "fake.md")}],
    }), encoding="utf-8")
    criteria = tmp_path / "criteria.md"
    criteria.write_text("synthetic criteria", encoding="utf-8")
    cases = tmp_path / "cases.jsonl"
    with cases.open("w", encoding="utf-8") as stream:
        for number in range(1, 17):
            stream.write(json.dumps({"id": f"case{number}", "question": f"question {number}",
                "mode": "linear", "category": "fake", "acceptable_sources": ["fake.md"],
                "expected_sections": ["Test"], "expected_answer": "Synthetic content",
                "unanswerable": False}) + "\n")
    passages = [SimpleNamespace(id=f"p{number}", source="fake.md", section="Test",
                                text=f"Synthetic content {number}") for number in range(6)]

    class FakeBM25:
        def __init__(self, _corpus):
            self.passages = passages

        def search(self, _question, limit):
            return [RetrievedPassage(p, 10.0 - rank, "bm25")
                    for rank, p in enumerate(passages[:limit])]

    class FakeHybrid:
        fallback_last = False

        def __init__(self, bm25, _index, **_kwargs):
            self.bm25 = bm25

        def search(self, question, limit):
            if self.fallback_last and question == "question 16":
                return self.bm25.search(question, limit)
            return [RetrievedPassage(p, .03 - rank * .001, "rrf")
                    for rank, p in enumerate(passages[:limit])]

    class FakeGraph:
        def query(self, _question):
            raise AssertionError("GraphRAG must not be called")

    class FakeService:
        def __init__(self, config):
            self.config = config
            bm25 = FakeBM25(corpus)
            retriever = FakeHybrid(bm25, index) if config.embedding_hybrid_enabled else bm25
            self.regulations_tool = RegulationsSearchTool(
                retriever, FakeGraph(), bm25=bm25, top_k=6,
                context_variant=config.regulations_context_variant,
                hybrid_enabled=config.embedding_hybrid_enabled)

    monkeypatch.setattr(pair.gate, "LinearGraphRetriever", FakeBM25)
    monkeypatch.setattr(pair.gate, "HybridRegulationRetriever", FakeHybrid)
    monkeypatch.setattr(pair.gate, "load_index", lambda *_args: object())
    monkeypatch.setattr(pair, "StudentAdvisoryService", FakeService)
    return SimpleNamespace(cases=cases, corpus=corpus, index=index, manifest=manifest,
        criteria=criteria, output=tmp_path / "report.json", review=tmp_path / "review.json",
        mapping=tmp_path / "mapping.json", registry=tmp_path / "registry",
        hybrid=FakeHybrid, calls=[])


def call(fake, model_caller=None, *, retry_invalid=None, timeout_seconds=45,
         max_tokens=1600, cost_cap_usd=.20):
    def successful(_service, case, _result):
        fake.calls.append(case["id"])
        return {"answer": "Synthetic answer", "model_success": True,
                "model_response_empty": False, "model_cost_usd": .001,
                "needs_human_review": False}

    return pair.run(fake.cases, fake.output, fake.review, fake.mapping,
        corpus_dir=fake.corpus, index_path=fake.index, model_dir=fake.corpus,
        manifest_path=fake.manifest, criteria_path=fake.criteria,
        registry_dir=fake.registry, model_caller=model_caller or successful,
        seed="0123456789abcdef0123456789abcdef",
        retry_invalid=retry_invalid, timeout_seconds=timeout_seconds,
        max_tokens=max_tokens, cost_cap_usd=cost_cap_usd)


def test_valid_one_time_run_is_signed_and_blinded(fake):
    summary = call(fake)
    report = json.loads(fake.output.read_text(encoding="utf-8"))
    review = json.loads(fake.review.read_text(encoding="utf-8"))
    mapping = json.loads(fake.mapping.read_text(encoding="utf-8"))
    assert summary["status"] == report["status"] == "complete"
    assert report["calls_made"] == len(fake.calls) == 32
    assert report["summary"]["bm25"]["citation_hits"]["top3"]["source_hit"] == 16
    assert report["summary"]["a3"]["citation_hits"]["top6"]["section_hit"] == 16
    assert "tham khảo phụ" in report["automatic_scoring_note"]
    assert report["metadata"]["criteria_sha256"] == pair.gate._sha256(fake.criteria)
    assert report["blinding_seed"] == mapping["seed"]
    assert len(review["cases"]) == len(mapping["mapping"]) == 16
    assert all("bm25" not in json.dumps(item).lower() and "a3" not in json.dumps(item).lower()
               for item in review["cases"])
    assert all(item["retrieval"]["a3"]["actual_variant"] == "a3"
               and all(p["score_kind"] == "rrf" for p in item["retrieval"]["a3"]["context"])
               for item in report["cases"].values())
    with pytest.raises(pair.gate.HoldoutGateError, match="output already exists"):
        call(fake)


def test_fallback_on_last_case_stops_before_any_model_call(fake):
    fake.hybrid.fallback_last = True
    with pytest.raises(pair.gate.HoldoutGateError, match="case16: a3_fallback"):
        call(fake)
    assert fake.calls == []
    assert not fake.output.exists()


def test_changed_index_during_first_model_call_marks_run_invalid(fake):
    def change(_service, case, _result):
        fake.calls.append(case["id"])
        fake.index.write_bytes(b"changed during run")
        return {"answer": "Synthetic answer", "model_success": True,
                "model_response_empty": False, "model_cost_usd": .001}

    with pytest.raises(pair.gate.HoldoutGateError, match="case1: index_changed_mid_run"):
        call(fake, change)
    report = json.loads(fake.output.read_text(encoding="utf-8"))
    assert report["status"] == "invalid" and report["calls_made"] == 1
    assert not fake.review.exists() and not fake.mapping.exists()


@pytest.mark.parametrize("outcome", ["error", "empty"])
def test_error_or_empty_answer_marks_partial_run_invalid(fake, outcome):
    def model(_service, case, _result):
        fake.calls.append(case["id"])
        if len(fake.calls) == 2:
            if outcome == "error":
                raise RuntimeError("synthetic provider error")
            return {"answer": "", "model_success": True,
                    "model_response_empty": True, "model_cost_usd": .001}
        return {"answer": "Synthetic answer", "model_success": True,
                "model_response_empty": False, "model_cost_usd": .001}

    with pytest.raises((RuntimeError, pair.gate.HoldoutGateError)):
        call(fake, model)
    report = json.loads(fake.output.read_text(encoding="utf-8"))
    assert report["status"] == "invalid" and report["calls_made"] == 2
    assert not fake.review.exists() and not fake.mapping.exists()


def test_budget_gate_stops_before_second_call_and_marks_invalid(fake):
    def expensive(_service, case, _result):
        fake.calls.append(case["id"])
        return {"answer": "Synthetic answer", "model_success": True,
                "model_response_empty": False, "model_cost_usd": .19}

    with pytest.raises(pair.gate.HoldoutGateError, match="case1: budget_reserve_exceeded"):
        call(fake, expensive)
    report = json.loads(fake.output.read_text(encoding="utf-8"))
    assert report["status"] == "invalid" and report["calls_made"] == 1
    assert len(fake.calls) == 1
    assert not fake.review.exists() and not fake.mapping.exists()


def test_missing_usage_cannot_claim_budget_or_complete_pair(fake):
    def no_usage(_service, case, _result):
        fake.calls.append(case["id"])
        return {"answer": "Synthetic answer", "model_success": True,
                "model_response_empty": False, "model_cost_usd": None}

    with pytest.raises(pair.gate.HoldoutGateError, match="case1: bm25_usage_missing"):
        call(fake, no_usage)
    report = json.loads(fake.output.read_text(encoding="utf-8"))
    assert report["status"] == "invalid" and report["calls_made"] == 1
    assert report["spent_or_reserved_usd"] == pair.REQUEST_RESERVE_USD


def test_retry_invalid_creates_new_signed_attempt_and_preserves_old_files(fake):
    def fail(_service, case, _result):
        fake.calls.append(case["id"])
        raise RuntimeError("synthetic timeout")

    with pytest.raises(RuntimeError, match="synthetic timeout"):
        call(fake, fail)
    old_report_bytes = fake.output.read_bytes()
    old_report = json.loads(old_report_bytes)
    old_marker = fake.registry / f'{old_report["run_signature"]}.json'
    old_marker_bytes = old_marker.read_bytes()
    fake.output = fake.output.with_name("retry-report.json")
    fake.review = fake.review.with_name("retry-review.json")
    fake.mapping = fake.mapping.with_name("retry-mapping.json")

    summary = call(fake, retry_invalid=fake.output.with_name("report.json"), timeout_seconds=60)
    report = json.loads(fake.output.read_text(encoding="utf-8"))
    assert summary["status"] == report["status"] == "complete"
    assert report["run_kind"] == "retry_invalid"
    assert report["retry_of"] == {"run_signature": old_report["run_signature"],
                                  "report": str(fake.output.with_name("report.json").resolve())}
    assert report["run_signature"] != old_report["run_signature"]
    assert report["metadata"]["locked_config"]["timeout_seconds"] == 60
    assert old_report_bytes == fake.output.with_name("report.json").read_bytes()
    assert old_marker_bytes == old_marker.read_bytes()
    assert (fake.registry / f'{report["run_signature"]}.json').is_file()


def test_retry_invalid_rejects_completed_or_unregistered_parent(fake):
    call(fake)
    original = fake.output
    fake.output = fake.output.with_name("retry-report.json")
    fake.review = fake.review.with_name("retry-review.json")
    fake.mapping = fake.mapping.with_name("retry-mapping.json")
    with pytest.raises(pair.gate.HoldoutGateError, match="requires an invalid report"):
        call(fake, retry_invalid=original)
    assert not fake.output.exists()
    parent = json.loads(original.read_text(encoding="utf-8"))
    parent["status"] = "invalid"
    original.write_text(json.dumps(parent), encoding="utf-8")
    (fake.registry / f'{parent["run_signature"]}.json').unlink()
    with pytest.raises(pair.gate.HoldoutGateError, match="report or marker missing/invalid"):
        call(fake, retry_invalid=original)
    assert not fake.output.exists()


def test_retry_invalid_rejects_changed_comparison_and_same_output(fake):
    def fail(_service, _case, _result):
        raise RuntimeError("synthetic timeout")

    with pytest.raises(RuntimeError):
        call(fake, fail)
    old_output = fake.output
    with pytest.raises(pair.gate.HoldoutGateError, match="output already exists"):
        call(fake, retry_invalid=old_output)
    fake.output = fake.output.with_name("retry-report.json")
    fake.review = fake.review.with_name("retry-review.json")
    fake.mapping = fake.mapping.with_name("retry-mapping.json")
    fake.criteria.write_text("different criteria", encoding="utf-8")
    with pytest.raises(pair.gate.HoldoutGateError, match="comparison changed"):
        call(fake, retry_invalid=old_output)
    assert not fake.output.exists()


def test_retry_invalid_rejects_tampered_previous_metadata(fake):
    def fail(_service, _case, _result):
        raise RuntimeError("synthetic timeout")

    with pytest.raises(RuntimeError):
        call(fake, fail)
    original = fake.output
    parent = json.loads(original.read_text(encoding="utf-8"))
    parent["metadata"]["locked_config"]["timeout_seconds"] = 99
    original.write_text(json.dumps(parent), encoding="utf-8")
    fake.output = fake.output.with_name("retry-report.json")
    fake.review = fake.review.with_name("retry-review.json")
    fake.mapping = fake.mapping.with_name("retry-mapping.json")
    with pytest.raises(pair.gate.HoldoutGateError, match="report signature mismatch"):
        call(fake, retry_invalid=original)
    assert not fake.output.exists()


def test_retry_invalid_can_link_to_an_invalid_retry_without_overwriting_it(fake):
    def fail(_service, _case, _result):
        raise RuntimeError("synthetic timeout")

    first = fake.output
    with pytest.raises(RuntimeError):
        call(fake, fail)
    fake.output = fake.output.with_name("retry-1.json")
    fake.review = fake.review.with_name("review-1.json")
    fake.mapping = fake.mapping.with_name("mapping-1.json")
    second = fake.output
    with pytest.raises(RuntimeError):
        call(fake, fail, retry_invalid=first)
    second_bytes = second.read_bytes()
    second_signature = json.loads(second_bytes)["run_signature"]
    fake.output = fake.output.with_name("retry-2.json")
    fake.review = fake.review.with_name("review-2.json")
    fake.mapping = fake.mapping.with_name("mapping-2.json")
    call(fake, retry_invalid=second)
    final = json.loads(fake.output.read_text(encoding="utf-8"))
    assert final["retry_of"]["run_signature"] == second_signature
    assert second.read_bytes() == second_bytes


def test_timeout_is_locked_at_45_by_default_and_passed_to_services(fake):
    observed = []

    def model(service, _case, _result):
        observed.append(service.config.intent_timeout_seconds)
        return {"answer": "Synthetic answer", "model_success": True,
                "model_response_empty": False, "model_cost_usd": .001}

    call(fake, model)
    report = json.loads(fake.output.read_text(encoding="utf-8"))
    assert set(observed) == {45}
    assert report["metadata"]["locked_config"]["timeout_seconds"] == 45


def test_four_signed_attempts_allow_only_timeout_tokens_and_cost_cap(fake):
    def fail(_service, _case, _result):
        raise RuntimeError("synthetic timeout")

    paths = [fake.output]
    signatures = []
    for attempt in range(1, 4):
        with pytest.raises(RuntimeError, match="synthetic timeout"):
            call(fake, fail, retry_invalid=paths[-2] if attempt > 1 else None,
                 timeout_seconds=45 if attempt == 1 else 180)
        signatures.append(json.loads(paths[-1].read_text(encoding="utf-8"))["run_signature"])
        fake.output = fake.output.with_name(f"attempt-{attempt + 1}.json")
        fake.review = fake.review.with_name(f"review-{attempt + 1}.json")
        fake.mapping = fake.mapping.with_name(f"mapping-{attempt + 1}.json")
        paths.append(fake.output)

    previous_bytes = [path.read_bytes() for path in paths[:3]]

    def successful(_service, _case, _result):
        return {"answer": "Synthetic answer", "model_success": True,
                "model_response_empty": False, "model_cost_usd": .003,
                "model_diagnostics": {"request_parameters": {"max_tokens": 4000},
                                      "reasoning_tokens": 120}}

    call(fake, successful, retry_invalid=paths[2], timeout_seconds=180,
         max_tokens=4000, cost_cap_usd=.25)
    final = json.loads(paths[3].read_text(encoding="utf-8"))
    assert final["status"] == "complete" and final["calls_made"] == 32
    assert final["retry_of"]["run_signature"] == signatures[2]
    assert len(set(signatures + [final["run_signature"]])) == 4
    for previous, current in zip(paths[:3], previous_bytes):
        assert previous.read_bytes() == current
    assert final["metadata"]["locked_config"]["advisory_max_tokens"] == 4000
    assert final["metadata"]["locked_config"]["cost_cap_usd"] == .25
    assert all(row["actual_max_tokens"] == 4000 and row["reasoning_tokens"] == 120
               for case in final["cases"].values() for row in case["answers"].values())


def test_retry_invalid_rejects_model_change_even_when_tokens_change(fake, monkeypatch):
    def fail(_service, _case, _result):
        raise RuntimeError("synthetic timeout")

    with pytest.raises(RuntimeError):
        call(fake, fail)
    first = fake.output
    fake.output = fake.output.with_name("attempt-2.json")
    fake.review = fake.review.with_name("review-2.json")
    fake.mapping = fake.mapping.with_name("mapping-2.json")
    monkeypatch.setenv("ADVISORY_MODEL", "another-model")
    with pytest.raises(pair.gate.HoldoutGateError, match="comparison changed"):
        call(fake, retry_invalid=first, max_tokens=4000, cost_cap_usd=.25)
    assert not fake.output.exists()


def test_actual_max_tokens_mismatch_invalidates_before_next_call(fake):
    called = []

    def wrong(_service, case, _result):
        called.append(case["id"])
        return {"answer": "Synthetic answer", "model_success": True,
                "model_response_empty": False, "model_cost_usd": .003,
                "model_diagnostics": {"request_parameters": {"max_tokens": 1600}}}

    with pytest.raises(pair.gate.HoldoutGateError, match="case1: bm25_max_tokens_mismatch"):
        call(fake, wrong, max_tokens=4000, cost_cap_usd=.25)
    report = json.loads(fake.output.read_text(encoding="utf-8"))
    assert report["status"] == "invalid" and report["calls_made"] == 1
    assert called == ["case1"]


def test_new_cost_cap_still_stops_before_unfunded_second_call(fake):
    called = []

    def expensive(_service, case, _result):
        called.append(case["id"])
        return {"answer": "Synthetic answer", "model_success": True,
                "model_response_empty": False, "model_cost_usd": .24}

    with pytest.raises(pair.gate.HoldoutGateError, match="budget_reserve_exceeded"):
        call(fake, expensive, max_tokens=4000, cost_cap_usd=.25)
    assert called == ["case1"]
    report = json.loads(fake.output.read_text(encoding="utf-8"))
    assert report["metadata"]["locked_config"]["cost_cap_usd"] == .25


@pytest.mark.parametrize("variant,empty", [
    ("bm25", True), ("bm25", False), ("a3", True), ("a3", False),
])
def test_finish_reason_length_stops_even_with_nonempty_content(fake, variant, empty):
    called = []

    def model(service, case, _result):
        name = "a3" if service.config.regulations_context_variant == "a3" else "bm25"
        called.append((case["id"], name))
        is_target = case["id"] == "case1" and name == variant
        answer = "" if is_target and empty else "Synthetic answer"
        return {"answer": answer, "model_success": bool(answer),
                "model_response_empty": not bool(answer), "model_cost_usd": .003,
                "model_diagnostics": {"request_parameters": {"max_tokens": 4000},
                                      "finish_reason": "length" if is_target else "stop",
                                      "reasoning_tokens": 1234 if is_target else 120}}

    with pytest.raises(pair.gate.HoldoutGateError,
                       match=rf"case1: {variant}_finish_reason=length reasoning_tokens=1234"):
        call(fake, model, max_tokens=4000, cost_cap_usd=.25)
    report = json.loads(fake.output.read_text(encoding="utf-8"))
    assert report["status"] == "invalid" and report["calls_made"] == len(called)
    assert len(called) == (1 if variant == "bm25" else 2)
    assert report["cases"]["case1"]["answers"][variant]["reasoning_tokens"] == 1234
    assert not fake.review.exists() and not fake.mapping.exists()


def test_finish_reason_stop_allows_every_pair_to_complete(fake):
    called = []

    def model(service, case, _result):
        called.append((case["id"], service.config.regulations_context_variant))
        return {"answer": "Synthetic answer", "model_success": True,
                "model_response_empty": False, "model_cost_usd": .003,
                "model_diagnostics": {"request_parameters": {"max_tokens": 4000},
                                      "finish_reason": "stop", "reasoning_tokens": 120}}

    call(fake, model, max_tokens=4000, cost_cap_usd=.25)
    report = json.loads(fake.output.read_text(encoding="utf-8"))
    assert report["status"] == "complete" and report["calls_made"] == len(called) == 32
    assert fake.review.exists() and fake.mapping.exists()


def test_finish_reason_length_on_final_call_invalidates_whole_run(fake):
    called = []

    def model(service, case, _result):
        name = "a3" if service.config.regulations_context_variant == "a3" else "bm25"
        called.append((case["id"], name))
        is_last = case["id"] == "case16" and name == "a3"
        return {"answer": "Synthetic answer", "model_success": True,
                "model_response_empty": False, "model_cost_usd": .003,
                "model_diagnostics": {"request_parameters": {"max_tokens": 4000},
                                      "finish_reason": "length" if is_last else "stop",
                                      "reasoning_tokens": 987 if is_last else 120}}

    with pytest.raises(pair.gate.HoldoutGateError,
                       match="case16: a3_finish_reason=length reasoning_tokens=987"):
        call(fake, model, max_tokens=4000, cost_cap_usd=.25)
    report = json.loads(fake.output.read_text(encoding="utf-8"))
    assert report["status"] == "invalid" and report["calls_made"] == len(called) == 32
    assert report["reason"].endswith("case16: a3_finish_reason=length reasoning_tokens=987")
    assert not fake.review.exists() and not fake.mapping.exists()
