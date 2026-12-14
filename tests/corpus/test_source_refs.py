import json

import pytest

from scripts.check_corpus_coverage import ROOT
from scripts.source_refs import hit, recall

FOUND = {"source_id": "hd-x-2026", "section": "Mục 1 — Hướng dẫn X"}


def test_empty_section_without_flag_is_rejected():  # F073
    for label in ({"source_id": "hd-x-2026", "section": ""}, {"source_id": "hd-y-2026", "section": "  "}):
        with pytest.raises(ValueError, match="any_section"):
            hit(label, FOUND)
    with pytest.raises(ValueError, match="any_section"):
        recall([{"source_id": "hd-x-2026", "section": ""}], [FOUND])


def test_any_section_flag_and_named_section():
    assert hit({"source_id": "hd-x-2026", "section": "", "any_section": True}, FOUND)
    assert hit({"source_id": "hd-x-2026", "section": "Mục 1"}, FOUND)
    assert not hit({"source_id": "hd-x-2026", "section": "Mục 2"}, FOUND)


def test_eval_files_have_no_blank_sections():
    """Every eval label names a section or says any_section: true (F073, F145)."""
    blank = []
    for path in [ROOT / "evals/corpus_questions.jsonl", *sorted((ROOT / "evals/regulations").glob("*.jsonl"))]:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            case = json.loads(line)
            for label in (case.get("expected", []) + case.get("acceptable_sources", [])
                          + case.get("expected_sources", [])):
                if isinstance(label, dict) and not label.get("any_section") and not label["section"].strip():
                    blank.append((path.name, case["id"], label["source_id"]))
    assert blank == []
