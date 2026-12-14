"""evals/agent/skill_choice.jsonl: every case is well formed and names a skill that exists (evals/agent/README.md)."""
from __future__ import annotations

import json
from pathlib import Path

from skills import registry

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "evals" / "agent" / "skill_choice.jsonl"
STATES = {"pending", "attachment", "awaiting_telegram_id"}
FIELDS = {"id", "text", "expect", "source", "state", "why"}


def cases() -> list[dict]:
    return [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_cases_are_well_formed() -> None:
    rows = cases()
    ids = [row["id"] for row in rows]
    assert len(ids) == len(set(ids)), "duplicate ids"
    skill_ids = {skill.id for skill in registry.SKILLS} | {"none"}
    for row in rows:
        assert set(row) <= FIELDS, row["id"]
        assert row["text"].strip() and row["source"].strip(), row["id"]
        assert row["expect"] in skill_ids, f"{row['id']}: unknown skill {row['expect']}"
        assert row.get("state", "pending") in STATES, row["id"]


def test_texts_are_unique() -> None:
    texts = [" ".join(row["text"].lower().split()) for row in cases()]
    assert len(texts) == len(set(texts))
