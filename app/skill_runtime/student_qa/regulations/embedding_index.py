"""Small, explicit-on-build vector index for regulation passages."""

from __future__ import annotations

import hashlib
import json
import tempfile
from zipfile import BadZipFile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.core.files import put_in_place
from app.core.paths import CORPUS
from app.skill_runtime.student_qa.regulations.embedding_model import LocalE5Embedding, MODEL_REVISION, MODEL_SHA256
from app.skill_runtime.student_qa.regulations.retrieval import Passage


DEFAULT_INDEX_PATH = CORPUS / ".cache" / "embeddings" / "regulations.npz"
INDEX_VERSION = 1


class EmbeddingIndexError(RuntimeError):
    """The local vector index cannot be trusted for the current corpus."""


@dataclass(frozen=True)
class EmbeddingIndex:
    ids: tuple[str, ...]
    hashes: tuple[str, ...]
    vectors: np.ndarray


@dataclass(frozen=True)
class BuildResult:
    count: int
    reused: int
    encoded: int
    changed: bool


def passage_hash(passage: Passage) -> str:
    data = json.dumps([passage.id, passage.source, passage.section, passage.text],
                      ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _read_index(path: Path) -> EmbeddingIndex:
    try:
        with np.load(path, allow_pickle=False) as data:
            if set(data.files) != {"version", "revision", "model_sha256", "ids", "hashes", "vectors"}:
                raise EmbeddingIndexError("Unexpected vector index fields")
            if (int(data["version"].item()) != INDEX_VERSION
                    or str(data["revision"].item()) != MODEL_REVISION
                    or str(data["model_sha256"].item()) != MODEL_SHA256):
                raise EmbeddingIndexError("Vector index model/version mismatch")
            ids = tuple(str(value) for value in data["ids"])
            hashes = tuple(str(value) for value in data["hashes"])
            vectors = np.asarray(data["vectors"], dtype=np.float32)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, EOFError, BadZipFile) as exc:
        raise EmbeddingIndexError("Vector index is missing or corrupt") from exc
    if (len(ids) != len(hashes) or len(ids) != len(set(ids))
            or vectors.shape != (len(ids), LocalE5Embedding.dimension)
            or not np.all(np.isfinite(vectors))):
        raise EmbeddingIndexError("Vector index has invalid shape or values")
    if len(ids) and not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-4):
        raise EmbeddingIndexError("Vector index contains unnormalized vectors")
    return EmbeddingIndex(ids, hashes, vectors)


def load_index(path: Path, passages: list[Passage]) -> EmbeddingIndex:
    index = _read_index(path)
    if index.ids != tuple(passage.id for passage in passages) or index.hashes != tuple(
            passage_hash(passage) for passage in passages):
        raise EmbeddingIndexError("Vector index is stale for the current corpus")
    return index


def build_index(path: Path, passages: list[Passage], embedder: LocalE5Embedding) -> BuildResult:
    """Rebuild atomically, reusing unchanged vectors and dropping removed passages."""
    ids = tuple(passage.id for passage in passages)
    hashes = tuple(passage_hash(passage) for passage in passages)
    try:
        previous = _read_index(path)
        previous_valid = True
    except EmbeddingIndexError:
        previous = EmbeddingIndex((), (), np.empty((0, embedder.dimension), dtype=np.float32))
        previous_valid = False
    if previous_valid and previous.ids == ids and previous.hashes == hashes:
        return BuildResult(len(ids), len(ids), 0, False)
    reusable = {(pid, digest): vector for pid, digest, vector in
                zip(previous.ids, previous.hashes, previous.vectors)}
    missing = [passage for passage, digest in zip(passages, hashes)
               if (passage.id, digest) not in reusable]
    encoded = embedder.encode_passages([passage.text for passage in missing])
    if encoded.shape != (len(missing), embedder.dimension):
        raise EmbeddingIndexError("Embedding model returned the wrong vector shape")
    fresh = {key: vector for key, vector in zip(
        ((passage.id, passage_hash(passage)) for passage in missing), encoded)}
    vectors = np.asarray([reusable.get((pid, digest), fresh.get((pid, digest)))
                          for pid, digest in zip(ids, hashes)], dtype=np.float32)
    if not ids:
        vectors = np.empty((0, embedder.dimension), dtype=np.float32)
    if not np.all(np.isfinite(vectors)) or (len(ids) and not np.allclose(
            np.linalg.norm(vectors, axis=1), 1, atol=1e-4)):
        raise EmbeddingIndexError("Embedding model returned invalid vectors")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".npz", delete=False) as stream:
            temporary = Path(stream.name)
            np.savez_compressed(stream, version=INDEX_VERSION, revision=MODEL_REVISION,
                                model_sha256=MODEL_SHA256, ids=np.asarray(ids),
                                hashes=np.asarray(hashes), vectors=vectors)
        put_in_place(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return BuildResult(len(ids), len(ids) - len(missing), len(missing), True)
