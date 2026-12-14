import unittest

from scripts.eval_graph_questions import score, topic_covered

CASE = {"expected_topics": ["Ban Đào tạo phòng 109 nhà C1", "hoãn thi cuối kỳ"],
        "must_not_claim": ["rút học phần nộp trực tiếp"]}


class GraphEvalScoringTests(unittest.TestCase):
    def test_topic_needs_half_of_its_content_words(self):
        self.assertTrue(topic_covered("hoãn thi cuối kỳ", "Đơn HOÃN THI nộp tại Ban Đào tạo."))
        self.assertFalse(topic_covered("hoãn thi cuối kỳ", "Đơn xin thôi học."))

    def test_score_lists_missing_topics_and_flags_forbidden_claims_for_review(self):
        result = score(CASE, "Nộp tại Ban Đào tạo, phòng 109 nhà C1. Rút học phần nộp trực tiếp. [Data: Entities (3)]")
        self.assertEqual((result["topics_covered"], result["topics_total"]), (1, 2))
        self.assertEqual(result["missing_topics"], ["hoãn thi cuối kỳ"])
        self.assertEqual(result["must_not_claim_review"], ["rút học phần nộp trực tiếp"])
        self.assertTrue(result["cites_data"])

    def test_staged_root_points_vectors_at_the_run_and_prompts_at_the_repo(self):
        import tempfile
        from pathlib import Path
        from scripts.eval_graph_questions import ROOT, staged_root
        with tempfile.TemporaryDirectory() as temp:
            text = (staged_root(Path("output_runs/run-x/lancedb"), Path(temp)) / "settings.yaml").read_text(encoding="utf-8")
        self.assertIn("db_uri: " + (ROOT / "output_runs/run-x/lancedb").resolve().as_posix(), text)
        self.assertNotIn('"prompts/', text)
        self.assertIn((ROOT / "prompts").as_posix() + "/local_search_system_prompt.txt", text)
        self.assertNotIn("api_key: sk-", text)  # keys stay as ${VAR} references

    def test_model_option_swaps_only_the_query_model(self):
        import re
        import tempfile
        from pathlib import Path
        from scripts.eval_graph_questions import ROOT, staged_root
        original = re.findall(r"(?m)^\s*model:.*$", (ROOT / "settings.yaml").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temp:
            text = (staged_root(None, Path(temp), "vendor/test-model") / "settings.yaml").read_text(encoding="utf-8")
        models = re.findall(r"(?m)^\s*model:.*$", text)
        self.assertEqual(len(models), len(original))
        self.assertEqual(sum("vendor/test-model" in m for m in models), 1)
        self.assertEqual(sum(a != b for a, b in zip(models, original)), 1)  # every other model line is untouched

    def test_no_answer_scores_zero(self):
        self.assertEqual(score(CASE, None)["topics_covered"], 0)


if __name__ == "__main__":
    unittest.main()
