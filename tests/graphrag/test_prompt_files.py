"""settings.yaml and prompts/ must agree: GraphRAG silently falls back to its English default prompt when a
configured prompt file is missing (graphrag.utils.api.load_search_prompt), as drift reduce did until 2026-12-15."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class PromptFilesTests(unittest.TestCase):
    def test_every_configured_prompt_exists_and_every_prompt_file_is_configured(self):
        configured = set(re.findall(r'"(prompts/[^"]+)"', (ROOT / "settings.yaml").read_text(encoding="utf-8")))
        on_disk = {f"prompts/{path.name}" for path in (ROOT / "prompts").glob("*.txt")}
        self.assertEqual(configured - on_disk, set(), "settings.yaml points at missing prompt files")
        # scripts/repair_index.py swaps in the JSON extraction prompt for its repair run
        repair = (ROOT / "scripts" / "repair_index.py").read_text(encoding="utf-8")
        configured |= set(re.findall(r"'(prompts/[^']+)'", repair))
        self.assertEqual(on_disk - configured, set(), "prompt files nothing uses")
