"""Benchmark the search methods the project owner listed (2026-12-23): BM25, E5, linear (BM25 + E5 + entity graph),
GraphRAG local, GraphRAG global and hybrid (linear + GraphRAG local).

retrieval  hit@k of BM25, E5 and linear on the labelled questions. Free. "bm25" here has the entity-graph hop of
           LinearGraphRetriever.search switched off; linear is the application's search with GraphRAG off.
generate   answers of BM25, E5 and GraphRAG global (PAID: needs --paid). Linear, local and hybrid answers already exist
           in evals/report (benchmark_answers_20261220_scope.json and benchmark_answers_20261223_graph.json).
           Every answer is kept in reports/eval_runs/benchmark_search.cache.jsonl and never paid for twice.
           local_app and global_app are the application's own local and global modes (GraphRAG leads, the answer cites
           passages), with the application's limits (45 s, 100 s); a question GraphRAG did not answer in time is
           answered as linear, as in the application, and counted (``graph_used``).
Grading and the report: scripts/benchmark_search_judge.py.

    .venv\\Scripts\\python.exe -X utf8 scripts/benchmark_search.py retrieval
    .venv\\Scripts\\python.exe -X utf8 scripts/benchmark_search.py generate --methods bm25,e5,global --paid
"""
from __future__ import annotations

import argparse
import asyncio
import copy
import json
import logging
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import benchmark_answers as answers  # noqa: E402
from scripts import benchmark_retrieval as retrieval  # noqa: E402

CACHE = answers.OUT / "benchmark_search.cache.jsonl"
TOP_K = 6
APP_MODES = ("local_app", "global_app")


class Searchers:
    """The application's service, with BM25 alone and E5 alone as extra rankings over the same passages."""

    def __init__(self) -> None:
        from app.core.settings import AppSettings
        from app.skill_runtime.student_qa.service import StudentAdvisoryService
        import app.skill_runtime.student_qa.service as service_module

        service_module.OpenAI = answers._capturing_openai()  # count the tokens of every answer call
        self.config = AppSettings(graph_enabled=False)
        self.service = StudentAdvisoryService(self.config)
        if not self.service.retriever.warm():
            raise SystemExit("the E5 vector index is unavailable")
        self.linear = self.service.linear
        self.linear.ensure_built()
        self.plain = copy.copy(self.linear)
        self.plain.entity_to_passages = defaultdict(set)  # no neighbours: the graph hop adds nothing
        self.index, self.embedder = self.service.retriever._ready(wait=True)
        self.by_id = {passage.id: passage for passage in self.linear.passages}
        # "Nghỉ học được không?" adds passages found by the application's own search; a single method must not get them.
        self.service._with_readings = lambda searched, found: searched

    def bm25(self, question: str) -> list:
        return self.plain.search(self.linear.restore_diacritics(question), TOP_K)

    def e5(self, question: str) -> list:
        import numpy as np
        from app.skill_runtime.student_qa.regulations.retrieval import RetrievedPassage

        query = np.asarray(self.embedder.encode_query(self.linear.restore_diacritics(question)), dtype=np.float32)
        similarities = self.index.vectors @ query
        order = np.argsort(-similarities, kind="stable")[:TOP_K]
        return [RetrievedPassage(self.by_id[self.index.ids[int(i)]], round(float(similarities[i]), 4)) for i in order]

    def answer(self, method: str, question: str) -> dict:
        """The application's answer prompt over one ranking's top passages, without its context selection."""
        from app.contracts.regulations import RegulationSearchInput
        from app.schemas import RetrievalMode
        from app.skill_runtime.student_qa.regulations.context_selection import RegulationSelection

        found = getattr(self, method)(question)
        tool = copy.copy(self.service.regulations_tool)
        tool._prefetched = {}
        tool._passages = lambda raw, mode: (
            self.linear.restore_diacritics(raw), tool.router.plan(raw, RetrievalMode.LINEAR),
            RegulationSelection(context=found, citations=found, variant="off"))
        record: dict = {}
        answers._CALL.record = record
        started = time.perf_counter()
        try:
            searched = tool.search(RegulationSearchInput(query=question, mode=RetrievalMode.LINEAR))
            response = self.service.answer_searched(question, searched)
        finally:
            answers._CALL.record = None
        return {"text": response.answer, "generated_by": response.generated_by,
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "input_tokens": record.get("input_tokens", 0), "output_tokens": record.get("output_tokens", 0)}


