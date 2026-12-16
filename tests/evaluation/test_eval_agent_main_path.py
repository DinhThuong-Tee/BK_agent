"""scripts/eval_agent_main_path.py: what it records of each model call and GraphRAG query (goal 3b), no model."""
from __future__ import annotations

from types import SimpleNamespace

from scripts import eval_agent_main_path as script
from app.skill_runtime.student_qa.regulations import graphrag_adapter

METRICS = '''2026-12-16 09:38:11.0118 - INFO - graphrag_llm.metrics.log_metrics_writer - Metrics for openai/x/text-embedding-3-large: {
  "attempted_request_count": 1,
  "responses_with_tokens": 1,
  "prompt_tokens": 65,
  "total_tokens": 65,
  "cost_per_response": 0.0
}
2026-12-16 09:38:11.0118 - INFO - graphrag_llm.metrics.log_metrics_writer - Metrics for openai/x/deepseek-flash: {
  "attempted_request_count": 1,
  "streaming_responses": 1,
  "tokens_per_response": 0.0
}
'''


def response(content, prompt, completion):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
                           usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion,
                                                 total_tokens=prompt + completion))


def test_each_model_call_keeps_its_name_time_tokens_and_decided_tool():
    from app.core import tracing

    calls = script.Calls()
    with calls.patch:
        with tracing.naming('agent-decide'):
            tracing.record_llm('m', {'messages': []}, lambda: response('{"tool": "finish"}', 10_000, 80), name='llm:agent')
        tracing.record_llm('m', {'messages': [], 'stream': True}, lambda: iter(()), name='llm:answer')
    assert [(item['name'], item.get('tool'), item.get('prompt_tokens'), item.get('stream')) for item in calls.detail] == [
        ('agent-decide', 'finish', 10_000, None), ('llm:answer', None, None, True)]
    assert calls.count == 2 and calls.tokens == 10_080


def test_a_graphrag_query_counts_its_time_its_logged_embedding_and_an_estimate(tmp_path, monkeypatch):
    (tmp_path / 'logs').mkdir()
    (tmp_path / 'prompts').mkdir()
    (tmp_path / 'logs' / 'query.log').write_text('older run\n' + METRICS, encoding='utf-8')
    (tmp_path / 'prompts' / 'local_search_system_prompt.txt').write_text('Trả lời ngắn gọn.', encoding='utf-8')

    def query(adapter, question):
        with (adapter.root / 'logs' / 'query.log').open('a', encoding='utf-8') as log:
            log.write(METRICS)
        return 'Bản tổng hợp của GraphRAG.', None
    monkeypatch.setattr(graphrag_adapter.MicrosoftGraphRAGAdapter, 'query', query)
    calls = script.Calls()
    adapter = graphrag_adapter.MicrosoftGraphRAGAdapter(tmp_path, tmp_path / 'output', True)
    with calls.graph_patch:
        assert adapter.query('Điều kiện tốt nghiệp?') == ('Bản tổng hợp của GraphRAG.', None)
    item = calls.detail[0]
    assert item['name'] == 'graphrag' and item['embedding_tokens'] == 65  # only what this query wrote
    encode = script.o200k().encode
    assert item['prompt_tokens_estimate'] == (len(encode('Trả lời ngắn gọn.')) + script.GRAPH_CONTEXT_TOKENS
                                              + len(encode('Điều kiện tốt nghiệp?')))
    assert item['completion_tokens_estimate'] == len(encode('Bản tổng hợp của GraphRAG.'))
    assert calls.count == 0 and calls.tokens == 0  # the app's own model calls stay apart


def test_the_summary_has_percentiles_and_graph_tokens_apart():
    graph = {'name': 'graphrag', 'seconds': 20.0, 'embedding_tokens': 65, 'prompt_tokens_estimate': 12_700,
             'completion_tokens_estimate': 300}
    decide = {'name': 'agent-decide', 'seconds': 2.0, 'prompt_tokens': 17_000, 'completion_tokens': 80,
              'tool': 'mcp__mcp_servers__search_regulations'}
    part = [{'seconds': seconds, 'tokens': 18_000, 'calls': [decide]} for seconds in (5, 6, 7)]
    part.append({'seconds': 30, 'tokens': 18_000, 'calls': [decide, graph]})
    summary = script.latency(part)
    assert (summary['p50_seconds'], summary['p95_seconds']) == (6, 30)
    assert summary['tokens_per_turn'] == 18_000 and summary['graph_queries_per_turn'] == 0.25
    assert summary['graph_tokens_per_turn_estimate'] == round(13_065 / 4)
    assert summary['all_tokens_per_turn_estimate'] == 18_000 + round(13_065 / 4)
    assert summary['decided_tools'] == {'mcp__mcp_servers__search_regulations': 4}
    assert summary['per_turn_by_call']['agent-decide']['seconds_per_call'] == 2.0
