"""Free, offline comparison of embedding models for regulation retrieval (docs/thesis_revision_plan.md, B1).

Questions: does the small E5 model hold the vector side back, does its 512-token limit (828 of 2657 sections are
longer), do the domain rules, and does a weighted sum of scores beat reciprocal rank fusion?

Two steps. ``encode`` writes the vectors of one model to .cache/embeddings/bench/ (resumable: a rerun encodes only what
is missing) and never touches the app's own index. ``report`` scores every encoded model.

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_embedding_models.py
    .venv\\Scripts\\python.exe -X utf8 scripts/benchmark_embeddings.py encode --model e5-large [--minutes 9]
    .venv\\Scripts\\python.exe -X utf8 scripts/benchmark_embeddings.py report --tag 20261221

Configurations: ``<model>`` cuts a section at the model's limit, as the app does; ``<model>+w`` adds a second window with
the last 512 tokens of a longer section and keeps the better of the two similarities (bge-m3 reads 8192 tokens, so it
has no ``+w``). For each: ``vector`` (cosine alone), ``rules`` (cosine with the app's domain rules), ``rrf`` (the app's
fusion with BM25) and ``linear`` (alpha * cosine + (1 - alpha) * BM25, both scaled to 0-1 in the candidate pool).

Fixed before the first result: the main metric is hit@6 on the 182 labelled questions; alpha is chosen from ALPHAS by
hit@6, then MRR, on real + vague only, and checked on the two held-out sets; McNemar tests are Holm-adjusted inside
each family (every vector against e5-small's, every fusion against the app's current one). Added after the e5-small
result was seen, so exploratory: the paired bootstrap interval of the MRR difference.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.benchmark_retrieval import (  # noqa: E402
    POOLED, SETS, bootstrap_ci, holm, load_cases, mcnemar_exact, percentile, score_ranking)

BENCH = ROOT / ".cache" / "embeddings" / "bench"
E5_SMALL = ROOT / ".cache/embeddings/models/multilingual-e5-small/614241f622f53c4eeff9890bdc4f31cfecc418b3/onnx"
# name: (folder, token limit, pooling, query prefix, passage prefix)
MODELS = {
    "e5-small": (E5_SMALL, 512, "mean", "query: ", "passage: "),
    "e5-base": (BENCH / "models/e5-base", 512, "mean", "query: ", "passage: "),
    "e5-large": (BENCH / "models/e5-large", 512, "mean", "query: ", "passage: "),
    "bge-m3": (BENCH / "models/bge-m3", 8192, "cls", "", ""),
}
TUNING, HELD_OUT = ("real", "vague"), ("holdout", "vague_holdout")
ALPHAS = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
POOL = 24
K = 6


# ---------- encoding ----------

class Encoder:
    def __init__(self, name: str, threads: int = 0):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.name = name
        folder, self.limit, self.pooling, self.query_prefix, self.passage_prefix = MODELS[name]
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self.session = ort.InferenceSession(str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"])
        self.inputs = {item.name for item in self.session.get_inputs()}

    def ids(self, text: str) -> list[int]:
        return self.tokenizer.encode(text).ids

    def windows(self, text: str) -> list[list[int]]:
        """The section cut at the limit, then (only when it is longer) its last ``limit`` tokens."""
        return token_windows(self.ids(self.passage_prefix + text), self.limit, len(self.ids(self.passage_prefix)) - 1)

    def run(self, batch: list[list[int]]) -> np.ndarray:
        width = max(map(len, batch))
        ids = np.ones((len(batch), width), dtype=np.int64)  # 1 = <pad> of XLM-RoBERTa
        mask = np.zeros_like(ids)
        for row, tokens in enumerate(batch):
            ids[row, :len(tokens)], mask[row, :len(tokens)] = tokens, 1
        feed = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        hidden = self.session.run(None, {key: value for key, value in feed.items() if key in self.inputs})[0]
        pooled = hidden[:, 0] if self.pooling == "cls" else (
            (hidden * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True))
        return (pooled / np.linalg.norm(pooled, axis=1, keepdims=True)).astype(np.float32)

    def query(self, text: str) -> np.ndarray:
        return self.run([self.ids(self.query_prefix + text)[:self.limit]])[0]


def token_windows(ids: list[int], limit: int, head: int) -> list[list[int]]:
    """``head``: how many first tokens (<s> and the prefix) every window starts with; every window ends with </s>."""
    if len(ids) <= limit:
        return [ids]
    return [[*ids[:limit - 1], ids[-1]], [*ids[:head], *ids[-(limit - head):]]]


def key_of(tokens: list[int]) -> str:
    return hashlib.sha256(np.asarray(tokens, dtype=np.int64).tobytes()).hexdigest()


def store_of(name: str) -> dict[str, np.ndarray]:
    found: dict[str, np.ndarray] = {}
    for path in sorted((BENCH / "vectors" / name).glob("*.npz")):
        with np.load(path, allow_pickle=False) as data:
            found.update(zip((str(key) for key in data["keys"]), data["vectors"]))
    return found


def save_part(name: str, keys: list[str], vectors: list[np.ndarray]) -> None:
    folder = BENCH / "vectors" / name
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / f"{time.time_ns()}.tmp"
    with part.open("wb") as stream:
        np.savez(stream, keys=np.asarray(keys), vectors=np.asarray(vectors, dtype=np.float32))
    part.replace(part.with_suffix(".npz"))


def encode(name: str, minutes: float, batch_tokens: int) -> int:
    """Encode what is missing; 0 when the model is complete, 3 when the time ran out first."""
    from app.core.settings import AppSettings
    from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever

    encoder = Encoder(name)
    passages = LinearGraphRetriever(AppSettings().input_dir).passages
    done = store_of(name)
    todo = {key_of(tokens): tokens for passage in passages for tokens in encoder.windows(passage.text)}
    todo = sorted(((key, tokens) for key, tokens in todo.items() if key not in done), key=lambda item: len(item[1]))
    total, started, finished, tokens_done = len(todo), time.perf_counter(), 0, 0
    while todo and time.perf_counter() - started < minutes * 60:
        keys, vectors, checkpoint = [], [], time.perf_counter()
        while todo and time.perf_counter() - checkpoint < 45:
            batch = [todo.pop()]  # longest first: neighbours have the same length, so little padding
            while todo and (len(batch) + 1) * len(batch[0][1]) <= batch_tokens:
                batch.append(todo.pop())
            vectors.extend(encoder.run([tokens for _, tokens in batch]))
            keys.extend(key for key, _ in batch)
            tokens_done += sum(len(tokens) for _, tokens in batch)
        save_part(name, keys, vectors)
        finished += len(keys)
        spent = time.perf_counter() - started
        print(f"{name}: {finished}/{total} windows, {tokens_done / spent:.0f} tokens/s, {spent:.0f} s", flush=True)
    return 3 if todo else 0


# ---------- ranking ----------

class BestWindow:
    """Stands in for the vector matrix of the app's index: ``self @ query`` is each section's best window."""

    def __init__(self, first: np.ndarray, second: np.ndarray):
        self.first, self.second, self.shape = first, second, first.shape

    def __matmul__(self, query: np.ndarray) -> np.ndarray:
        return np.maximum(self.first @ query, self.second @ query)


def rule_similarities(bm25, ids: tuple, similarities: np.ndarray, question: str) -> np.ndarray:
    """The app's vector-side rules (HybridRegulationRetriever.search); ``report`` checks that the RRF built on this
    copy ranks exactly like the app. The rule for the student's own cohort is for chat turns only and is left out."""
    from app.skill_runtime.student_qa.regulations import hybrid_retrieval as hybrid

    sources = [bm25.passage_by_id[pid].source for pid in ids]
    factor = np.ones(len(ids), dtype=np.float32)
    if not hybrid.names_postgrad(question):
        factor[[source.startswith(hybrid.POSTGRAD_SOURCE) for source in sources]] *= hybrid.POSTGRAD_WEIGHT
    if bm25.engineer_only and not hybrid.names_engineer(question):
        factor[[pid in bm25.engineer_only for pid in ids]] *= hybrid.POSTGRAD_WEIGHT
    factor[[hybrid.OUTSIDE_MARKER in source for source in sources]] *= hybrid.OUTSIDE_VECTOR_WEIGHT
    ruled = np.where(similarities > 0, similarities * factor, similarities)
    ruled[[hybrid.misses_old_cohort(bm25.old_cohorts.get(pid), question) for pid in ids]] = -np.inf
    return ruled


