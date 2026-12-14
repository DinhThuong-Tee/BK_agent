from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from scripts.eval_regulations import evaluate, load_cases
from app.core.settings import AppSettings


ROOT = Path(__file__).resolve().parents[2]


class RegulationsEvalTests(unittest.TestCase):
    def test_sample_schema_and_offline_retrieval_metrics(self):
        cases = load_cases(ROOT / "evals" / "regulations" / "sample.jsonl")
        self.assertEqual(len(cases), 3)
        report = evaluate(ROOT / "evals" / "regulations" / "sample.jsonl",
                          AppSettings(root=ROOT, input_dir=ROOT / "input", graph_enabled=False))
        self.assertEqual(report["case_count"], 3)
        self.assertEqual(report["total_tool_calls"], 3)
        self.assertEqual(report["total_model_calls"], 0)
        self.assertIsNone(report["answer_accuracy"])
        self.assertEqual(report["citation_provenance_rate"], 1.0)

    def test_invalid_case_is_rejected(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "cases.jsonl"
            path.write_text(json.dumps({"id": "missing-fields"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_cases(path)


if __name__ == "__main__":
    unittest.main()
