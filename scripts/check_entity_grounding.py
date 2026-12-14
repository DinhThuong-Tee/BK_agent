"""Report how well extracted entities are grounded in their own source chunks (offline, read-only).

    .venv\\Scripts\\python.exe -X utf8 scripts/check_entity_grounding.py output_runs/<run> [--json out.json]

For named types (HocPhan, ToChuc, HeThong, Nguoi, ChungChi, KhoaTuyenSinh, DiaDiem) the entity title, or
one of its reviewed aliases from config/entity_schema.json, must occur in one of the entity's text units.
Descriptive types (ThuTuc, DieuKien, MocThoiGian, VanBan, HocBong, ChuongTrinh) get names composed by the
model under the schema's identity rules, so only the share of title words found in the source is
measured. Matching ignores case, accents and punctuation. This is a review aid, not a quality gate: a
grounded name can still carry a wrong description, and a composed name can be correct.
"""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
NAMED = {"HOCPHAN", "TOCHUC", "HETHONG", "NGUOI", "CHUNGCHI", "KHOATUYENSINH", "DIADIEM"}
WORD_SHARE = 0.6  # descriptive titles with fewer of their words in the source are listed for review


def fold(text):
    text = unicodedata.normalize("NFD", str(text).replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


def grounding_report(entities, text_units, aliases=None):
    """entities: rows with title, type, text_unit_ids; text_units: rows with id, text."""
    texts = {row["id"]: " " + fold(row["text"]) + " " for row in text_units}
    variants = defaultdict(set)
    for canonical, names in (aliases or {}).items():
        for name in (canonical, *names):
            variants[fold(canonical)].add(fold(name))
    named, described = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
    ungrounded, weak = [], []
    for row in entities:
        kind = str(row["type"]).upper()
        title = fold(row["title"])
        source = " ".join(texts.get(i, "") for i in row["text_unit_ids"])
        if kind in NAMED:
            names = variants.get(title, set()) | {title}
            ok = any(" " + name + " " in source for name in names if name)
            named[kind][0] += ok
            named[kind][1] += 1
            if not ok:
                ungrounded.append({"title": row["title"], "type": row["type"]})
        else:
            words = title.split()
            share = sum(1 for w in words if " " + w + " " in source) / len(words) if words else 0.0
            described[kind][0] += share >= WORD_SHARE
            described[kind][1] += 1
            if share < WORD_SHARE:
                weak.append({"title": row["title"], "type": row["type"], "word_share": round(share, 2)})
    total_named = sum(v[1] for v in named.values())
    return {
        "entities": len(entities),
        "named_grounded": sum(v[0] for v in named.values()),
        "named_total": total_named,
        "named_by_type": {k: {"grounded": v[0], "total": v[1]} for k, v in sorted(named.items())},
        "described_ok": sum(v[0] for v in described.values()),
        "described_total": sum(v[1] for v in described.values()),
        "described_by_type": {k: {"word_share_ok": v[0], "total": v[1]} for k, v in sorted(described.items())},
        "ungrounded_named": ungrounded,
        "weak_described": weak,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output", type=Path)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    import pandas as pd
    entities = pd.read_parquet(args.output / "entities.parquet")
    units = pd.read_parquet(args.output / "text_units.parquet")
    aliases = json.loads((ROOT / "config/entity_schema.json").read_text(encoding="utf-8")).get("aliases")
    report = grounding_report(entities.to_dict("records"), units.to_dict("records"), aliases)
    summary = {k: v for k, v in report.items() if k not in ("ungrounded_named", "weak_described")}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("Ungrounded named entities:", len(report["ungrounded_named"]))
    for item in report["ungrounded_named"][:40]:
        print("  ", item["type"], "|", item["title"])
    print("Descriptive titles with few source words:", len(report["weak_described"]))
    for item in report["weak_described"][:40]:
        print("  ", item["type"], "|", item["word_share"], "|", item["title"])
    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
