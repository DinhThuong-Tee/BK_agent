"""The regulations package of a release (docs/packaging_plan.md, 8b): the texts with their sources, the school calendar and
the ready search index, laid out as in the repo so that ``app.core.paths.CORPUS`` can point at it.

It comes with the app in ``corpus/``, and later on its own as a newer version. What is left out: the originals of the
sources (251 MB). Only which kind each was, PDF or web page, goes into the copy of its ``meta.json``, for the link that
opens the right place (app/skill_runtime/student_qa/regulations/source_anchor.py).
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from scripts.release.common import ROOT, Stop, say, take

SOURCES = "data/corpus_sources"
# The contacts of the training office, read by app/skill_runtime/student_requests/procedures.py: the one file of its folder.
CONTACTS = "data/corpus_updates/hd-thu-tuc-ban-dao-tao-2026/hd-thu-tuc-ban-dao-tao-2026__17_don_vi_lien_he.md"
PATHS = ("input", SOURCES, CONTACTS, "data/source_registry.json", "config/school_calendar.yaml")
TOP = {"input", "data", "config", ".cache"}
NEEDS_APP = "0"  # the first version of the app that can read this package: raise it in the commit that changes what is in it
INDEX = ".cache/embeddings/regulations.npz"  # built from input/ on this computer (scripts/build_regulation_embeddings.py); not in git


def wanted(name: str) -> bool:
    return not name.startswith(SOURCES + "/") or name.endswith(("/meta.json", "/extracted.txt"))


def add_originals(corpus: Path, originals: Path) -> dict[str, int]:
    """Write into every ``meta.json`` which original the source had. A source that never had one gets no link either way."""
    counts = {"pdf": 0, "html": 0, "không có": 0}
    for path in sorted((corpus / SOURCES).glob("*/meta.json")):
        folder = originals / path.parent.name
        kind = "pdf" if (folder / "source.pdf").is_file() else "html" if (folder / "source.html").is_file() else None
        counts[kind or "không có"] += 1
        if kind:
            meta = json.loads(path.read_text(encoding="utf-8-sig"))
            path.write_text(json.dumps({**meta, "original": kind}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    if not counts["pdf"] or not counts["html"]:
        raise Stop(f"không thấy tệp gốc của các nguồn trong {originals} (chúng nằm ngoài git). Chỉ đúng chỗ bằng --originals.")
    return counts


def check_index(corpus: Path) -> int:
    """The index must hold exactly the passages of ``input/``: the app refuses any other and then finds less."""
    from app.skill_runtime.student_qa.regulations.embedding_index import EmbeddingIndexError, load_index
    from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever

    passages = LinearGraphRetriever(corpus / "input").passages
    try:
        return len(load_index(corpus / INDEX, passages).ids)
    except EmbeddingIndexError as error:
        raise Stop(f"chỉ mục tìm kiếm không khớp input/ ({error}). Chạy scripts/build_regulation_embeddings.py rồi dựng lại.") from None


def build(target: Path, commit: str, originals: Path, index: Path = ROOT / INDEX) -> None:
    names = take(commit, PATHS, target, wanted)
    if CONTACTS not in names:
        raise Stop(f"commit không có {CONTACTS}")
    if not index.is_file():
        raise Stop(f"chưa có {index}. Chạy scripts/build_regulation_embeddings.py.")
    (target / INDEX).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(index, target / INDEX)
    counts = add_originals(target, originals)
    say(f"  {len(names)} tệp, {check_index(target)} đoạn trong chỉ mục; tệp gốc: "
        + ", ".join(f"{kind} {count}" for kind, count in counts.items()))