class Lexical:
    """BM25 with the attributes the rules need, and its top list per question (computed once)."""

    def __init__(self, retriever):
        self.retriever = retriever
        self.passage_by_id = {passage.id: passage for passage in retriever.passages}
        self.old_cohorts = getattr(retriever, "old_cohorts", {})
        self.engineer_only = getattr(retriever, "engineer_only_ids", frozenset())
        self._cache: dict[str, list[tuple[str, float]]] = {}
        self._found: dict[tuple[str, int], list] = {}

    def __getattr__(self, name: str):
        """Everything else the app's hybrid retriever reads from its BM25 side."""
        return getattr(self.__dict__["retriever"], name)

    def search(self, question: str, limit: int) -> list:
        """BM25 does not depend on the vectors, so one search per question serves every configuration."""
        if (question, limit) not in self._found:
            self._found[question, limit] = self.retriever.search(question, limit)
        return self._found[question, limit]

    def top(self, question: str) -> list[tuple[str, float]]:
        """After the old-cohort rule, as the app does before it fuses."""
        from app.skill_runtime.student_qa.regulations.hybrid_retrieval import misses_old_cohort

        if question not in self._cache:
            found = [(item.passage.id, float(item.score)) for item in self.search(question, POOL)]
            kept = [item for item in found if not misses_old_cohort(self.old_cohorts.get(item[0]), question)]
            self._cache[question] = kept or found
        return self._cache[question]


