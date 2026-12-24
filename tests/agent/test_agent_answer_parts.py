"""A regulations question of several parts: the answer reads the passages of every search of the run (2026-12-24)."""
from __future__ import annotations

from types import SimpleNamespace

from app.core.agent import answer as agent_answer
from app.schemas import Citation, RetrievalMode, RetrievalStatus
from app.contracts.regulations import RegulationSearchResult
from app.skill_runtime.student_qa import agent_tools as student_tools
from app.skill_runtime.student_qa.regulations.search import GRAPH_HEADER
from app.skill_runtime.student_qa.retrieval.api import merged_searches

LANGUAGE, CPA = 'Chuẩn ngoại ngữ đầu ra K68', 'CPA tối thiểu để tốt nghiệp'


def block(name: str) -> str:
    return f'[Nguồn: {name}.md | Điều {name}]\nNội dung {name}'


def search(*names: str, graph: str = '', linear: bool = True) -> RegulationSearchResult:
    context = '\n\n'.join([block(name) for name in names] + ([f'{GRAPH_HEADER}\n{graph}'] if graph else []))
    return RegulationSearchResult.model_construct(
        query='q', context=context, citations=[Citation.model_construct(id=name) for name in names],
        retrieval=RetrievalStatus.model_construct(linear=linear, graph=bool(graph)))


def test_merged_searches_keep_every_passage_once_and_one_summary():
    merged = merged_searches([search(linear=False), search('a', 'b', graph='tóm tắt 1'), search('b', 'c', graph='tóm tắt 2')])
    assert merged.context == '\n\n'.join([block('a'), block('b'), block('c'), f'{GRAPH_HEADER}\ntóm tắt 1'])
    assert [citation.id for citation in merged.citations] == ['a', 'b', 'c'] and merged.retrieval.linear


def step(query: str) -> dict:
    return {'tool': 'search_regulations', 'arguments': {'query': query}, 'result': {'found': True}}


GOAL = 'mình K68, CPA 1.9 thì có được xét không? còn ngoại ngữ cần bao nhiêu điểm?'


def composed(monkeypatch, trace: list[dict], goal='K68 cần ngoại ngữ gì, CPA bao nhiêu?', previous='') -> tuple[str, str]:
    seen = []
    found = {LANGUAGE: search('ngoai-ngu'), CPA: search('cpa'), 'Điều kiện xét tốt nghiệp là gì?': search('dieu-14')}
    monkeypatch.setattr(student_tools, 'previous_for', lambda question, topic: topic if question.startswith('Còn') else None)
    monkeypatch.setattr(student_tools, 'recent_search', found.get)

    def linear_search(query, mode):
        assert mode is RetrievalMode.LINEAR  # a part the app adds never pays for GraphRAG
        return search('phan-' + query.split()[0])

    def answer_searched(question, searched, previous=None, attachment=None):
        seen.append((question if previous is None else (question, previous), searched.context))
        return student_tools.ChatResponse(answer='ok', citations=[], retrieval=searched.retrieval, generated_by='fake')

    from app.skill_runtime.student_qa import runtime_service
    monkeypatch.setattr(runtime_service, 'service', SimpleNamespace(answer_searched=answer_searched, search=linear_search))
    agent_answer.compose(goal, trace, previous=previous)
    return seen[0]


def test_the_answer_reads_the_passages_of_every_part(monkeypatch):
    question, context = composed(monkeypatch, [step(LANGUAGE), step(CPA), step(CPA)])
    assert block('ngoai-ngu') in context and block('cpa') in context
    assert f'«{LANGUAGE}»; «{CPA}»' in question


def test_one_search_is_answered_as_before(monkeypatch):
    question, context = composed(monkeypatch, [step(CPA)])
    assert question == 'K68 cần ngoại ngữ gì, CPA bao nhiêu?' and context == block('cpa')


def test_a_part_the_model_did_not_search_is_searched_by_the_app(monkeypatch):
    question, context = composed(monkeypatch, [step(LANGUAGE)], GOAL, 'Điều kiện xét tốt nghiệp là gì?')
    for name in ('ngoai-ngu', 'dieu-14', 'phan-mình', 'phan-còn'):
        assert block(name) in context
    assert question.startswith(GOAL) and '«Điều kiện xét tốt nghiệp là gì?»' in question


def test_nothing_is_added_when_the_model_searched_every_part(monkeypatch):
    _, context = composed(monkeypatch, [step(LANGUAGE), step(CPA)], GOAL)
    assert context == block('ngoai-ngu') + '\n\n' + block('cpa')


def test_a_short_follow_up_is_answered_in_the_frame_of_the_earlier_question(monkeypatch):
    question, _ = composed(monkeypatch, [step(CPA)], 'Còn K67 thì sao?', 'Điều kiện xét tốt nghiệp là gì?')
    assert question == ('Còn K67 thì sao?', 'Điều kiện xét tốt nghiệp là gì?')


def test_question_parts():
    assert student_tools.question_parts(GOAL) == ['mình K68, CPA 1.9 thì có được xét không?',
                                                  'còn ngoại ngữ cần bao nhiêu điểm?']
    assert len(student_tools.question_parts('CPA 1.9 có được xét không, còn ngoại ngữ cần bao nhiêu')) == 2
    for one in ('Điều kiện xét tốt nghiệp là gì?', 'Em còn nợ môn thì có được xét không ạ?', 'Chào bạn! Học phí bao nhiêu? Cảm ơn'):
        assert student_tools.question_parts(one) == []


def test_a_question_of_several_parts_keeps_the_earlier_questions_passages(monkeypatch):
    _, context = composed(monkeypatch, [step(LANGUAGE), step(CPA)], GOAL, 'Điều kiện xét tốt nghiệp là gì?')
    assert context == '\n\n'.join([block('ngoai-ngu'), block('cpa'), block('dieu-14')])


def test_a_note_of_the_app_is_not_a_part_of_the_question(monkeypatch):
    note = agent_answer.SHOWN_BELOW
    assert note.startswith(student_tools.SYSTEM_NOTE)
    assert student_tools.question_parts(GOAL + note) == student_tools.question_parts(GOAL)
    assert student_tools.question_parts('GPA của mình bao nhiêu?' + note) == []


def test_the_regulations_writer_is_told_the_students_tables_follow(monkeypatch):
    table = {'tool': 'mcp__academic__get_gpa', 'arguments': {}, 'result': {'found': True, 'text': 'bảng'}}
    monkeypatch.setattr(agent_answer, '_verbatim', lambda name: name == table['tool'])
    monkeypatch.setattr(agent_answer.agent_tools, 'shows_result', lambda name: True)
    render = agent_answer.agent_tools.render_result
    monkeypatch.setattr(agent_answer.agent_tools, 'render_result',
                        lambda name, result: 'bảng' if name == table['tool'] else render(name, result))
    question, context = composed(monkeypatch, [table, step(CPA)])
    assert question == 'K68 cần ngoại ngữ gì, CPA bao nhiêu?' + agent_answer.SHOWN_BELOW
    assert context == block('cpa')
