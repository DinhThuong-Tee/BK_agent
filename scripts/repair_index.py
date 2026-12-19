"""Plan offline, or explicitly execute a quality-gated repair into a new directory."""
import argparse
import asyncio
from contextlib import ExitStack, nullcontext
from datetime import datetime
import hashlib
import importlib
import json
from pathlib import Path
import re
import shutil
import sys
from unittest.mock import patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.skill_runtime.student_qa.indexing.full_index_quality import audit_full, repair_plan, with_unique_report_ids
from app.skill_runtime.student_qa.indexing.indexing_quality import install_completion_guard, install_source_summarizer
from app.skill_runtime.student_qa.indexing.json_graph_extraction import install_json_graph_extractor
from scripts.index_entities import configure_console_streams, create_utf8_file_logger

TABLES = ('documents', 'text_units', 'entities', 'relationships', 'communities', 'community_reports')


class RepairGateError(ValueError):
    """A stop raised by this script's own checks; its message is safe to keep in quality_report.json."""


def error_fields(exc):
    """quality_report.json fields for a failed run: the type always, the message only for this
    script's own gate errors (a library or API error may echo request data, keys or URLs)."""
    fields = {'error_type': type(exc).__name__}
    if isinstance(exc, RepairGateError):
        fields['error'] = str(exc)
    return fields


def within(root, value):
    path = Path(value)
    path = (root / path).resolve() if not path.is_absolute() else path.resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError('Repair paths must stay inside the explicit workspace root.')
    return path


def snapshot(output):
    return {name: hashlib.sha256((output / (name + '.parquet')).read_bytes()).hexdigest() for name in TABLES}


def selective_report_runner(previous, selected, original):
    fields = ('community', 'title', 'summary', 'full_content', 'full_content_json', 'rank', 'level', 'rating_explanation', 'findings')
    preserved = {int(row['community']): {key: row[key] for key in fields} for _, row in previous.iterrows()}
    async def run(community, input, level, model, extraction_prompt, max_report_length):
        if int(community) not in selected:
            if int(community) not in preserved:
                raise RepairGateError('Missing unchanged community; cannot reuse by guessing.')
            return preserved[int(community)]
        return await original(community, input, level, model, extraction_prompt, max_report_length)
    return run