class AppModes:
    """The application's answer with one mode forced: "local_app" and "global_app"."""

    def __init__(self) -> None:
        from app.core.settings import AppSettings
        from app.skill_runtime.student_qa.regulations import graphrag_adapter
        from app.skill_runtime.student_qa.service import StudentAdvisoryService
        import app.skill_runtime.student_qa.service as service_module

        service_module.OpenAI = answers._capturing_openai()
        graphrag_adapter.GRAPH_QUEUE_SECONDS = 600  # a question waits for a slot here instead of losing GraphRAG
        self.service = StudentAdvisoryService(AppSettings(graph_enabled=True))
        self.model = self.service.config.advisory_model
        if not self.service.retriever.warm():
            raise SystemExit("the E5 vector index is unavailable")

    def answer(self, method: str, question: str) -> dict:
        from app.schemas import RetrievalMode

        record: dict = {}
        answers._CALL.record = record
        started = time.perf_counter()
        try:
            response = self.service.answer(question, RetrievalMode(method.removesuffix("_app")))
        finally:
            answers._CALL.record = None
        return {"text": response.answer, "generated_by": response.generated_by,
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "input_tokens": record.get("input_tokens", 0), "output_tokens": record.get("output_tokens", 0),
                "graph_used": response.retrieval.graph, "graph_message": response.retrieval.graph_message,
                "mode": response.retrieval.selected_mode.value, "citations": len(response.citations)}


class GlobalSearch:
    """GraphRAG global search over output/, built as graphrag.api.query does, keeping the token counts."""

    def __init__(self, model: str | None = None) -> None:
        import pandas as pd
        from graphrag.config.load_config import load_config
        from graphrag.query.indexer_adapters import (read_indexer_communities, read_indexer_entities,
                                                     read_indexer_reports)
        from graphrag.utils.api import load_search_prompt
        from app.skill_runtime.student_qa.regulations.graphrag_adapter import GRAPH_RESPONSE_TYPE

        self.config = load_config(ROOT)
        completion = self.config.completion_models[self.config.global_search.completion_model_id]
        if model:
            completion.model = model
        self.model = completion.model
        output = ROOT / "output"
        entities, communities, reports = (pd.read_parquet(output / f"{name}.parquet")
                                          for name in ("entities", "communities", "community_reports"))
        level = 2  # the CLI's default, which the local-search answers used
        self.arguments = {
            "reports": read_indexer_reports(reports, communities, community_level=level,
                                            dynamic_community_selection=False),
            "entities": read_indexer_entities(entities, communities, community_level=level),
            "communities": read_indexer_communities(communities, reports),
            "response_type": GRAPH_RESPONSE_TYPE,
            "dynamic_community_selection": False,
            "map_system_prompt": load_search_prompt(self.config.global_search.map_prompt),
            "reduce_system_prompt": load_search_prompt(self.config.global_search.reduce_prompt),
            "general_knowledge_inclusion_prompt": load_search_prompt(self.config.global_search.knowledge_prompt),
        }

    def answer(self, question: str) -> dict:
        from graphrag.query.factory import get_global_search_engine

        engine = get_global_search_engine(self.config, **self.arguments)
        started = time.perf_counter()
        result = asyncio.run(engine.search(query=question))
        return {"text": answers_without_data_refs(result.response), "generated_by": "graphrag-global",
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "input_tokens": result.prompt_tokens, "output_tokens": result.output_tokens,
                "llm_calls": result.llm_calls}


def answers_without_data_refs(text) -> str:
    from app.skill_runtime.student_qa.regulations.search import _DATA_REFS

    return _DATA_REFS.sub("", str(text or "")).strip()


class Errors(logging.Handler):
    """GraphRAG logs a failed map call and goes on with an empty answer: count them so a bad run is seen."""

    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.count, self.last = 0, ""

    def emit(self, record: logging.LogRecord) -> None:
        self.count += 1
        self.last = record.getMessage()[:200]


def run_retrieval() -> None:
    runners, service = retrieval.build_runners(TOP_K)
    searchers = Searchers()
    refs = lambda found: [retrieval_reference(item.passage) for item in found]  # noqa: E731
    methods = {"bm25": lambda q: refs(searchers.bm25(q)), "e5": runners["vector"], "linear": runners["app"]}
    cases = [case for name, path in answers_sets().items() for case in retrieval.load_cases(name, path)]
    rows = retrieval.run_cases(cases, methods, list(methods), TOP_K)
    out = ROOT / "evals/report/benchmark_search_retrieval.json"
    summary = retrieval.summarise(rows, list(methods), resamples=2000, seed=13)
    out.write_text(json.dumps({"k": TOP_K, "summary": summary, "rows": rows}, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1)[:6000])


