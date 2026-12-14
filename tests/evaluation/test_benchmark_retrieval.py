import random
import unittest

from scripts.benchmark_retrieval import bootstrap_ci, holm, mcnemar_exact, percentile, score_ranking, summarise


def ref(source_id, section):
    return {"source_id": source_id, "section": section}


class ScoreRankingTest(unittest.TestCase):
    labels = [ref("qd5445-2025", "Điều 10"), ref("S026", "Giới hạn tín chỉ")]

    def test_first_rank_and_ndcg(self):
        found = [ref("x", "y"), ref("qd5445-2025", "Điều 10 — QĐ 5445"), ref("qd5445-2025", "Điều 10 (tiếp)"),
                 ref("S026", "Giới hạn tín chỉ")]
        scores = score_ranking(self.labels, found, 6)
        self.assertEqual(scores["first_rank"], 2)
        self.assertEqual(scores["hit@1"], 0.0)
        self.assertEqual(scores["hit@3"], 1.0)
        self.assertEqual(scores["mrr@k"], 0.5)
        self.assertEqual(scores["recall@k"], 1.0)
        # Gains at ranks 2 and 4 (the repeat at rank 3 adds nothing); ideal gains at ranks 1 and 2.
        self.assertAlmostEqual(scores["ndcg@k"], (1 / 1.5849625 + 1 / 2.3219281) / (1 + 1 / 1.5849625), places=5)

    def test_whole_word_section_and_cut_to_k(self):
        found = [ref("qd5445-2025", "Điều 100"), ref("x", "y"), ref("qd5445-2025", "Điều 10")]
        self.assertEqual(score_ranking(self.labels, found, 2)["hit@k"], 0.0)
        self.assertEqual(score_ranking(self.labels, found, 3)["first_rank"], 3)

    def test_duplicate_labels_count_once(self):
        scores = score_ranking([ref("a", "b"), ref("a", "b")], [ref("a", "b")], 6)
        self.assertEqual(scores["recall@k"], 1.0)
        self.assertEqual(scores["ndcg@k"], 1.0)


class StatisticsTest(unittest.TestCase):
    def test_percentile(self):
        self.assertEqual(percentile([1, 2, 3, 4], 0.5), 2.5)
        self.assertIsNone(percentile([], 0.5))

    def test_mcnemar_exact(self):
        result = mcnemar_exact([True] * 8 + [False] * 2, [False] * 8 + [True] * 2)
        self.assertEqual((result["only_a"], result["only_b"]), (8, 2))
        self.assertAlmostEqual(result["p"], 2 * (1 + 10 + 45) / 1024)
        self.assertEqual(mcnemar_exact([True], [True])["p"], 1.0)

    def test_holm(self):
        self.assertEqual(holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])

    def test_bootstrap_ci_brackets_mean(self):
        low, high = bootstrap_ci([0, 1] * 50, resamples=500, rng=random.Random(1))
        self.assertLess(low, 0.5)
        self.assertGreater(high, 0.5)

    def test_summarise(self):
        def row(cat, a_hit, b_hit, labels=True, returned=1):
            results = {m: {"hit@1": h, "hit@3": h, "hit@k": h, "recall@k": h, "mrr@k": h, "ndcg@k": h,
                           "latency_ms": 5.0, "returned": returned} for m, h in (("a", a_hit), ("b", b_hit))}
            return {"category": cat, "labels": [ref("s", "x")] if labels else [], "unanswerable": not labels,
                    "results": results}
        rows = [row("x", 1.0, 0.0), row("x", 1.0, 1.0), row("y", 0.0, 0.0), row("z", 0, 0, labels=False, returned=0)]
        summary = summarise(rows, ["a", "b"], resamples=100, seed=1)
        self.assertEqual(summary["labelled"], 3)
        self.assertAlmostEqual(summary["methods"]["a"]["hit@k"]["mean"], 2 / 3)
        self.assertEqual(summary["methods"]["a"]["empty_on_unanswerable"], 1.0)
        self.assertEqual(summary["by_category"]["x"], {"count": 2, "a": 1.0, "b": 0.5})
        self.assertEqual(summary["mcnemar_hit@k"][0]["only_a"], 1)


if __name__ == "__main__":
    unittest.main()
