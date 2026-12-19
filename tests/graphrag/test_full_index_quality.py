import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import pandas as pd
import pyarrow as pa

from app.skill_runtime.student_qa.indexing.full_index_quality import ancestor_closure, audit_full, invalid_report_ids, repair_plan
from app.skill_runtime.student_qa.indexing.indexing_quality import ExtractionQualityError, install_completion_guard, validate_community_report
from scripts.repair_index import execute, selective_report_runner, snapshot, within

PAYLOAD = {'title': 'Study plan', 'summary': 'Course ZZ101 requires ZZ100.', 'rating': 4.0,
           'rating_explanation': 'Useful academic condition.',
           'findings': [{'summary': 'Prerequisite', 'explanation': 'ZZ100 precedes ZZ101. [Data: Entities (1)]'}]}
SCHEMA = {'types': {'HocPhan': {}}, 'relations': {'YEU_CAU': 'Requires'}}


def fixture(root, blank=False, missing_entities=False):
    root.mkdir(parents=True, exist_ok=True)
    payload = {**PAYLOAD, 'title': ''} if blank else PAYLOAD
    tables = {
        'documents': [{'id': 'd1', 'title': 'one.md', 'text': 'Fictional document'}],
        'text_units': [{'id': 't1', 'document_id': 'd1', 'entity_ids': [] if missing_entities else ['e1', 'e2'], 'relationship_ids': ['r1'], 'n_tokens': 10}],
        'entities': [{'id': 'e1', 'title': 'ZZ101', 'type': 'HOCPHAN', 'description': 'Fictional course', 'text_unit_ids': ['t1']},
                     {'id': 'e2', 'title': 'ZZ100', 'type': 'HOCPHAN', 'description': 'Fictional prerequisite', 'text_unit_ids': ['t1']}],
        'relationships': [{'id': 'r1', 'source': 'ZZ101', 'target': 'ZZ100', 'description': '[YEU_CAU] Fictional prerequisite', 'text_unit_ids': ['t1']}],
        'communities': [{'id': 'c1', 'community': 1, 'level': 0, 'parent': -1, 'entity_ids': ['e1', 'e2'], 'relationship_ids': ['r1'], 'size': 2}],
        'community_reports': [{'id': 'p1', 'community': 1, 'level': 0, 'title': payload['title'], 'summary': payload['summary'], 'full_content_json': json.dumps(payload),
                               'full_content': '# Study plan\nCourse ZZ101 requires ZZ100.', 'rank': 4.0,
                               'rating_explanation': PAYLOAD['rating_explanation'], 'findings': PAYLOAD['findings']}],
    }
    for name, rows in tables.items():
        pd.DataFrame(rows).to_parquet(root / (name + '.parquet'), index=False)


