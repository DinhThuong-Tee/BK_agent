"""Stable source/section labels for offline regulation evaluation."""

import re


def reference(source: str, section: str, text: str = "") -> dict:
    match = re.search(r"Nguồn:\s*([A-Za-z0-9-]+)\s*;", text)
    return {"source_id": match.group(1) if match else source, "section": section}


def section_hit(expected: str, found: str) -> bool:
    """Whole-word match: "Điều 2" is in "Điều 2 — QĐ 5445" but not in "Điều 20 — QĐ 5445"."""
    wanted = expected.casefold().strip()
    return bool(re.search(rf"(?<!\w){re.escape(wanted)}(?!\w)", found.casefold()))


def hit(expected: dict | str, found: dict) -> bool:
    if isinstance(expected, str):  # Legacy synthetic unit-test cases only.
        return expected == found["source_id"]
    if not expected.get("any_section") and not expected["section"].strip():
        # An empty section used to mean "any section"; that is now spelled `any_section: true`, so a
        # blank label is a labelling mistake, not a wildcard.
        raise ValueError(f"empty section for {expected['source_id']!r}: name a section or set any_section: true")
    if expected["source_id"] != found["source_id"]:
        return False
    # Any section of the source counts only when the label says so.
    if expected.get("any_section"):
        return True
    return section_hit(expected["section"], found["section"])


def recall(expected: list, found: list[dict]) -> float | None:
    unique = list(dict.fromkeys((e if isinstance(e, str) else (e["source_id"], e["section"], bool(e.get("any_section"))))
                                for e in expected))
    if not unique:
        return None
    labels = [e if isinstance(e, str) else {"source_id": e[0], "section": e[1], "any_section": e[2]} for e in unique]
    return sum(any(hit(label, actual) for actual in found) for label in labels) / len(labels)
