import json
import tempfile
import unittest
from pathlib import Path

from scripts.check_corpus_coverage import check, ROOT

# Gate failures accepted for now, each with its reason; anything else fails the test. An entry here may
# start passing (the test then still passes); remove it once it does.
# q-08_tai_nang_k71-1 was removed on 2026-11-19: its heading-copy question was rewritten (review F069).
KNOWN_FAILURES: dict[tuple[str, str], str] = {}


class CorpusCoverageGateTests(unittest.TestCase):
    def test_gate_passes_and_writes_actionable_report(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / "corpus_gate.json"
            committed = (ROOT / "reports/corpus_gate.json").read_bytes()
            result = check(report_path=report)
            saved = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual((ROOT / "reports/corpus_gate.json").read_bytes(), committed)  # never overwritten
        self.assertEqual(saved, result)
        questions = (ROOT / "evals/corpus_questions.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(result["questions"], sum(1 for line in questions if line.strip()))
        self.assertGreaterEqual(result["files"], 200)
        self.assertTrue(all("check" in item and "items" in item for item in result["errors"]))
        unexpected = [(error["check"], item) for error in result["errors"] for item in error["items"]
                      if (error["check"], item) not in KNOWN_FAILURES]
        self.assertEqual(unexpected, [])
        self.assertEqual(result["passed"], not result["errors"])


if __name__ == "__main__":
    unittest.main()
