"""Run extraction with validation into a fresh directory, preserving the old index."""

import argparse
import asyncio
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
import sys
import time
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.skill_runtime.student_qa.indexing.indexing_quality import audit_output, install_completion_guard, install_source_summarizer


def configure_console_streams() -> None:
    """Allow Vietnamese provider errors on Windows terminals and redirected output."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="backslashreplace")


def create_utf8_file_logger(**kwargs) -> logging.Handler:
    """GraphRAG defaults to the Windows locale when no file encoding is given."""
    from graphrag.logger.factory import DATE_FORMAT, LOG_FORMAT

    log_dir = Path(kwargs["base_dir"])
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(
        log_dir / kwargs["filename"], mode="a", encoding="utf-8", errors="backslashreplace"
    )
    handler.setFormatter(logging.Formatter(fmt=LOG_FORMAT, datefmt=DATE_FORMAT))
    return handler


async def run(args) -> int:
    from graphrag.api import build_index
    from graphrag.callbacks.console_workflow_callbacks import ConsoleWorkflowCallbacks
    from graphrag.config.load_config import load_config
    from graphrag.config.enums import AsyncType
    from graphrag.logger.factory import LoggerFactory

    # Register before build_index initializes its handlers; no site-packages edit.
    LoggerFactory().register("file", create_utf8_file_logger)
    root = Path(args.root).resolve()
    config = load_config(root)
    schema_path = root / "config/entity_schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8")) if schema_path.exists() else None
    if schema and set(schema["types"]) != set(config.extract_graph.entity_types):
        raise ValueError("settings.yaml entity types differ from config/entity_schema.json")
    if config.embedding_models or "generate_text_embeddings" in (config.workflows or []):
        raise ValueError("This runner requires the extraction-only configuration.")
    if args.sample:
        sample_manifest = root / "data/input_samples.json"
        files = json.loads(sample_manifest.read_text(encoding="utf-8")) if sample_manifest.exists() else [
            "cap_nhat_chuan_ngoai_ngu_2026.md", "chuong_trinh_tai_nang_k71.md", "faq_phuc_khao_diem.md"]
        if any(not (root / "input" / name).is_file() for name in files):
            raise ValueError("Sample files do not exist; publish the prepared corpus first.")
        config.input.file_pattern = "(?:" + "|".join(re.escape(f) for f in files) + ")$"
    stamp = datetime.now(ZoneInfo("Asia/Bangkok")).strftime("%Y%m%d-%H%M%S-%f")
    mode = "prepare-" if getattr(args, "dry_run", False) else ""
    output = root / "output_runs" / (mode + ("sample-" if args.sample else "full-") + stamp)
    output.mkdir(parents=True, exist_ok=False)
    config.output_storage.base_dir = str(output)
    config.reporting.base_dir = str(output / "logs")
    config.concurrent_requests = args.workers
    config.async_mode = AsyncType.AsyncIO
    if not args.llm_summaries:
        install_source_summarizer()
        model = config.get_completion_model_config(config.summarize_descriptions.completion_model_id)
        local_model = model.model_copy(deep=True)
        local_model.type = "source_summary"
        config.completion_models["source_summary"] = local_model
        config.summarize_descriptions.completion_model_id = "source_summary"
    events = []
    install_completion_guard(config.extract_graph.entity_types, events, output / "attempts.jsonl",
                             schema["relations"] if schema else None)
    preparation_only = getattr(args, "dry_run", False)
    if preparation_only:
        config.workflows = ["load_input_documents", "create_base_text_units", "create_final_documents"]
    print(f"Output: {output}", flush=True)
    extraction_model = config.get_completion_model_config(config.extract_graph.completion_model_id)
    print(f"Model: {extraction_model.model}; extraction only; old output/ preserved.", flush=True)
    print(f"Workers: {args.workers}; summaries: {'LLM' if args.llm_summaries else 'local source descriptions'}", flush=True)
    pipeline_errors = []
    started = time.monotonic()
    try:
        results = await build_index(
            config=config, callbacks=[ConsoleWorkflowCallbacks(verbose=False)]
        )
        pipeline_errors = [r.workflow for r in results if r.error is not None]
        if preparation_only:
            import pandas as pd
            docs = pd.read_parquet(output / "documents.parquet")
            chunks = pd.read_parquet(output / "text_units.parquet")
            audit = {"documents": len(docs), "chunks": len(chunks),
                     "max_chunk_tokens": int(chunks.n_tokens.max()) if len(chunks) else 0,
                     "passed": bool(len(docs)) and len(chunks) == len(docs)
                     and bool((chunks.n_tokens <= config.chunking.size).all())}
        else:
            audit = audit_output(output)
    except Exception as exc:
        # Store only exception type here; provider exceptions can contain secrets.
        pipeline_errors = [type(exc).__name__]
        audit = {"passed": False}
    terminal = [event for event in events if event.get("terminal")]
    passed = audit["passed"] and not pipeline_errors and not terminal
    if args.sample and audit.get("documents") != 3:
        passed = False
        pipeline_errors.append("sample_document_count_mismatch")
    report = {"passed": passed, "sample": args.sample, "preparation_only": preparation_only,
              "model": extraction_model.model, "elapsed_seconds": round(time.monotonic() - started, 3),
              "schema_version": schema["version"] if schema else None, "workers": args.workers,
              "summary_mode": "llm" if args.llm_summaries else "source_descriptions", "quality": audit,
              "failed_workflows": pipeline_errors, "extraction_attempts": events}
    (output / "quality_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({**audit, "passed": passed, "failed_workflows": pipeline_errors},
                     ensure_ascii=False, indent=2), flush=True)
    print(f"Report: {output / 'quality_report.json'}", flush=True)
    print("Coverage checks do not measure semantic precision or recall.", flush=True)
    return 0 if passed else 1


def main() -> int:
    # Configure streams before GraphRAG creates its console logging handlers.
    configure_console_streams()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    parser.add_argument("--sample", action="store_true", help="Test 3 representative files from data/input_samples.json")
    parser.add_argument("--dry-run", action="store_true", help="Load and chunk only; no extraction API calls")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2,
                        help="Concurrent chunk requests (default 2, maximum 4)")
    parser.add_argument("--llm-summaries", action="store_true",
                        help="Use paid LLM summaries instead of preserving source descriptions locally")
    args = parser.parse_args()
    os.environ.setdefault("TIKTOKEN_CACHE_DIR", str(Path(args.root).resolve() / ".cache/tiktoken"))
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