def keep_first(chosen: list[str], first: str, k: int) -> list[str]:
    """The app's rule: BM25's first passage always stays."""
    return chosen if first in chosen else [first, *chosen[:k - 1]]


def fuse_rrf(lexical: list, vector: list[str], k: int, constant: int = 60) -> list[str]:
    ranks = {pid: rank for rank, (pid, _) in enumerate(lexical, 1)}
    scores = {pid: 1 / (constant + rank) for pid, rank in ranks.items()}
    for rank, pid in enumerate(vector, 1):
        scores[pid] = scores.get(pid, 0) + 1 / (constant + rank)
    chosen = sorted(scores, key=lambda pid: (-scores[pid], ranks.get(pid, 10 ** 9), pid))[:k]
    return keep_first(chosen, lexical[0][0], k)


def fuse_linear(lexical: list, vector: list[str], similarity: dict[str, float], alpha: float, k: int) -> list[str]:
    """alpha * cosine + (1 - alpha) * BM25 over the union of the two top lists. A passage outside BM25's list has
    lexical score 0; cosines are scaled between the lowest and highest of the pool."""
    words = dict(lexical)
    top = max(words.values()) or 1.0
    pool = list(dict.fromkeys([*words, *vector]))
    values = {pid: similarity[pid] for pid in pool if np.isfinite(similarity[pid])}
    low, high = min(values.values()), max(values.values())
    scale = (high - low) or 1.0
    scores = {pid: alpha * ((values[pid] - low) / scale if pid in values else 0.0)
              + (1 - alpha) * words.get(pid, 0.0) / top for pid in pool}
    order = {pid: position for position, pid in enumerate(pool)}
    return keep_first(sorted(scores, key=lambda pid: (-scores[pid], order[pid]))[:k], lexical[0][0], k)


# ---------- report ----------

def summary(rows: list[dict], name: str, *, resamples: int, seed: int) -> dict:
    out = {}
    for metric in ("hit@1", "hit@3", "hit@k", "mrr@k"):
        values = [row["scores"][name][metric] for row in rows]
        out[metric] = sum(values) / len(values)
        if metric == "hit@k":
            out["ci95"] = bootstrap_ci(values, resamples=resamples, rng=random.Random(f"{seed}:{name}"))
    return out


def choose_alpha(rows: list[dict], config: str) -> float:
    def quality(alpha: float):
        scores = [row["scores"][f"{config}/linear@{alpha}"] for row in rows if row["set"] in TUNING]
        return sum(s["hit@k"] for s in scores), sum(s["mrr@k"] for s in scores), -abs(alpha - 0.5)
    return max(ALPHAS, key=quality)


def family(rows: list[dict], base: str, others: list[str]) -> list[dict]:
    tests = [mcnemar_exact([row["scores"][base]["hit@k"] == 1 for row in rows],
                           [row["scores"][other]["hit@k"] == 1 for row in rows]) for other in others]
    return [{"base": base, "other": other, **test, "p_holm": p}
            for other, test, p in zip(others, tests, holm([test["p"] for test in tests]))]


def mrr_gain(rows: list[dict], base: str, other: str, *, resamples: int, seed: int) -> dict:
    """The mean MRR difference (other - base) over the same questions, with its paired bootstrap interval."""
    gains = [row["scores"][other]["mrr@k"] - row["scores"][base]["mrr@k"] for row in rows]
    return {"base": base, "other": other, "gain": sum(gains) / len(gains),
            "ci95": bootstrap_ci(gains, resamples=resamples, rng=random.Random(f"{seed}:{other}"))}


