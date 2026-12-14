"""No unexplained empty data cells in verified Markdown tables, in every source of data/corpus_updates."""

from collections import Counter
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
# Web-page tables (verification: trang_web) whose empty cells are not yet recorded in verify.md. The
# owner must compare each cell with source.html before verify.md may state it; until then the count
# may only go down, and a new undocumented empty cell anywhere else fails.
PENDING = {"hd-thu-tuc-ban-dao-tao-2026": 29, "hd-lien-he-don-vi-2026": 1}


def undocumented_empty_cells(root: Path = ROOT) -> Counter:
    missing = Counter()
    for path in sorted((root / "data/corpus_updates").rglob("*.md")):
        source_id = path.parent.name
        verify_path = root / "data/corpus_sources" / source_id / "verify.md"
        verify = verify_path.read_text(encoding="utf-8") if verify_path.exists() else ""
        text = path.read_text(encoding="utf-8")
        assert f"source_id: {source_id}" in text, path.name
        heading = ""
        for line_number, line in enumerate(text.splitlines(), 1):
            if line.startswith("## "):
                heading = line[3:]
            if not line.startswith("| ") or line.startswith("| ---"):
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            for column, cell in enumerate(cells, 1):
                marker = f"ô trống trong PDF | {path.name} | {heading} | {line_number} | {column}"
                if not cell and marker not in verify:
                    missing[source_id] += 1
    return missing


class CorpusTablesTest(unittest.TestCase):
    def test_empty_cells_documented(self):
        missing = undocumented_empty_cells()
        unexpected = {sid: count for sid, count in missing.items() if count > PENDING.get(sid, 0)}
        self.assertEqual(unexpected, {})

    def test_a_new_undocumented_empty_cell_is_caught(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "data/corpus_updates/hd-x-2026").mkdir(parents=True)
            (root / "data/corpus_updates/hd-x-2026/hd-x-2026__01_quy_che.md").write_text(
                "---\nsource_id: hd-x-2026\n---\n## A\n\n| a | b |\n|---|---|\n| 1 | |\n", encoding="utf-8")
            self.assertEqual(undocumented_empty_cells(root), Counter({"hd-x-2026": 1}))


if __name__ == "__main__":
    unittest.main()
