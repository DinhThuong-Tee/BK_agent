"""Download the embedding models compared by scripts/benchmark_embeddings.py (free, from huggingface.co).

Each file is pinned to one commit and, for the model weights and tokenizer, checked against its SHA-256. The files go to
.cache/embeddings/bench/models/<name>/, apart from the app's own model; the app never reads them.

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_embedding_models.py [--only e5-base,e5-large,bge-m3]
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = ROOT / ".cache" / "embeddings" / "bench" / "models"
# name: (repository, commit, {file under onnx/: first 12 hex digits of its SHA-256})
MODELS = {
    "e5-base": ("intfloat/multilingual-e5-base", "d128750597153bb5987e10b1c3493a34e5a4502a",
                {"model.onnx": "84a4d426f7e8", "tokenizer.json": "62c24cdc13d4"}),
    "e5-large": ("intfloat/multilingual-e5-large", "3d7cfbdacd47fdda877c5cd8a79fbcc4f2a574f3",
                 {"model.onnx": "bb5a52503a3e", "model.onnx_data": "0cf1883fee81", "tokenizer.json": "62c24cdc13d4"}),
    "bge-m3": ("BAAI/bge-m3", "5617a9f61b028005a4858fdac845db406aefb181",
               {"model.onnx": "f84251230831", "model.onnx_data": "1eebfb28493f",
                "Constant_7_attr__value": "", "tokenizer.json": "6710678b1267"}),
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1 << 22):
            digest.update(block)
    return digest.hexdigest()


def fetch(name: str) -> None:
    repository, revision, files = MODELS[name]
    folder = MODELS_DIR / name
    folder.mkdir(parents=True, exist_ok=True)
    for file, expected in files.items():
        target = folder / file
        if target.is_file():
            continue
        part = target.with_name(target.name + ".part")
        request = urllib.request.Request(f"https://huggingface.co/{repository}/resolve/{revision}/onnx/{file}")
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as stream:
            while block := response.read(1 << 22):
                stream.write(block)
        found = sha256(part)
        if expected and not found.startswith(expected):
            part.unlink()
            raise SystemExit(f"{name}/{file}: SHA-256 {found[:12]} is not the pinned {expected}")
        part.replace(target)
        print(f"{name}/{file} {target.stat().st_size / 1e6:.1f} MB sha256 {found[:12]}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default=",".join(MODELS))
    names = parser.parse_args().only.split(",")
    if unknown := set(names) - set(MODELS):
        parser.error(f"unknown model: {', '.join(sorted(unknown))}")
    for name in names:
        fetch(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