async def execute(args, root, config, schema, plan, source, source_vectors):
    import pandas as pd
    from graphrag.api import build_index
    from graphrag.callbacks.console_workflow_callbacks import ConsoleWorkflowCallbacks
    from graphrag.config.enums import AsyncType
    from graphrag.logger.factory import LoggerFactory

    stamp = datetime.now(ZoneInfo('Asia/Bangkok')).strftime('%Y%m%d-%H%M%S-%f')
    sample = getattr(args, 'sample', None) or []
    kind = 'sample' if sample else args.mode
    target = within(root, Path('output_runs') / ('repair-' + kind + '-' + stamp))
    target.mkdir(parents=True, exist_ok=False)
    vectors = target / Path(config.vector_store.db_uri).name
    before = snapshot(source)
    (target / 'repair_plan.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
    LoggerFactory().register('file', create_utf8_file_logger)
    config.output_storage.base_dir = str(target)
    config.reporting.base_dir = str(target / 'logs')
    config.vector_store.db_uri = str(vectors)
    if getattr(args, 'model', None) or getattr(args, 'no_thinking', False):
        # The JSON extraction's cache key leaves the model out, so a comparison model would replay another
        # model's answers from cache/ (2026-11-25: 12 of 15 chunks). Its run keeps a cache of its own.
        config.cache.storage.base_dir = str(target / 'cache')
    config.concurrent_requests = args.workers
    config.async_mode = AsyncType.AsyncIO
    config.community_reports.graph_prompt = str(root / 'prompts/hust_community_report.txt')
    config.community_reports.text_prompt = str(root / 'prompts/hust_community_report.txt')
    events = []
    install_completion_guard(config.extract_graph.entity_types, events, target / 'attempts.jsonl',
                             schema['relations'], community_validation=True)
    report_patch = nullcontext()
    expected = {path.name for path in (root / 'input').glob('*.md')}
    if sample:
        # Same full pipeline on a few named input files; never activatable.
        missing = [name for name in sample if name not in expected]
        if missing:
            raise ValueError(f'Sample files not in input/: {missing}')
        expected = set(sample)
        config.input.file_pattern = '(?:' + '|'.join(re.escape(name) for name in sample) + ')$'
    if args.mode == 'reports':
        for name in TABLES:
            shutil.copy2(source / (name + '.parquet'), target / (name + '.parquet'))
        previous = pd.read_parquet(source / 'community_reports.parquet')
        module = importlib.import_module('graphrag.index.operations.summarize_communities.summarize_communities')
        selected = set(plan['report_repair_with_ancestors'])
        report_patch = patch.object(module, 'run_extractor', selective_report_runner(previous, selected, module.run_extractor))
        config.workflows = ['create_community_reports']
    else:
        # Initial extraction must be self-contained; do not double-count gleaned records.
        config.extract_graph.max_gleanings = 0
        config.extract_graph.prompt = str(root / 'prompts/extract_graph_json.txt')
        config.extract_graph.model_instance_name = 'extract_graph_json_v1'
        extraction_model = config.get_completion_model_config(config.extract_graph.completion_model_id).model_copy(deep=True)
        extraction_model.type = 'json_graph'
        config.completion_models['json_graph_extraction'] = extraction_model
        config.extract_graph.completion_model_id = 'json_graph_extraction'
        repairs_path = root / 'config/index_endpoint_repairs.json'
        reviewed = json.loads(repairs_path.read_text(encoding='utf-8')) if repairs_path.exists() else {}
        install_json_graph_extractor(config.extract_graph.entity_types, schema['relations'], events,
                                     target / 'attempts.jsonl', reviewed_repairs=reviewed,
                                     aliases=schema.get('aliases'))
        install_source_summarizer()
        model = config.get_completion_model_config(config.summarize_descriptions.completion_model_id).model_copy(deep=True)
        model.type = 'source_summary'
        config.completion_models['source_summary'] = model
        config.summarize_descriptions.completion_model_id = 'source_summary'
        config.workflows = ['load_input_documents', 'create_base_text_units', 'create_final_documents',
                            'extract_graph', 'finalize_graph', 'create_communities', 'create_final_text_units']
    print('Staging output:', target, flush=True)
    result = {'mode': args.mode, 'output': str(target), 'activated': False, 'embedding_started': False}
    callbacks = [ConsoleWorkflowCallbacks(verbose=False)]
    ids = ExitStack()
    for name in ('create_community_reports', 'create_community_reports_text'):
        module = importlib.import_module('graphrag.index.workflows.' + name)
        ids.enter_context(patch.object(module, 'finalize_community_reports',
                                       with_unique_report_ids(module.finalize_community_reports)))
    try:
        with report_patch:
            stages = await build_index(config=config, callbacks=callbacks)
        result['failed_workflows'] = [item.workflow for item in stages if item.error is not None]
        if args.mode == 'full':
            # Do not pay for community reports when the extraction has already failed.
            result['graph_gate'] = audit_full(target, schema, expected, include_reports=False)
            if result['failed_workflows'] or any(event.get('terminal') for event in events) or not result['graph_gate']['stage_passed']:
                raise RepairGateError('Graph quality gate failed before community generation.')
            config.workflows = ['create_community_reports']
            stages = await build_index(config=config, callbacks=callbacks)
            result['failed_workflows'] += [item.workflow for item in stages if item.error is not None]
        result['pre_embedding'] = audit_full(target, schema, expected, report_only=args.mode == 'reports')
        terminal = any(event.get('terminal') for event in events)
        if result['failed_workflows'] or terminal or not result['pre_embedding']['stage_passed']:
            result['passed'] = False
        else:
            if args.mode == 'reports':
                if not source_vectors.is_dir():
                    raise RepairGateError('Existing vector store is missing; cannot preserve unchanged vectors.')
                shutil.copytree(source_vectors, vectors)
                config.embed_text.names = ['community_full_content']
            else:
                config.embed_text.names = ['entity_description', 'text_unit_text', 'community_full_content']
            config.workflows = ['generate_text_embeddings']
            result['embedding_started'] = True
            stages = await build_index(config=config, callbacks=callbacks)
            result['failed_workflows'] += [item.workflow for item in stages if item.error is not None]
            result['final'] = audit_full(target, schema, expected, vectors, report_only=args.mode == 'reports',
                                         vector_size=config.vector_store.vector_size)
            result['passed'] = not result['failed_workflows'] and result['final']['stage_passed']
            # A report-only result can succeed locally while the overall index remains unfit.
            result['ready_to_activate'] = result['final']['ready_to_activate'] and args.mode == 'full'
    except Exception as exc:
        result['passed'] = False
        result.update(error_fields(exc))
    finally:
        ids.close()
    result['source_unchanged'] = before == snapshot(source)
    result['passed'] = result.get('passed', False) and result['source_unchanged']
    result['ready_to_activate'] = result.get('ready_to_activate', False) and result['passed'] and not sample
    result['sample'] = list(sample)
    (target / 'quality_report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=True), flush=True)
    print('Existing output/ remains active; no automatic publication.', flush=True)
    return 0 if result['passed'] else 1


def main():
    configure_console_streams()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default='.')
    parser.add_argument('--mode', choices=['reports', 'full'], default='reports')
    parser.add_argument('--execute', action='store_true', help='Explicitly allow paid AI calls and staged writes; default is offline plan only.')
    parser.add_argument('--workers', type=int, choices=range(1, 5), default=2)
    parser.add_argument('--sample', nargs='+', metavar='FILE',
                        help='Full mode only: run the whole pipeline on these input/*.md files into '
                             'output_runs/repair-sample-*; the result is never ready to activate.')
    parser.add_argument('--model', help='With --sample only: indexing completion model id to compare against settings.yaml '
                                        '(e.g. rouyea98/deepseek-flash). Its responses get their own cache keys.')
    parser.add_argument('--no-thinking', action='store_true',
                        help='With --sample only: ask the indexing model to skip hidden reasoning.')
    args = parser.parse_args()
    if args.no_thinking and not args.sample:
        parser.error('--no-thinking is only for --sample comparisons; change settings.yaml for a full build')
    if args.sample and args.mode != 'full':
        parser.error('--sample requires --mode full')
    if args.model and not args.sample:
        parser.error('--model is only for --sample comparisons; change settings.yaml for a full build')
    root = Path(args.root).resolve()
    from graphrag.config.load_config import load_config
    config = load_config(root)
    if args.model:
        config.completion_models['indexing_completion_model'].model = args.model
    if args.no_thinking:
        # As default_completion_model in settings.yaml: 72-77% of the indexing output was hidden reasoning (2026-11-25).
        indexing = config.completion_models['indexing_completion_model']
        indexing.call_args = {**(indexing.call_args or {}), 'extra_body': {'thinking': {'type': 'disabled'}}}
    source = within(root, config.output_storage.base_dir)
    source_vectors = within(root, config.vector_store.db_uri)
    schema = json.loads((root / 'config/entity_schema.json').read_text(encoding='utf-8'))
    if set(config.extract_graph.entity_types) != set(schema['types']):
        raise ValueError('Entity types differ from the HUST schema.')
    plan = repair_plan(source, schema)
    plan.update({'requested_mode': args.mode, 'paid_api_calls_started': False, 'source_snapshot': snapshot(source)})
    plan['extraction_protocol'] = 'json_graph_v1' if args.mode == 'full' else 'preserve_existing_graph'
    path = root / 'reports/index_repair_plan.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Plan:', path)
    print(json.dumps({key: plan[key] for key in ('requested_mode', 'chunks_without_entities', 'invalid_entity_types',
                     'relationships_without_labels', 'empty_or_invalid_communities', 'report_repair_with_ancestors', 'reports_reusable')}, ensure_ascii=True))
    if not args.execute:
        print('Plan only. No AI calls. Add --execute to run in a new staging directory.')
        return 0
    return asyncio.run(execute(args, root, config, schema, plan, source, source_vectors))


if __name__ == '__main__':
    raise SystemExit(main())
