"""Opt-in local multilingual E5 embeddings; loading never downloads files."""

from __future__ import annotations

import hashlib
import time
from pathlib import Path
from threading import Lock

from app.core.paths import HOME


MODEL_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
MODEL_SHA256 = "ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665"
DEFAULT_MODEL_DIR = (HOME / ".cache" / "embeddings" / "models"
                     / "multilingual-e5-small" / MODEL_REVISION / "onnx")


# After a failed load (missing file, out of memory, onnxruntime "Fail") the model is not tried again for this long:
# each question re-hashed the 470 MB file and re-created the ONNX session (review F013).
LOAD_RETRY_SECONDS = 300


class EmbeddingModelError(RuntimeError):
    """The approved local model is missing, corrupt, or cannot run."""


def verify_model_sha256(path: Path) -> None:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise EmbeddingModelError("The local E5 model is missing or unreadable") from exc
    if digest.hexdigest() != MODEL_SHA256:
        raise EmbeddingModelError("The local E5 model failed SHA-256 verification")


class LocalE5Embedding:
    """Mean-pool and L2-normalize E5 vectors using the approved ONNX export."""

    dimension = 384

    def __init__(self, model_dir: Path = DEFAULT_MODEL_DIR) -> None:
        self.model_dir = Path(model_dir)
        self._lock = Lock()
        self._session = None
        self._tokenizer = None
        self._verified = False      # the SHA-256 check passed once; a retry after a session error skips it
        self._failed_at: float | None = None

    @staticmethod
    def query_text(question: str) -> str:
        return "query: " + question

    @staticmethod
    def passage_text(passage: str) -> str:
        return "passage: " + passage

    def _load(self) -> None:
        if self._session is not None:
            return
        with self._lock:
            if self._session is not None:
                return
            if self._failed_at is not None and time.monotonic() - self._failed_at < LOAD_RETRY_SECONDS:
                raise EmbeddingModelError("The local E5 model could not be loaded (not retried yet)")
            try:
                import onnxruntime as ort
                from tokenizers import Tokenizer

                model_path = self.model_dir / "model.onnx"
                if not self._verified:
                    verify_model_sha256(model_path)
                    self._verified = True
                tokenizer = Tokenizer.from_file(str(self.model_dir / "tokenizer.json"))
                tokenizer.enable_truncation(max_length=512)
                tokenizer.enable_padding(pad_id=0, pad_token="<pad>")
                session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
            except Exception as exc:  # onnxruntime raises its own Fail/InvalidGraph types
                self._failed_at = time.monotonic()
                raise EmbeddingModelError("The local E5 model could not be loaded") from exc
            self._failed_at = None
            self._tokenizer = tokenizer
            self._session = session

    def retry_now(self) -> None:
        """Its files have just been put in place."""
        self._failed_at = None

    def token_count(self, text: str) -> int:
        """Count tokens before truncation, including special tokens and E5 prefix."""
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(self.model_dir / "tokenizer.json"))
        return len(tokenizer.encode(self.passage_text(text)).ids)

    def _encode(self, texts: list[str]) -> "object":
        import numpy as np

        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        self._load()
        encodings = self._tokenizer.encode_batch(texts)
        inputs = {
            "input_ids": np.asarray([item.ids for item in encodings], dtype=np.int64),
            "attention_mask": np.asarray([item.attention_mask for item in encodings], dtype=np.int64),
            "token_type_ids": np.asarray([item.type_ids for item in encodings], dtype=np.int64),
        }
        try:
            hidden = self._session.run(["last_hidden_state"], inputs)[0]
        except Exception as exc:
            raise EmbeddingModelError("The local E5 model could not encode text") from exc
        mask = inputs["attention_mask"][..., None]
        vectors = (hidden * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        if not np.all(np.isfinite(norms)) or np.any(norms == 0):
            raise EmbeddingModelError("The local E5 model returned invalid vectors")
        return (vectors / norms).astype(np.float32)

    def encode_query(self, question: str) -> "object":
        return self._encode([self.query_text(question)])[0]

    def encode_passages(self, passages: list[str]) -> "object":
        import numpy as np

        if not passages:
            return self._encode([])
        batches = [self._encode([self.passage_text(text) for text in passages[start:start + 16]])
                   for start in range(0, len(passages), 16)]
        return np.concatenate(batches)
