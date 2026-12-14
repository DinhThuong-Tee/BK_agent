"""Render PDF pages to data/corpus_sources/<source_id>/pages/page-N.png (gitignored) for visual checks.

Usage: python -X utf8 scripts/render_pages.py <source_id> <page> [<page> ...]   (1-based)
"""
from pathlib import Path
import sys

import pypdfium2

ROOT = Path(__file__).resolve().parents[1]


def render(source_id, pages, scale=2.0):
    folder = ROOT / "data/corpus_sources" / source_id
    (folder / "pages").mkdir(exist_ok=True)
    pdf = pypdfium2.PdfDocument(str(folder / "source.pdf"))
    for number in pages:
        out = folder / "pages" / f"page-{number}.png"
        pdf[number - 1].render(scale=scale).to_pil().save(out)
        print(out)


if __name__ == "__main__":
    render(sys.argv[1], [int(p) for p in sys.argv[2:]])