class FullQualityTests(unittest.TestCase):
    def test_rejects_empty_title_summary_and_findings(self):
        for change in ({'title': ''}, {'summary': ' '}, {'findings': []}, {'findings': [{'summary': 'x', 'explanation': ''}]}, {'rating': float('nan')}, {'rating': True}):
            with self.subTest(change=change), self.assertRaises(ExtractionQualityError):
                validate_community_report(json.dumps({**PAYLOAD, **change}), 'stop')

    def test_valid_small_community_needs_only_one_finding(self):
        self.assertEqual(validate_community_report(json.dumps(PAYLOAD), 'stop')['findings'], 1)
        with self.assertRaisesRegex(ExtractionQualityError, 'not_finished'):
            validate_community_report(json.dumps(PAYLOAD), 'length')

    def test_reports_gate_detects_blank_payload_even_if_markdown_has_characters(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture(Path(temp), blank=True)
            reports = pd.read_parquet(Path(temp) / 'community_reports.parquet')
            self.assertEqual(invalid_report_ids(reports), {1})
            audit = audit_full(temp, SCHEMA, {'one.md'})
            self.assertFalse(audit['stage_passed'])
            self.assertEqual(audit['errors']['invalid_reports'], 1)

    def test_full_gate_rejects_missing_coverage_and_schema_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixture(root, missing_entities=True)
            entities = pd.read_parquet(root / 'entities.parquet')
            entities.loc[0, 'type'] = 'HOTRO'
            entities.to_parquet(root / 'entities.parquet', index=False)
            result = audit_full(root, SCHEMA, {'one.md'})
            self.assertEqual(result['errors']['chunks_without_entities'], 1)
            self.assertEqual(result['errors']['invalid_entity_types'], 1)
            self.assertFalse(result['ready_to_activate'])

    def test_report_only_success_does_not_claim_full_index_ready(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture(Path(temp), missing_entities=True)
            audit = audit_full(temp, SCHEMA, {'one.md'}, report_only=True)
            self.assertTrue(audit['stage_passed'])
            self.assertFalse(audit['passed'])
            self.assertFalse(audit['ready_to_activate'])

    def test_full_gate_rejects_missing_or_invalid_vectors(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture(Path(temp))
            fake_store = SimpleNamespace(open_table=lambda _: (_ for _ in ()).throw(ValueError('missing')))
            with patch('lancedb.connect', return_value=fake_store):
                audit = audit_full(temp, SCHEMA, {'one.md'}, Path(temp) / 'vectors', report_only=True, vector_size=1536)
            self.assertFalse(audit['stage_passed'])
            self.assertFalse(audit['ready_to_activate'])

    def test_vectors_of_another_embedding_model_do_not_pass(self):
        tables = {'entity_description': 'entities', 'text_unit_text': 'text_units',
                  'community_full_content': 'community_reports'}
        with tempfile.TemporaryDirectory() as temp:
            fixture(Path(temp))

            def open_table(name):
                ids = pd.read_parquet(Path(temp) / (tables[name] + '.parquet')).id.tolist()
                arrow = pa.table({'id': ids, 'vector': [[0.5] * 1536 for _ in ids]})
                return SimpleNamespace(to_arrow=lambda: arrow)

            with patch('lancedb.connect', return_value=SimpleNamespace(open_table=open_table)):
                right = audit_full(temp, SCHEMA, {'one.md'}, Path(temp) / 'vectors', vector_size=1536)
                wrong = audit_full(temp, SCHEMA, {'one.md'}, Path(temp) / 'vectors', vector_size=3072)
            self.assertTrue(all(right['vectors'].values()))
            self.assertFalse(any(wrong['vectors'].values()))
            with self.assertRaises(ValueError):
                audit_full(temp, SCHEMA, {'one.md'}, Path(temp) / 'vectors')

    def test_settings_vector_store_matches_its_embedding_model(self):
        from graphrag.config.load_config import load_config
        config = load_config(Path(__file__).resolve().parents[2])
        model = config.get_embedding_model_config(config.embed_text.embedding_model_id).model.rsplit('/', 1)[-1]
        self.assertEqual(Path(config.vector_store.db_uri).name, 'lancedb-' + model)
        sizes = {'text-embedding-3-small': 1536, 'text-embedding-3-large': 3072}
        self.assertEqual(config.vector_store.vector_size, sizes[model])
        self.assertEqual({schema.vector_size for schema in config.vector_store.index_schema.values()}, {sizes[model]})

    def test_ancestor_closure_includes_parent_and_handles_cycle(self):
        frame = pd.DataFrame([{'community': 1, 'parent': 2}, {'community': 2, 'parent': 3}, {'community': 3, 'parent': 1}])
        self.assertEqual(ancestor_closure(frame, {1}), {1, 2, 3})

    def test_repair_paths_cannot_escape_workspace_or_target_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            for value in ('..', '.'):
                with self.assertRaises(ValueError):
                    within(root, value)
            self.assertEqual(within(root, 'output'), root / 'output')

    def test_plan_is_read_only_and_finds_affected_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixture(root, blank=True, missing_entities=True)
            before = snapshot(root)
            plan = repair_plan(root, SCHEMA)
            self.assertEqual(plan['affected_source_files'], ['one.md'])
            self.assertEqual(plan['empty_or_invalid_communities'], [1])
            self.assertEqual(before, snapshot(root))

    def test_prompt_formats_without_unescaped_json_braces(self):
        path = Path(__file__).resolve().parents[2] / 'prompts/hust_community_report.txt'
        result = path.read_text(encoding='utf-8').format(input_text='Fictional data', max_report_length=1000)
        self.assertTrue(result.startswith('COMMUNITY_REPORT_HUST_V1'))
        self.assertIn('Fictional data', result)

    def test_graph_gate_runs_before_reports_exist(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixture(root)
            (root / 'community_reports.parquet').unlink()
            result = audit_full(root, SCHEMA, {'one.md'}, include_reports=False)
            self.assertTrue(result['stage_passed'])
            self.assertFalse(result['ready_to_activate'])
            self.assertEqual(result['scope'], 'graph')


class GuardAndRunnerTests(unittest.IsolatedAsyncioTestCase):
    async def test_bad_full_graph_stops_before_community_model_and_embedding(self):
        from graphrag.config.load_config import load_config
        from scripts.repair_index import TABLES
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            source = root / 'output'
            fixture(source, missing_entities=True)
            (root / 'input').mkdir()
            (root / 'input/one.md').write_text('Fictional document', encoding='utf-8')
            config = load_config(Path(__file__).resolve().parents[2])
            plan = repair_plan(source, SCHEMA)
            calls = []
            async def build(config, **kwargs):
                calls.append(list(config.workflows))
                for name in TABLES[:5]:
                    pd.read_parquet(source / (name + '.parquet')).to_parquet(Path(config.output_storage.base_dir) / (name + '.parquet'), index=False)
                return []
            with patch('graphrag.api.build_index', side_effect=build), \
                 patch('scripts.repair_index.install_completion_guard'), \
                 patch('scripts.repair_index.install_json_graph_extractor'), \
                 patch('scripts.repair_index.install_source_summarizer'):
                code = await execute(SimpleNamespace(mode='full', workers=1), root, config, SCHEMA, plan, source, source / 'vectors')
            self.assertEqual(code, 1)
            self.assertEqual(len(calls), 1)
            self.assertNotIn('create_community_reports', calls[0])
            self.assertNotIn('generate_text_embeddings', calls[0])
            result = json.loads(next((root / 'output_runs').glob('*/quality_report.json')).read_text(encoding='utf-8'))
            self.assertEqual(result['graph_gate']['errors']['chunks_without_entities'], 1)
            self.assertFalse(result['embedding_started'])
            self.assertTrue(result['source_unchanged'])

    async def test_guard_retries_empty_json_report_with_distinct_messages(self):
        events = []
        with patch('graphrag_llm.completion.register_completion') as register:
            install_completion_guard(['HocPhan'], events, community_validation=True)
        model = object.__new__(register.call_args.args[1])
        response = lambda value: SimpleNamespace(content=json.dumps(value), choices=[SimpleNamespace(finish_reason='stop')])
        with patch('graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async',
                   new_callable=AsyncMock, side_effect=[response({**PAYLOAD, 'summary': ''}), response(PAYLOAD)]) as network:
            result = await model.completion_async(messages='COMMUNITY_REPORT_HUST_V1\nFictional input')
        self.assertEqual(json.loads(result.content)['title'], PAYLOAD['title'])
        self.assertEqual(network.await_count, 2)
        self.assertNotEqual(network.call_args_list[0].kwargs['messages'], network.call_args_list[1].kwargs['messages'])
        # Only the retry may reason.
        self.assertNotIn('extra_body', network.call_args_list[0].kwargs)
        self.assertEqual(network.call_args_list[1].kwargs['extra_body'], {'thinking': {'type': 'enabled'}})
        self.assertEqual(events[-1]['kind'], 'community')

    async def test_guard_never_accepts_repeated_blank_reports(self):
        events = []
        with patch('graphrag_llm.completion.register_completion') as register:
            install_completion_guard(['HocPhan'], events, community_validation=True)
        model = object.__new__(register.call_args.args[1])
        response = SimpleNamespace(content=json.dumps({**PAYLOAD, 'summary': '', 'findings': []}),
                                   choices=[SimpleNamespace(finish_reason='stop')])
        with patch('graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async', new_callable=AsyncMock, return_value=response) as network:
            with self.assertRaises(ExtractionQualityError):
                await model.completion_async(messages='COMMUNITY_REPORT_HUST_V1\nFictional input')
        self.assertTrue(events[-1]['terminal'])
        # Three tries for a report; only the second reasons.
        self.assertEqual(network.await_count, 3)
        self.assertEqual([c.kwargs.get('extra_body') for c in network.call_args_list],
                         [None, {'thinking': {'type': 'enabled'}}, None])
        self.assertEqual([e['terminal'] for e in events], [False, False, True])

    async def test_last_attempt_trims_findings_from_the_models_own_report(self):
        from graphrag_llm.types import LLMCompletionResponse

        from graphrag.index.operations.summarize_communities.community_reports_extractor import CommunityReportResponse

        def response(value):
            reply = LLMCompletionResponse(id='fake', object='chat.completion', created=0, model='fake', choices=[
                {'index': 0, 'finish_reason': 'stop',
                 'message': {'role': 'assistant', 'content': json.dumps(value, ensure_ascii=False)}}])
            reply.formatted_response = CommunityReportResponse.model_validate(value)  # as LiteLLMCompletion sets it
            return reply
        for findings, expected in [([], [{'summary': PAYLOAD['title'], 'explanation': PAYLOAD['summary']}]),
                                   (PAYLOAD['findings'] * 11, PAYLOAD['findings'] * 10)]:
            events = []
            with patch('graphrag_llm.completion.register_completion') as register:
                install_completion_guard(['HocPhan'], events, community_validation=True)
            model = object.__new__(register.call_args.args[1])
            bad = {**PAYLOAD, 'findings': findings}
            replies = [response(bad), response(bad)]
            with patch('graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async',
                       new_callable=AsyncMock, side_effect=replies):
                result = await model.completion_async(messages='COMMUNITY_REPORT_HUST_V1\nFictional input')
            self.assertEqual(json.loads(result.choices[0].message.content)['findings'], expected)
            self.assertEqual([f.model_dump() for f in result.formatted_response.findings], expected)
            self.assertEqual([e['status'] for e in events], ['community_invalid_findings', 'accepted'])
            self.assertTrue(events[-1]['findings_trimmed'])

    async def test_selective_reports_reuses_only_unaffected_communities(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture(Path(temp))
            previous = pd.read_parquet(Path(temp) / 'community_reports.parquet')
            original = AsyncMock(return_value={'community': 2})
            run = selective_report_runner(previous, {2}, original)
            result = await run(1, 'context', 0, None, 'prompt', 100)
            self.assertEqual(result['title'], PAYLOAD['title'])
            original.assert_not_awaited()
            await run(2, 'context', 0, None, 'prompt', 100)
            original.assert_awaited_once()
            with self.assertRaises(ValueError):
                await run(3, 'context', 0, None, 'prompt', 100)

    async def test_staged_bad_reports_block_embedding_and_preserve_source(self):
        from graphrag.config.load_config import load_config
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            source = root / 'output'
            fixture(source, blank=True)
            (root / 'input').mkdir()
            (root / 'input/one.md').write_text('Fictional document', encoding='utf-8')
            config = load_config(Path(__file__).resolve().parents[2])
            plan = repair_plan(source, SCHEMA)
            before = snapshot(source)
            args = SimpleNamespace(mode='reports', workers=1)
            with patch('graphrag.api.build_index', new_callable=AsyncMock, return_value=[]) as build, \
                 patch('scripts.repair_index.install_completion_guard'):
                code = await execute(args, root, config, SCHEMA, plan, source, source / 'vectors')
            self.assertEqual(code, 1)
            build.assert_awaited_once()
            self.assertEqual(snapshot(source), before)
            reports = list((root / 'output_runs').glob('*/quality_report.json'))
            self.assertEqual(len(reports), 1)
            result = json.loads(reports[0].read_text(encoding='utf-8'))
            self.assertFalse(result['embedding_started'])
            self.assertFalse(result['activated'])
            self.assertTrue(result['source_unchanged'])


if __name__ == '__main__':
    unittest.main()
