from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.skill_runtime.student_qa.regulations.embedding_model import (
    DEFAULT_MODEL_DIR, EmbeddingModelError, LocalE5Embedding, verify_model_sha256,
)


class LocalE5EmbeddingTests(unittest.TestCase):
    def test_query_and_passage_prefixes(self):
        self.assertEqual(LocalE5Embedding.query_text("hỏi"), "query: hỏi")
        self.assertEqual(LocalE5Embedding.passage_text("nguồn"), "passage: nguồn")

    def test_model_checksum_rejects_corrupt_file(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "model.onnx"
            path.write_bytes(b"wrong model")
            with self.assertRaisesRegex(EmbeddingModelError, "SHA-256"):
                verify_model_sha256(path)

    @unittest.skipUnless((DEFAULT_MODEL_DIR / "model.onnx").is_file(), "Local E5 model is optional")
    def test_local_model_normalizes_vectors_and_prefers_related_text(self):
        import numpy as np

        model = LocalE5Embedding()
        question = model.encode_query("Thủ tục xin bảo lưu kết quả học tập là gì?")
        loaded_session = model._session
        related, unrelated = model.encode_passages([
            "Sinh viên muốn bảo lưu kết quả học tập cần nộp đơn theo quy định của trường.",
            "Thời tiết hôm nay có mưa và nhiệt độ giảm vào buổi chiều.",
        ])
        self.assertAlmostEqual(float(np.linalg.norm(question)), 1.0, places=5)
        self.assertAlmostEqual(float(np.linalg.norm(related)), 1.0, places=5)
        self.assertAlmostEqual(float(np.linalg.norm(unrelated)), 1.0, places=5)
        self.assertGreater(float(question @ related), float(question @ unrelated) + 0.01)
        self.assertIs(model._session, loaded_session)

    @unittest.skipUnless((DEFAULT_MODEL_DIR / "tokenizer.json").is_file(), "Local E5 model is optional")
    def test_tokenizer_truncates_to_512(self):
        model = LocalE5Embedding()
        long_text = "điều kiện bảo lưu " * 500
        self.assertGreater(model.token_count(long_text), 512)
        model._load()
        encoded = model._tokenizer.encode(model.passage_text(long_text))
        self.assertEqual(len(encoded.ids), 512)


if __name__ == "__main__":
    unittest.main()
