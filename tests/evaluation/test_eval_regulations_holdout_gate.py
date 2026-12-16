"""Fail-closed holdout gates, exercised only with temporary fake data."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.skill_runtime.student_qa.regulations.embedding_index import EmbeddingIndexError
from app.skill_runtime.student_qa.regulations.retrieval import RetrievedPassage
from app.skill_runtime.student_qa.regulations.context_selection import RegulationSelection
from scripts import eval_regulations_holdout as gate


@pytest.fixture
def fake_run(tmp_path, monkeypatch):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "fake.md").write_text("# Fake corpus\nOnly test data.\n", encoding="utf-8")
    manifest = tmp_path / "corpus_manifest.json"
    version = gate._corpus_version(corpus)
    manifest.write_text(json.dumps({
        "schema_version": 1, "corpus_version": "fake-v1", "reason": "test fixture",
        "aggregate_algorithm": "sha256(sorted(filename_utf8 + NUL + raw_file_sha256_digest))",
        "aggregate_sha256": version["sha256"],
        "files": [{"name": "fake.md", "sha256": gate._sha256(corpus / "fake.md")}],
    }), encoding="utf-8")
    cases = tmp_path / "fake.jsonl"
    with cases.open("w", encoding="utf-8") as stream:
        for number in (1, 2):
            stream.write(json.dumps({
                "id": f"case{number}", "question": f"question {number}", "mode": "linear",
                "category": "fake", "acceptable_sources": ["fake.md"],
                "expected_sections": ["Fake"], "unanswerable": False,
                "expected_answer": "Only test data",
            }) + "\n")
    index = tmp_path / "fake.npz"
    index.write_bytes(b"fake index bytes")
    output = tmp_path / "report.json"
    passages = [SimpleNamespace(id=f"p{number}", source="fake.md", section="Fake",
                                text="Only test data") for number in range(6)]
    outsider = SimpleNamespace(id="outside", source="other.md", section="Elsewhere",
                              text="Outside context")

    class FakeBM25:
        def __init__(self, _corpus):
            self.passages = passages

        def search(self, _question, limit):
            return [RetrievedPassage(passage, 10 - rank, "bm25")
                    for rank, passage in enumerate(passages[:limit])]

    class FakeHybrid:
        def __init__(self, bm25, _index, **_kwargs):
            self.bm25 = bm25

        def search(self, _question, limit):
            return [RetrievedPassage(passage, .03 - rank * .001, "rrf")
                    for rank, passage in enumerate(passages[:limit])]

    monkeypatch.setattr(gate, "LinearGraphRetriever", FakeBM25)
    monkeypatch.setattr(gate, "HybridRegulationRetriever", FakeHybrid)
    monkeypatch.setattr(gate, "load_index", lambda _path, _passages: object())
    return SimpleNamespace(cases=cases, output=output, corpus=corpus, index=index,
                           manifest=manifest,
                           registry=tmp_path / "registry",
                           passages=passages, outsider=outsider, hybrid=FakeHybrid)


def run(fake, **kwargs):
    return gate.evaluate(fake.cases, fake.output, corpus_dir=fake.corpus,
                         index_path=fake.index, model_dir=fake.corpus,
                         registry_dir=fake.registry, manifest_path=fake.manifest, **kwargs)


def test_missing_manifest_stops_before_index_with_case_id(fake_run):
    fake_run.manifest.unlink()
    with pytest.raises(gate.HoldoutGateError, match=r"case1: manifest_missing"):
        run(fake_run)
    assert not fake_run.output.exists()


def test_extra_corpus_file_stops_with_case_id(fake_run):
    (fake_run.corpus / "extra.md").write_text("extra", encoding="utf-8")
    with pytest.raises(gate.HoldoutGateError, match=r"case1: corpus_file_extra: extra.md"):
        run(fake_run)
    assert not fake_run.output.exists()


def test_missing_corpus_file_stops_with_case_id(fake_run):
    (fake_run.corpus / "fake.md").unlink()
    with pytest.raises(gate.HoldoutGateError, match=r"case1: corpus_file_missing: fake.md"):
        run(fake_run)
    assert not fake_run.output.exists()


def test_changed_corpus_hash_stops_with_case_id(fake_run):
    (fake_run.corpus / "fake.md").write_text("changed", encoding="utf-8")
    with pytest.raises(gate.HoldoutGateError, match=r"case1: corpus_hash_mismatch: fake.md"):
        run(fake_run)
    assert not fake_run.output.exists()


def test_matching_manifest_is_recorded_in_signature(fake_run):
    report = json.loads(run(fake_run).read_text(encoding="utf-8"))
    assert report["metadata"]["manifest_sha256"] == gate._sha256(fake_run.manifest)
    assert report["metadata"]["corpus_version"]["sha256"] == gate._corpus_version(fake_run.corpus)["sha256"]
    assert report["run_signature"]


def test_missing_index_stops_with_first_case_id(fake_run):
    fake_run.index.unlink()
    with pytest.raises(gate.HoldoutGateError, match=r"case1: index_missing"):
        run(fake_run)
    assert not fake_run.output.exists()


def test_stale_index_stops_before_retrieval(fake_run, monkeypatch):
    def stale(_path, _passages):
        raise EmbeddingIndexError("stale for current corpus")

    monkeypatch.setattr(gate, "load_index", stale)
    with pytest.raises(gate.HoldoutGateError, match=r"case1: index_invalid: .*stale"):
        run(fake_run)
    assert not fake_run.output.exists()


def test_embedding_error_on_second_question_cannot_fallback(fake_run, monkeypatch):
    class FailedSecond(fake_run.hybrid):
        def search(self, question, limit):
            if question == "question 2":
                return self.bm25.search(question, limit)
            return super().search(question, limit)

    monkeypatch.setattr(gate, "HybridRegulationRetriever", FailedSecond)
    with pytest.raises(gate.HoldoutGateError, match=r"case2: a3_fallback: hybrid_unavailable"):
        run(fake_run)
    assert not fake_run.output.exists()


def test_index_changed_during_second_question_stops_with_id(fake_run, monkeypatch):
    class ChangedSecond(fake_run.hybrid):
        def search(self, question, limit):
            if question == "question 2":
                fake_run.index.write_bytes(b"different index bytes")
            return super().search(question, limit)

    monkeypatch.setattr(gate, "HybridRegulationRetriever", ChangedSecond)
    with pytest.raises(gate.HoldoutGateError, match=r"case2: index_changed_mid_run"):
        run(fake_run)
    assert not fake_run.output.exists()


def test_wrong_score_kind_stops_with_id(fake_run, monkeypatch):
    def wrong_kind(_question, _hybrid, _bm25, _limit, **_kwargs):
        context = [RetrievedPassage(passage, .03, "rrf") for passage in fake_run.passages]
        context[0] = RetrievedPassage(fake_run.passages[0], 10, "bm25")
        return RegulationSelection(context, context, "a3")

    monkeypatch.setattr(gate, "select_regulation_passages", wrong_kind)
    with pytest.raises(gate.HoldoutGateError, match=r"case1: score_kind_not_rrf"):
        run(fake_run)
    assert not fake_run.output.exists()


def test_citation_outside_context_stops_with_id(fake_run, monkeypatch):
    def outsider(_question, _hybrid, _bm25, _limit, **_kwargs):
        context = [RetrievedPassage(passage, .03, "rrf") for passage in fake_run.passages]
        citations = context[:5] + [RetrievedPassage(fake_run.outsider, .01, "rrf")]
        return RegulationSelection(context, citations, "a3")

    monkeypatch.setattr(gate, "select_regulation_passages", outsider)
    with pytest.raises(gate.HoldoutGateError, match=r"case1: citation_outside_context"):
        run(fake_run)
    assert not fake_run.output.exists()


def test_metadata_and_explicit_rerun_preserve_first_result(fake_run):
    first = run(fake_run)
    report = json.loads(first.read_text(encoding="utf-8"))
    assert report["run_kind"] == "first_run"
    assert report["metadata"]["cases_sha256"] == gate._sha256(fake_run.cases)
    assert report["metadata"]["index_sha256"] == gate._sha256(fake_run.index)
    assert report["metadata"]["manifest_sha256"] == gate._sha256(fake_run.manifest)
    assert report["metadata"]["corpus_version"]["file_count"] == 1
    assert report["metadata"]["locked_config"] == gate.LOCKED_CONFIG
    assert all(row["a3"]["actual_variant"] == "a3" and row["a3"]["index_sha256"]
               == report["metadata"]["index_sha256"] for row in report["cases"])
    with pytest.raises(gate.HoldoutGateError, match="pass --rerun explicitly"):
        run(fake_run)
    other_output = fake_run.output.with_name("other-report.json")
    with pytest.raises(gate.HoldoutGateError, match="already measured at another output path"):
        gate.evaluate(fake_run.cases, other_output, corpus_dir=fake_run.corpus,
                      index_path=fake_run.index, model_dir=fake_run.corpus,
                      registry_dir=fake_run.registry, manifest_path=fake_run.manifest)
    second = run(fake_run, rerun=True)
    assert second != first and first.read_text(encoding="utf-8") == json.dumps(
        report, ensure_ascii=False, indent=2) + "\n"
    rerun_report = json.loads(second.read_text(encoding="utf-8"))
    assert rerun_report["run_kind"] == "rerun"
    assert rerun_report["run_label"] == "lần chạy lại"
