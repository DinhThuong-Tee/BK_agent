from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from app.skill_runtime.student_qa.regulations.embedding_index import EmbeddingIndexError, build_index, load_index
from app.skill_runtime.student_qa.regulations.retrieval import Passage


def passage(pid: str, text: str) -> Passage:
    return Passage(id=pid, source=pid + ".md", section="Mục", text=text,
                   terms=Counter(), entities=set())


class FakeEmbedding:
    dimension = 384

    def __init__(self):
        self.calls = []

    def encode_passages(self, texts):
        self.calls.extend(texts)
        vectors = np.zeros((len(texts), self.dimension), dtype=np.float32)
        for row, text in enumerate(texts):
            vectors[row, len(text) % self.dimension] = 1
        return vectors


class EmbeddingIndexTests(unittest.TestCase):
    def test_reuses_unchanged_vectors_and_removes_deleted_passage(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "index.npz"
            old = [passage("a", "Nội dung thứ nhất"), passage("b", "Nội dung thứ hai")]
            model = FakeEmbedding()
            first = build_index(path, old, model)
            self.assertEqual((first.encoded, first.reused), (2, 0))
            self.assertEqual(len(model.calls), 2)

            unchanged = build_index(path, old, model)
            self.assertFalse(unchanged.changed)
            self.assertEqual(len(model.calls), 2)

            remaining = [old[0]]
            result = build_index(path, remaining, model)
            self.assertEqual((result.encoded, result.reused), (0, 1))
            self.assertEqual(load_index(path, remaining).ids, ("a",))
            self.assertEqual(len(model.calls), 2)

    def test_changed_chunk_is_reencoded_and_stale_index_rejected(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "index.npz"
            model = FakeEmbedding()
            old = [passage("a", "Nội dung cũ")]
            changed = [passage("a", "Nội dung mới cần lập chỉ mục")]
            build_index(path, old, model)
            with self.assertRaisesRegex(EmbeddingIndexError, "stale"):
                load_index(path, changed)
            result = build_index(path, changed, model)
            self.assertEqual((result.encoded, result.reused), (1, 0))
            self.assertEqual(load_index(path, changed).ids, ("a",))

    def test_corrupt_index_is_rejected(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "index.npz"
            path.write_bytes(b"not an index")
            with self.assertRaises(EmbeddingIndexError):
                load_index(path, [])


if __name__ == "__main__":
    unittest.main()