def report(tag: str, resamples: int, seed: int) -> int:
    from app.core.settings import AppSettings
    from app.skill_runtime.student_qa.regulations.embedding_index import EmbeddingIndex, passage_hash
    from app.skill_runtime.student_qa.regulations.hybrid_retrieval import HybridRegulationRetriever
    from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
    from scripts.source_refs import reference

    retriever = LinearGraphRetriever(AppSettings().input_dir)
    lexical = Lexical(retriever)
    ids = tuple(passage.id for passage in retriever.passages)
    refs = {passage.id: reference(passage.source, passage.section, passage.text) for passage in retriever.passages}
    cases = [case for name in SETS for case in load_cases(name, SETS[name]) if case["labels"]]
    questions = [retriever.restore_diacritics(case["question"]) for case in cases]
    rows = [{"set": case["set"], "id": case["id"], "scores": {}, "top": {}} for case in cases]

    def record(row: dict, case: dict, name: str, found: list[str]) -> None:
        row["top"][name] = found[:K]
        row["scores"][name] = score_ranking(case["labels"], [refs[pid] for pid in found[:K]], K)

    for row, case, question in zip(rows, cases, questions):
        record(row, case, "bm25", [pid for pid, _ in lexical_raw(retriever, question)])
    info, configs = {}, []
    for name in MODELS:
        store = store_of(name)
        if not store:
            continue
        encoder = Encoder(name)
        windows = [encoder.windows(passage.text) for passage in retriever.passages]
        missing = sum(key_of(tokens) not in store for section in windows for tokens in section)
        if missing:
            print(f"{name}: {missing} windows not encoded yet, left out", file=sys.stderr)
            continue
        first = np.asarray([store[key_of(section[0])] for section in windows])
        last = np.asarray([store[key_of(section[-1])] for section in windows])
        timings, queries = [], []
        encoder.query("khởi động")
        for question in questions:
            started = time.perf_counter()
            queries.append(encoder.query(question))
            timings.append((time.perf_counter() - started) * 1000)
        info[name] = {"dimension": int(first.shape[1]), "limit": encoder.limit,
                      "cut_sections": sum(len(section) > 1 for section in windows),
                      "query_ms_p50": percentile(timings, 0.5), "query_ms_p95": percentile(timings, 0.95)}
        variants = {name: first}
        if info[name]["cut_sections"]:
            variants[f"{name}+w"] = BestWindow(first, last)
        for config, matrix in variants.items():
            configs.append(config)
            app = HybridRegulationRetriever(lexical, Path("unused"), enabled=True, embedder=object())
            app._index = EmbeddingIndex(ids, tuple(passage_hash(p) for p in retriever.passages), matrix)
            for row, case, question, query in zip(rows, cases, questions, queries):
                raw = matrix @ query
                record(row, case, f"{config}/vector", [ids[i] for i in np.argsort(-raw, kind="stable")[:K]])
                ruled = rule_similarities(lexical, ids, raw, question)
                order = [ids[i] for i in np.argsort(-ruled, kind="stable")[:POOL]]
                record(row, case, f"{config}/rules", order)
                words = lexical.top(question)
                record(row, case, f"{config}/rrf", fuse_rrf(words, order, K))
                app._embedder = type("Fixed", (), {"encode_query": staticmethod(lambda _question, q=query: q)})
                expected = [item.passage.id for item in app.search(question, K)]
                if row["top"][f"{config}/rrf"] != expected:
                    raise SystemExit(f"{config}: the copied fusion differs from the app on {row['set']}/{row['id']}")
                similarity = dict(zip(ids, ruled.tolist()))
                for alpha in ALPHAS:
                    record(row, case, f"{config}/linear@{alpha}", fuse_linear(words, order, similarity, alpha, K))
        del encoder
    chosen = {config: choose_alpha(rows, config) for config in configs}
    groups = {"pooled": [row for row in rows if row["set"] in POOLED],
              "held_out": [row for row in rows if row["set"] in HELD_OUT],
              **{name: [row for row in rows if row["set"] == name] for name in SETS}}
    names = ["bm25", *(f"{config}/{kind}" for config in configs for kind in
                       ("vector", "rules", "rrf", f"linear@{chosen[config]}"))]
    vectors = [f"{config}/vector" for config in configs if config != "e5-small"]
    fusions = [name for name in names if "/rrf" in name or "/linear" in name]
    result = {
        "schema_version": 1, "created": time.strftime("%Y-%m-%d %H:%M"), "k": K, "passages": len(ids),
        "models": info, "alpha": chosen,
        "summaries": {group: {name: summary(members, name, resamples=resamples, seed=seed) for name in names}
                      for group, members in groups.items()},
        "alpha_grid": {config: {str(alpha): {group: statistics.mean(
            row["scores"][f"{config}/linear@{alpha}"]["hit@k"] for row in groups[group])
            for group in ("pooled", "held_out")} for alpha in ALPHAS} for config in configs},
        "mcnemar": {"vector": family(groups["pooled"], "e5-small/vector", vectors),
                    "fusion": family(groups["pooled"], "e5-small/rrf", [n for n in fusions if n != "e5-small/rrf"])},
        "mrr_gain": {group: [mrr_gain(groups[group], "e5-small/rrf", name, resamples=resamples, seed=seed)
                             for name in ["bm25", *fusions] if name != "e5-small/rrf"]
                     for group in ("pooled", "held_out")},
        "cases": rows,
    }
    out = ROOT / "reports" / "eval_runs"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"benchmark_embeddings_{tag}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    text = markdown(result)
    (out / f"benchmark_embeddings_{tag}.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


def lexical_raw(retriever, question: str) -> list[tuple[str, float]]:
    return [(item.passage.id, item.score) for item in retriever.search(question, K)]


def markdown(result: dict) -> str:
    sums, order = result["summaries"], ["real", "holdout", "vague", "vague_holdout", "corpus"]
    lines = [f"# So sánh mô hình nhúng ({result['created']})", "",
             f"{result['passages']} mục; k = {result['k']}; không gọi API trả phí. α chọn trên real + vague.", "",
             "| Mô hình | Số chiều | Giới hạn token | Mục bị cắt | Mã hóa câu hỏi P50 / P95 (ms) |", "|---|---|---|---|---|"]
    for name, item in result["models"].items():
        lines.append(f"| {name} | {item['dimension']} | {item['limit']} | {item['cut_sections']} | "
                     f"{item['query_ms_p50']:.0f} / {item['query_ms_p95']:.0f} |")
    lines += ["", "| Cấu hình | hit@1 | hit@3 | hit@6 gộp [95%] | MRR | " + " | ".join(order) + " | giữ riêng |",
              "|---|" + "---|" * (len(order) + 5)]
    for name, item in sums["pooled"].items():
        low, high = item["ci95"]
        lines.append(f"| {name} | {item['hit@1']:.3f} | {item['hit@3']:.3f} | {item['hit@k']:.3f} [{low:.2f}–{high:.2f}] | "
                     f"{item['mrr@k']:.3f} | " + " | ".join(f"{sums[group][name]['hit@k']:.3f}" for group in order)
                     + f" | {sums['held_out'][name]['hit@k']:.3f} |")
    for title, tests in result["mcnemar"].items():
        lines += ["", f"McNemar trên hit@6 gộp ({title}):", "",
                  "| Gốc | So với | chỉ gốc đúng | chỉ bên kia đúng | p | p Holm |", "|---|---|---|---|---|---|"]
        lines += [f"| {t['base']} | {t['other']} | {t['only_a']} | {t['only_b']} | {t['p']:.4f} | {t['p_holm']:.4f} |"
                  for t in tests]
    for group, gains in result["mrr_gain"].items():
        lines += ["", f"Chênh lệch MRR so với e5-small/rrf ({group}; bootstrap ghép cặp, phân tích thêm):", "",
                  "| Cấu hình | chênh lệch | 95% |", "|---|---|---|"]
        lines += [f"| {g['other']} | {g['gain']:+.3f} | {g['ci95'][0]:+.3f} – {g['ci95'][1]:+.3f} |" for g in gains]
    lines += ["", "hit@6 theo α (gộp / giữ riêng):", "", "| Cấu hình | " + " | ".join(map(str, ALPHAS)) + " |",
              "|---|" + "---|" * len(ALPHAS)]
    for config, grid in result["alpha_grid"].items():
        lines.append(f"| {config} | " + " | ".join(
            f"{grid[str(a)]['pooled']:.3f} / {grid[str(a)]['held_out']:.3f}" for a in ALPHAS) + " |")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("encode")
    one.add_argument("--model", choices=MODELS, required=True)
    one.add_argument("--minutes", type=float, default=600)
    one.add_argument("--batch-tokens", type=int, default=4096)
    two = commands.add_parser("report")
    two.add_argument("--tag", required=True)
    two.add_argument("--bootstrap", type=int, default=2000)
    two.add_argument("--seed", type=int, default=13)
    args = parser.parse_args()
    if args.command == "encode":
        return encode(args.model, args.minutes, args.batch_tokens)
    return report(args.tag, args.bootstrap, args.seed)


if __name__ == "__main__":
    sys.exit(main())
