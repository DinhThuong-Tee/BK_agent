import json
import hashlib
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from app.skill_runtime.student_qa.indexing.indexing_quality import ExtractionQualityError
from app.skill_runtime.student_qa.indexing.json_graph_extraction import graph_schema, install_json_graph_extractor, json_to_records, json_transport, merge_grounded_endpoints

TYPES = ['HocPhan', 'ToChuc']
RELATIONS = {'YEU_CAU', 'QUAN_LY'}
GRAPH = {'entities': [{'name': 'zz101', 'type': 'HocPhan', 'description': 'Môn giả lập thứ nhất.'},
                      {'name': 'zz100', 'type': 'HocPhan', 'description': 'Môn giả lập thứ hai.'}],
         'relationships': [{'source': 'zz101', 'target': 'zz100', 'relation': 'YEU_CAU',
                            'description': 'ZZ101 yêu cầu ZZ100 trong ví dụ giả lập.', 'weight': 8}]}


def payload():
    return json.loads(json.dumps(GRAPH))


class ConversionTests(unittest.TestCase):
    def test_grounded_endpoint_addition_preserves_original_graph(self):
        graph = payload()
        missing = graph['entities'].pop()
        addition = {**missing, 'evidence': 'ZZ100 is a fictional course.'}
        merged = json.loads(merge_grounded_endpoints(json.dumps(graph), json.dumps({'entities': [addition]}),
                                                    '## Source\nZZ100 is a fictional course.'))
        self.assertEqual(merged['relationships'], graph['relationships'])
        self.assertEqual(merged['entities'][0], graph['entities'][0])
        self.assertEqual(self.convert(merged)[1], {'entities': 2, 'relationships': 1})

    def test_endpoint_addition_requires_name_and_quote_in_source(self):
        graph = payload()
        missing = graph['entities'].pop()
        for evidence, source in [('ZZ100 fake claim', 'ZZ100 is real.'), ('a course', 'a course'),
                                 ('ZZ1000', 'ZZ1000')]:
            with self.subTest(evidence=evidence), self.assertRaises(ExtractionQualityError):
                merge_grounded_endpoints(json.dumps(graph), json.dumps({'entities': [
                    {**missing, 'evidence': evidence}]}), source)

    def test_endpoint_additions_cannot_replace_existing_nodes_or_leave_gaps(self):
        graph = payload()
        graph['entities'].pop()
        for additions in [[], [{**graph['entities'][0], 'evidence': 'zz101'}]]:
            with self.subTest(additions=additions), self.assertRaises(ExtractionQualityError):
                merge_grounded_endpoints(json.dumps(graph), json.dumps({'entities': additions}), 'zz101 zz100')

    def convert(self, value, finish='stop'):
        return json_to_records(json.dumps(value, ensure_ascii=False), finish, TYPES, RELATIONS)

    def test_valid_json_round_trips_through_actual_graphrag_parser(self):
        from graphrag.index.operations.extract_graph.graph_extractor import GraphExtractor
        records, counts = self.convert(GRAPH)
        entities, relationships = GraphExtractor._process_result(None, records, 'fictional-chunk', '<|>', '##')
        self.assertEqual(counts, {'entities': 2, 'relationships': 1})
        self.assertEqual(len(entities), 2)
        self.assertEqual(len(relationships), 1)
        self.assertIn('<|>8)', records)
        self.assertIn('[YEU_CAU]', records)

    def test_missing_weight_is_rejected_not_defaulted(self):
        value = payload()
        del value['relationships'][0]['weight']
        with self.assertRaisesRegex(ExtractionQualityError, 'json_schema_invalid'):
            self.convert(value)

    def test_unknown_endpoint_type_and_relation_are_rejected(self):
        for field, target, changed in [('target', 'relationship', 'MISSING'), ('relation', 'relationship', 'THAM_KHAO'), ('type', 'entity', 'HOTRO')]:
            value = payload()
            value['relationships' if target == 'relationship' else 'entities'][0][field] = changed
            with self.subTest(field=field), self.assertRaises(ExtractionQualityError):
                self.convert(value)

    def test_empty_graph_requires_review_without_inventing_nodes(self):
        with self.assertRaisesRegex(ExtractionQualityError, 'no_entities_requires_review'):
            self.convert({'entities': [], 'relationships': []})
        value = payload()
        value['relationships'] = []
        self.assertEqual(self.convert(value)[1]['relationships'], 0)

    def test_truncation_or_markdown_cannot_become_success(self):
        with self.assertRaisesRegex(ExtractionQualityError, 'not_finished'):
            self.convert(GRAPH, 'length')
        with self.assertRaises(ExtractionQualityError):
            json_to_records('```json\n' + json.dumps(GRAPH) + '\n```', 'stop', TYPES, RELATIONS)

    def test_delimiter_injection_and_blank_descriptions_are_rejected(self):
        for description in ['bad ## record', 'bad <|> field', ' ', '<|COMPLETE|>']:
            value = payload()
            value['entities'][0]['description'] = description
            with self.subTest(description=description), self.assertRaises(ExtractionQualityError):
                self.convert(value)

    def test_duplicate_entities_and_self_edges_are_rejected(self):
        value = payload()
        value['entities'].append(dict(value['entities'][0]))
        with self.assertRaisesRegex(ExtractionQualityError, 'duplicate_entity_title'):
            self.convert(value)
        value = payload()
        value['relationships'][0]['target'] = 'zz101'
        with self.assertRaisesRegex(ExtractionQualityError, 'self_relationship'):
            self.convert(value)

    def test_numeric_and_extra_fields_are_strict(self):
        for change in [{'weight': '8'}, {'weight': True}, {'weight': 0}, {'weight': 11}, {'weight': float('nan')}, {'confirmed': True}]:
            value = payload()
            value['relationships'][0].update(change)
            with self.subTest(change=change), self.assertRaises(ExtractionQualityError):
                self.convert(value)

    def test_schema_enumerates_types_labels_and_requires_weight(self):
        schema = graph_schema(TYPES, RELATIONS)
        self.assertEqual(schema['$defs']['Entity']['properties']['type']['enum'], TYPES)
        self.assertIn('weight', schema['$defs']['Relationship']['required'])
        self.assertFalse(schema['additionalProperties'])

    def test_reviewed_aliases_merge_exact_names_only(self):
        aliases = {'BAN ĐÀO TẠO': ['Phòng Đào tạo'], 'FAMI': ['Khoa Toán - Tin']}
        graph = {'entities': [
            {'name': 'Phòng Đào tạo', 'type': 'ToChuc', 'description': 'Tiếp nhận đơn tại 202A-C1.'},
            {'name': 'Ban Đào tạo', 'type': 'ToChuc', 'description': 'Phụ trách thủ tục học tập.'},
            {'name': 'Phòng Đào tạo sau đại học', 'type': 'ToChuc', 'description': 'Đơn vị khác, không gộp.'},
            {'name': 'Khoa Toán - Tin', 'type': 'ToChuc', 'description': 'Đơn vị phụ trách MI1111.'}],
            'relationships': [{'source': 'Phòng Đào tạo', 'target': 'Khoa Toán - Tin', 'relation': 'QUAN_LY',
                               'description': 'Quan hệ giả lập.', 'weight': 5}]}
        records, _ = json_to_records(json.dumps(graph), 'stop', ['ToChuc'], {'QUAN_LY'}, aliases)
        entity_lines = [line for line in records.split('\n##\n') if line.startswith('("entity"')]
        self.assertEqual(len(entity_lines), 3)  # two names of Ban Đào tạo merged into one record
        self.assertIn('("entity"<|>BAN ĐÀO TẠO<|>ToChuc<|>Tiếp nhận đơn tại 202A-C1. Phụ trách thủ tục học tập.)', records)
        self.assertIn('PHÒNG ĐÀO TẠO SAU ĐẠI HỌC', records)  # not an exact alias: kept as extracted
        self.assertIn('("relationship"<|>BAN ĐÀO TẠO<|>FAMI<|>[QUAN_LY]', records)
        plain, _ = json_to_records(json.dumps(graph), 'stop', ['ToChuc'], {'QUAN_LY'})
        self.assertIn('PHÒNG ĐÀO TẠO<|>', plain)  # without aliases nothing is renamed

    def test_json_prompt_formats_for_graph_extractor(self):
        path = Path(__file__).resolve().parents[2] / 'prompts/extract_graph_json.txt'
        text = path.read_text(encoding='utf-8').format(input_text='Fictional data', entity_types='HocPhan,ToChuc')
        self.assertTrue(text.startswith('JSON_GRAPH_HUST_V1'))


class AdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_reviewed_repair_uses_source_evidence_without_extra_api_call(self):
        graph = payload()
        missing = graph['entities'].pop()
        raw = json.dumps(graph)
        repairs = {hashlib.sha256(raw.encode()).hexdigest(): {'entities': [
            {**missing, 'evidence': 'ZZ100 is a fictional course.'}]}}
        events = []
        with patch('graphrag_llm.completion.register_completion') as register:
            install_json_graph_extractor(TYPES, RELATIONS, events, reviewed_repairs=repairs)
        model = object.__new__(register.call_args.args[1])
        with patch('graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async', new_callable=AsyncMock,
                   return_value=self.response(raw)) as api:
            await model.completion_async(messages=[{'role': 'user', 'content':
                'ĐOẠN NGUỒN:\nZZ100 is a fictional course.'}])
        self.assertEqual(api.await_count, 1)
        self.assertEqual(events[-1]['reviewed_endpoint_entities'], 1)

    async def test_adapter_adds_grounded_missing_node_without_changing_relationship(self):
        events = []
        model = self.model(events)
        graph = payload()
        missing = graph['entities'].pop()
        additions = {'entities': [{**missing, 'evidence': 'ZZ100 is a fictional course.'}]}
        with patch('graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async', new_callable=AsyncMock,
                   side_effect=[self.response(json.dumps(graph)), self.response(json.dumps(additions))]) as api:
            result = await model.completion_async(messages=[{'role': 'user', 'content':
                'JSON_GRAPH_HUST_V1\nĐOẠN NGUỒN:\nZZ100 is a fictional course.'}])
        self.assertEqual(api.await_count, 2)
        self.assertEqual(events[-1]['added_endpoint_entities'], 1)
        self.assertIn('ZZ100', result.content)

    async def test_rejected_endpoint_repair_is_discarded_and_chunk_gets_normal_retry(self):
        events = []
        model = self.model(events)
        graph = payload()
        missing = graph['entities'].pop()
        bad_repair = self.response(json.dumps({'entities': [{**missing, 'evidence': 'ZZ100 invented'}]}))
        with patch('graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async', new_callable=AsyncMock,
                   side_effect=[self.response(json.dumps(graph)), bad_repair, self.response(json.dumps(GRAPH))]) as api:
            result = await model.completion_async(messages=[{'role': 'user', 'content':
                'JSON_GRAPH_HUST_V1\nĐOẠN NGUỒN:\nZZ100 is a fictional course. ZZ101 too.'}])
        self.assertEqual(api.await_count, 3)
        self.assertEqual([(e['status'], e['terminal']) for e in events[:1]], [('endpoint_repair_failed', False)])
        self.assertIn('unsupported_evidence', events[0]['reason'])
        self.assertEqual(events[-1]['status'], 'accepted')
        self.assertIn('ZZ100', result.content)

    async def test_endpoint_still_missing_after_retry_stops_the_run(self):
        events = []
        model = self.model(events)
        graph = payload()
        missing = graph['entities'].pop()
        bad_repair = self.response(json.dumps({'entities': [{**missing, 'evidence': 'ZZ100 invented'}]}))
        with patch('graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async', new_callable=AsyncMock,
                   side_effect=[self.response(json.dumps(graph)), bad_repair, self.response(json.dumps(graph))]) as api:
            with self.assertRaisesRegex(ExtractionQualityError, 'unknown_relationship_endpoint'):
                await model.completion_async(messages=[{'role': 'user', 'content': 'ĐOẠN NGUỒN:\nZZ101 only.'}])
        self.assertEqual(api.await_count, 3)
        self.assertTrue(events[-1]['terminal'])

    def response(self, content, finish='stop'):
        from graphrag_llm.types import LLMCompletionResponse
        return LLMCompletionResponse(id='fake', object='chat.completion', created=0, model='fake',
            choices=[{'index': 0, 'finish_reason': finish, 'message': {'role': 'assistant', 'content': content}}])

    def model(self, events):
        with patch('graphrag_llm.completion.register_completion') as register:
            install_json_graph_extractor(TYPES, RELATIONS, events)
        self.assertEqual(register.call_args.args[0], 'json_graph')
        return object.__new__(register.call_args.args[1])

    async def test_transport_replaces_none_with_json_object_before_cache(self):
        inner = AsyncMock(return_value='result')
        self.assertEqual(await json_transport(inner)(messages=[], response_format=None), 'result')
        self.assertEqual(inner.call_args.kwargs['response_format'], {'type': 'json_object'})

    async def test_adapter_returns_records_and_retries_once_with_new_messages(self):
        events = []
        model = self.model(events)
        invalid = payload()
        del invalid['relationships'][0]['weight']
        with patch('graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async', new_callable=AsyncMock,
                   side_effect=[self.response(json.dumps(invalid)), self.response(json.dumps(GRAPH))]) as api:
            result = await model.completion_async(messages='JSON_GRAPH_HUST_V1\nfictional source')
        self.assertTrue(result.content.startswith('("entity"'))
        self.assertIn('json_schema_invalid', events[0]['status'])
        self.assertEqual(events[-1]['status'], 'accepted')
        self.assertNotEqual(api.call_args_list[0].kwargs['messages'], api.call_args_list[1].kwargs['messages'])
        # Only the retry may reason: the first call keeps the configured setting.
        self.assertNotIn('extra_body', api.call_args_list[0].kwargs)
        self.assertEqual(api.call_args_list[1].kwargs['extra_body'], {'thinking': {'type': 'enabled'}})
        # A missing weight: the retry shows the model its own answer and names the field.
        retry = api.call_args_list[1].kwargs['messages']
        self.assertEqual(retry[-2], {'role': 'assistant', 'content': json.dumps(invalid)})
        self.assertIn('thiếu trường weight', retry[-1]['content'])

    async def test_terminal_failure_prevents_more_model_calls(self):
        events = []
        model = self.model(events)
        with patch('graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async', new_callable=AsyncMock,
                   return_value=self.response('{}')) as api:
            with self.assertRaises(ExtractionQualityError):
                await model.completion_async(messages='fictional source one')
            with self.assertRaisesRegex(ExtractionQualityError, 'run_halted'):
                await model.completion_async(messages='fictional source two')
        self.assertEqual(api.await_count, 2)
        self.assertTrue(events[-1]['terminal'])

    async def test_truncation_gets_one_compact_retry_then_halts(self):
        events = []
        model = self.model(events)
        with patch('graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async', new_callable=AsyncMock,
                   return_value=self.response('', 'length')) as api:
            with self.assertRaises(ExtractionQualityError):
                await model.completion_async(messages='fictional source')
        self.assertEqual(api.await_count, 2)
        self.assertIn('bị cắt', api.await_args_list[1].kwargs['messages'][-1]['content'])
        self.assertEqual([e['terminal'] for e in events], [False, True])
        self.assertEqual(events[0]['finish_reason'], 'length')

    async def test_truncation_then_compact_answer_is_accepted(self):
        events = []
        model = self.model(events)
        with patch('graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async', new_callable=AsyncMock,
                   side_effect=[self.response('', 'length'), self.response(json.dumps(GRAPH))]):
            result = await model.completion_async(messages='JSON_GRAPH_HUST_V1\nfictional source')
        self.assertTrue(result.content.startswith('("entity"'))
        self.assertEqual(events[-1]['status'], 'accepted')

    async def test_content_filter_stops_without_retry(self):
        events = []
        model = self.model(events)
        with patch('graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async', new_callable=AsyncMock,
                   return_value=self.response('', 'content_filter')) as api:
            with self.assertRaises(ExtractionQualityError):
                await model.completion_async(messages='fictional source')
        self.assertEqual(api.await_count, 1)
        self.assertTrue(events[-1]['terminal'])


if __name__ == '__main__':
    unittest.main()
