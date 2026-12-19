"""Embed existing staged tables without extraction, report generation or activation."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.index_entities import configure_console_streams, create_utf8_file_logger
from scripts.repair_index import within


# GraphRAG never retries these, so one "503 service is restarting" from the reseller ended a run (2026-12-19).
TRANSIENT = {'ServiceUnavailableError', 'APIConnectionError', 'APIError'}


def retry_transient(model):
    """Wait and retry a passing server error (2, 4, 8… s, at most a minute apart); a bad key or model still stops."""
    from graphrag_llm.config import RetryConfig
    from graphrag_llm.retry.exceptions_to_skip import _default_exceptions_to_skip
    model.retry = RetryConfig(type='exponential_backoff', max_retries=8, max_delay=60,
                              exceptions_to_skip=[name for name in _default_exceptions_to_skip if name not in TRANSIENT])


async def run(args):
    import numpy as np
    import pandas as pd
    import lancedb
    from graphrag.api import build_index
    from graphrag.callbacks.console_workflow_callbacks import ConsoleWorkflowCallbacks
    from graphrag.config.load_config import load_config
    from graphrag.logger.factory import LoggerFactory

    root = Path(args.root).resolve()
    target = within(root, args.output)
    if not target.is_relative_to(root / 'output_runs') or not target.is_dir():
        raise ValueError('Choose an existing staged directory inside output_runs.')
    fields = {'entity_description': 'entities', 'text_unit_text': 'text_units',
              'community_full_content': 'community_reports'}
    selected = {key: table for key, table in fields.items() if (target / (table + '.parquet')).is_file()}
    if not {'entity_description', 'text_unit_text'} <= selected.keys():
        raise ValueError('Entities and text units are required.')
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in target.glob('*.parquet')}
    config = load_config(root)
    config.output_storage.base_dir = str(target)
    config.reporting.base_dir = str(target / 'embedding-logs')
    # Folder name and vector size come from settings.yaml, so they always match its embedding model.
    size = config.vector_store.vector_size
    config.vector_store.db_uri = str(target / Path(config.vector_store.db_uri).name)
    # A cache of its own: a run that stopped half way resumes without paying again, and cache/ is left alone.
    config.cache.storage.base_dir = str(target / 'embedding-cache')
    config.embed_text.names = list(selected)
    config.workflows = ['generate_text_embeddings']
    config.concurrent_requests = 4
    retry_transient(config.get_embedding_model_config(config.embed_text.embedding_model_id))
    result = {'output': str(target), 'model': config.get_embedding_model_config(config.embed_text.embedding_model_id).model,
              'vector_size': size, 'fields': list(selected), 'missing_fields': sorted(set(fields) - selected.keys()),
              'activated': False, 'ready_to_activate': False, 'embedding_started': False}
    print(json.dumps(result), flush=True)
    if not args.execute:
        print('Plan only; add --execute for paid embedding calls.', flush=True)
        return 0
    LoggerFactory().register('file', create_utf8_file_logger)
    try:
        result['embedding_started'] = True
        stages = await build_index(config=config, callbacks=[ConsoleWorkflowCallbacks(verbose=False)])
        result['failed_workflows'] = [s.workflow for s in stages if s.error is not None]
        store = lancedb.connect(config.vector_store.db_uri)
        result['vectors'] = {}
        for name, table in selected.items():
            arrow = store.open_table(name).to_arrow()
            values = np.asarray(arrow['vector'].to_pylist(), dtype=np.float32)
            keys = arrow['id'].to_pylist()
            expected = set(pd.read_parquet(target / (table + '.parquet')).id)
            valid = bool(len(keys) and values.ndim == 2 and values.shape[1] == size
                         and np.isfinite(values).all() and (np.linalg.norm(values, axis=1) > 0).all()
                         and set(keys) == expected and len(keys) == len(set(keys)))
            result['vectors'][name] = {'rows': len(keys), 'valid': valid,
                                       'dimensions': int(values.shape[1]) if values.ndim == 2 else None}
        result['embedding_passed'] = not result['failed_workflows'] and all(v['valid'] for v in result['vectors'].values())
    except Exception as exc:
        result.update(embedding_passed=False, error_type=type(exc).__name__)
    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in target.glob('*.parquet')}
    result['source_tables_unchanged'] = before == after
    result['embedding_passed'] = result.get('embedding_passed', False) and before == after
    # Embedding success does not waive the original graph quality gate.
    (target / 'embedding_report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result), flush=True)
    return 0 if result['embedding_passed'] else 1


if __name__ == '__main__':
    configure_console_streams()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default='.')
    parser.add_argument('--output', required=True)
    parser.add_argument('--execute', action='store_true')
    raise SystemExit(asyncio.run(run(parser.parse_args())))