def retrieval_reference(passage):
    from scripts.source_refs import reference

    return reference(passage.source, passage.section, passage.text)


def answers_sets() -> dict[str, Path]:
    folder = ROOT / "evals/regulations"
    return {name: folder / f"{name}.jsonl" for name in ("real", "holdout", "vague", "vague_holdout")} | {
        "corpus": ROOT / "evals/corpus_questions.jsonl"}


MAX_FAILED_SHARE = 0.03  # a global answer that lost more of its map calls than this is not kept


def run_generate(methods: list[str], ids: set[str] | None, workers: int, global_model: str | None,
                 shard: str | None = None) -> None:
    cases = [case for case in answers.load_cases(["real", "holdout"]) if not ids or case["id"] in ids]
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    cache = answers.Cache(CACHE)
    if shard:  # "1/4": every fourth case, into a file of its own so that processes never write the same one
        number, total = map(int, shard.split("/"))
        cases = cases[number - 1::total]
        done_before = cache.data
        cache = answers.Cache(CACHE.with_suffix(f".{number}.jsonl"))
        cache.data = done_before | cache.data
    errors = Errors()
    logging.getLogger("graphrag").addHandler(errors)
    searchers = Searchers() if set(methods) & {"bm25", "e5"} else None
    modes = AppModes() if set(methods) & set(APP_MODES) else None
    graph = GlobalSearch(global_model) if "global" in methods else None
    if graph:
        print("global model:", graph.model, file=sys.stderr)
    if searchers:
        print("answer model:", searchers.config.advisory_model, file=sys.stderr)
    for method in methods:
        def one(case: dict, method: str = method) -> None:
            key = f"answer:{method}:{case['set']}:{case['id']}"
            if (cache.get(key) or {}).get("text"):
                return
            before = errors.count
            if method == "global":
                result = graph.answer(case["question"])
                failed = errors.count - before
                result |= {"model": graph.model, "errors": failed}
                if failed > MAX_FAILED_SHARE * result["llm_calls"] or not result["text"]:
                    print(f"{case['id']}: {failed} errors, not kept: {errors.last}", file=sys.stderr, flush=True)
                    return
            else:
                result = (modes if method in APP_MODES else searchers).answer(method, case["question"])
                if result["generated_by"] == "grounded-fallback":
                    print(f"{case['id']}: the model did not answer, not kept", file=sys.stderr)
                    return
            cache.put(key, result)
            print(f"{method} {case['id']} in={result['input_tokens']:,} out={result['output_tokens']:,} "
                  f"calls={result.get('llm_calls', 1)} s={result['latency_ms'] / 1000:.0f}", file=sys.stderr, flush=True)

        # One global question at a time: each already sends many requests at once. The app allows two local ones.
        with ThreadPoolExecutor(max_workers={"global": 1, "global_app": 1, "local_app": 2}.get(method, workers)) as pool:
            list(pool.map(one, cases))
        done = [cache.get(f"answer:{method}:{case['set']}:{case['id']}") for case in cases]
        done = [answer for answer in done if answer]
        print(f"{method}: {len(done)}/{len(cases)} answers, {sum(a['input_tokens'] for a in done):,} input tokens")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("retrieval", "generate"))
    parser.add_argument("--methods", default="bm25,e5,global")
    parser.add_argument("--ids")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--global-model", help="GraphRAG global completion model (default: settings.yaml)")
    parser.add_argument("--shard", help="k/n: this process's share of the cases, to run n processes at once")
    parser.add_argument("--paid", action="store_true", help="allow paid model calls")
    args = parser.parse_args()
    if args.command == "retrieval":
        run_retrieval()
        return
    if not args.paid:
        parser.error("generate calls paid models: pass --paid")
    methods = args.methods.split(",")
    if set(methods) - {"bm25", "e5", "global", *APP_MODES}:
        parser.error("unknown method")
    run_generate(methods, set(args.ids.split(",")) if args.ids else None, args.workers,
                 args.global_model, args.shard)


if __name__ == "__main__":
    main()
