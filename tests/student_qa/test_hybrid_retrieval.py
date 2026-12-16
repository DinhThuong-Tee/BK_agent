from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from app.skill_runtime.student_qa.regulations.embedding_index import build_index
from app.skill_runtime.student_qa.regulations.hybrid_retrieval import HybridRegulationRetriever
from app.skill_runtime.student_qa.regulations.retrieval import Passage, RetrievedPassage


def unit(first: float, second: float = 0) -> np.ndarray:
    vector = np.zeros(384, dtype=np.float32)
    vector[:2] = (first, second)
    return vector / np.linalg.norm(vector)


class FakeBM25:
    def __init__(self):
        self.passages = [Passage(pid, pid + ".md", "Mục", pid, Counter(), set())
                         for pid in "ABCD"]
        self.results = [RetrievedPassage(passage, score) for passage, score in
                        zip(self.passages, (100, 90, 80, 70))]

    def search(self, question, limit):
        return self.results[:limit]


class FakeEmbedding:
    dimension = 384

    def __init__(self, fail=False):
        self.fail = fail

    def encode_passages(self, texts):
        vectors = {"A": unit(0, 1), "B": unit(.8, .6),
                   "C": unit(1, 0), "D": unit(.2, .98)}
        return np.stack([vectors[text] for text in texts])

    def encode_query(self, question):
        if self.fail:
            raise RuntimeError("embedding unavailable")
        return unit(1, 0)


class HybridRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.path = Path(self.temp.name) / "index.npz"
        self.bm25 = FakeBM25()

    def tearDown(self):
        self.temp.cleanup()

    def test_disabled_mode_does_not_load_index_or_model(self):
        hybrid = HybridRegulationRetriever(self.bm25, self.path)
        self.assertEqual(hybrid.search("question", 3), self.bm25.search("question", 3))
        self.assertIsNone(hybrid._index)
        self.assertIsNone(hybrid._embedder)

    def test_missing_and_corrupt_index_fall_back_to_exact_bm25(self):
        for corrupt in (False, True):
            with self.subTest(corrupt=corrupt):
                if corrupt:
                    self.path.write_bytes(b"broken")
                hybrid = HybridRegulationRetriever(self.bm25, self.path, enabled=True)
                self.assertEqual(hybrid.search("question", 3), self.bm25.search("question", 3))

    def test_missing_model_and_embedding_error_fall_back_to_bm25(self):
        build_index(self.path, self.bm25.passages, FakeEmbedding())
        for kwargs in ({"model_dir": Path(self.temp.name) / "missing"},
                       {"embedder": FakeEmbedding(fail=True)}):
            with self.subTest(kwargs=kwargs):
                hybrid = HybridRegulationRetriever(self.bm25, self.path, enabled=True, **kwargs)
                self.assertEqual(hybrid.search("question", 3), self.bm25.search("question", 3))

    def test_rrf_uses_ranks_not_bm25_score_scale(self):
        model = FakeEmbedding()
        build_index(self.path, self.bm25.passages, model)
        hybrid = HybridRegulationRetriever(self.bm25, self.path, enabled=True,
                                           rrf_k=20, embedder=model)
        results = hybrid.search("question", 4)
        self.assertEqual(results[0].passage.id, "C")
        self.assertTrue(all(item.score_kind == "rrf" for item in results))
        self.assertTrue(all(0 < item.score < 1 for item in results))
        self.assertEqual(self.bm25.search("question", 1)[0].passage.id, "A")

    def test_bm25_first_passage_stays_when_fusion_would_drop_it(self):
        model = FakeEmbedding()
        build_index(self.path, self.bm25.passages, model)
        hybrid = HybridRegulationRetriever(self.bm25, self.path, enabled=True,
                                           rrf_k=20, embedder=model)
        # Fused order is C, B, A, D; BM25's first passage A would miss a top two.
        self.assertEqual([item.passage.id for item in hybrid.search("question", 2)], ["A", "C"])
        # Already in the top: the fused order is untouched.
        self.assertEqual([item.passage.id for item in hybrid.search("question", 4)], ["C", "B", "A", "D"])

    def test_a_failed_load_is_not_retried_on_every_question(self):
        """Skills review 2026-12-08: a missing model re-read the index and started a new failing rebuild on every
        question. After a failure, questions use BM25 for the cooldown without touching the index again."""
        from unittest.mock import patch
        from app.skill_runtime.student_qa.regulations import embedding_index, hybrid_retrieval
        hybrid = HybridRegulationRetriever(self.bm25, self.path, enabled=True, auto_build=True,
                                           model_dir=Path(self.temp.name) / "missing")
        with patch.object(embedding_index, "load_index", wraps=embedding_index.load_index) as load:
            self.assertEqual(hybrid.search("question", 3), self.bm25.search("question", 3))
            if hybrid._rebuild_thread is not None:
                hybrid._rebuild_thread.join(30)
            self.assertIsNotNone(hybrid._failed_at)
            reads = load.call_count
            thread = hybrid._rebuild_thread
            for _ in range(3):
                self.assertEqual(hybrid.search("question", 3), self.bm25.search("question", 3))
            self.assertEqual(load.call_count, reads)
            self.assertIs(hybrid._rebuild_thread, thread)
            # Past the cooldown it tries again.
            hybrid._failed_at -= hybrid_retrieval.REBUILD_COOLDOWN_SECONDS + 1
            hybrid.search("question", 3)
            self.assertGreater(load.call_count, reads)


if __name__ == "__main__":
    unittest.main()
