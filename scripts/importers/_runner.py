"""Compatibility runner for the audited PDF extractors from Prompt A."""

import importlib
from pathlib import Path

import pdfplumber

from scripts.migrate_corpus_b import ROOT, convert_generated_pdf


def run(source_id: str, module: str, output_glob: str) -> None:
    source = ROOT / "data/corpus_sources" / source_id / "source.pdf"
    if not source.is_file():
        raise FileNotFoundError(source)
    with pdfplumber.open(source) as pdf:
        extracted = "\n\f\n".join(page.extract_text() or "" for page in pdf.pages)
    (source.parent / "extracted.txt").write_text(extracted, encoding="utf-8")
    importlib.import_module(module).main()
    paths = sorted((ROOT / "data/corpus_updates").glob(output_glob))
    if not paths:
        raise ValueError(f"{module} produced no legacy updates")
    convert_generated_pdf(source_id, paths)
