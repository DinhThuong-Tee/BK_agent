"""The answer of a main-path agent run (app/core/agent/answer.py; docs/agent_main_path_plan.md 5d)."""
from __future__ import annotations

import dataclasses
import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.core.agent import answer as agent_answer
from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.core.clock import LOCAL_TZ
from app.core.tasks import intents as task_intents
from app.core.tasks.helpers import reply
from app.core.tasks.intent_schema import Intent
from app.skill_runtime.student_qa import service as service_module
from app.skill_runtime.student_qa.retrieval import api as retrieval_api
from app.skill_runtime.student_qa.runtime_service import service
from app.skill_runtime.timetable_lookup import agent_tools as timetable_tools
from tests.student_qa.test_retrieval_api import searched

NOW = datetime(2026, 12, 3, 9, 30, tzinfo=LOCAL_TZ)


@pytest.fixture
def main_path(monkeypatch):
    monkeypatch.setattr(agent_tools, 'settings', dataclasses.replace(agent_tools.settings, agent_main_path=True))
    monkeypatch.setattr(agent_runtime.chat_store, 'put_state', lambda session, state: None)
    retrieval_api._recent.clear()


def run(monkeypatch, *decisions, goal='Quy định đầu ra tiếng anh?'):
    steps = iter([agent_runtime.Decision(tool=name, arguments=arguments) for name, arguments in decisions])
    monkeypatch.setattr(agent_runtime, 'decide', lambda context, timeout: next(steps))
    state = {'pending': None, 'history': []}
    result = agent_runtime.run(object(), Intent(action='agent_run'), state, 'session', NOW, goal)
    return result, state


class Writer:
    """The agent model that writes the answer: records what it was sent, answers ``text``."""

    def __init__(self, monkeypatch, text='Lớp IT3080 học thứ 3, xem [TKB](https://ctt.hust.edu.vn/tkb).'):
        self.sent = []
        writer = self

        class Completions:
            def create(self, **kwargs):
                writer.sent.append(kwargs)
                message = SimpleNamespace(content=text)
                return SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop', message=message)])

        monkeypatch.setattr(task_intents, 'OpenAI', lambda **kwargs: SimpleNamespace(chat=SimpleNamespace(
            completions=Completions())))


def test_regulations_answer_reuses_the_search_and_its_sources(main_path, monkeypatch):
    calls = []
    monkeypatch.setattr(service, 'search', lambda query, mode=None: calls.append(query) or searched())
    monkeypatch.setattr(service_module.StudentAdvisoryService, '_generate',
                        lambda self, question, context, *args, **kwargs: (f'Trả lời: {question}', 'deepseek'))
    result, state = run(monkeypatch, ('search_regulations', {'query': 'đầu ra tiếng anh'}), ('finish', {}))
    assert calls == ['đầu ra tiếng anh']  # searched once: the answer step reused it
    assert result.answer == 'Trả lời: Quy định đầu ra tiếng anh?'  # the student's own words
    assert result.citations and result.citations[0].url == 'https://ctt.hust.edu.vn/a'
    assert 'https://ctt.hust.edu.vn/a' in result.links
    assert {'type': 'builtin_skill', 'skill_id': 'student-qa'} in result.actions
    assert state['agent_run']['status'] == 'completed'


def test_no_cited_passage_is_refused_without_a_model(main_path, monkeypatch):
    monkeypatch.setattr(service, 'search', lambda query, mode=None: searched(linear=False))
    monkeypatch.setattr(service_module.StudentAdvisoryService, '_generate',
                        lambda *args, **kwargs: pytest.fail('no answer model without a cited passage'))
    result, _ = run(monkeypatch, ('search_regulations', {'query': 'giá bitcoin'}), ('finish', {}))
    assert result.answer.startswith('Mình chưa tìm thấy căn cứ') and result.task_status == 'needs_information'


def test_other_tools_are_answered_by_the_agent_model_from_their_results(main_path, monkeypatch):
    monkeypatch.setattr(timetable_tools.lookup, 'answer', lambda query: ('| IT3080 | Thứ 3 | https://ctt.hust.edu.vn/tkb |', 'done'))
    writer = Writer(monkeypatch)
    result, _ = run(monkeypatch, ('read_timetable', {'query': 'IT3080'}), ('finish', {}), goal='Lớp IT3080 học khi nào?')
    assert result.answer.startswith('Lớp IT3080 học thứ 3') and result.task_status == 'done'
    assert result.links == ['https://ctt.hust.edu.vn/tkb']  # only addresses from the tool's results
    sent = writer.sent[0]['messages']
    assert agent_answer.WRITE_TASK in sent[0]['content'] and sent[0]['content'].startswith('# Danh tính')
    payload = json.loads(sent[1]['content'])
    assert payload['goal'] == 'Lớp IT3080 học khi nào?' and 'IT3080' in payload['results'][0]


def test_finish_without_results_sends_no_results(main_path, monkeypatch):
    writer = Writer(monkeypatch, text='App chưa làm được việc này.')
    result, _ = run(monkeypatch, ('finish', {}), goal='Viết giúp mình một bài thơ')
    assert json.loads(writer.sent[0]['messages'][1]['content'])['results'] == []
    assert result.answer == 'App chưa làm được việc này.' and result.links == []


def test_the_attached_image_reaches_the_answer_model(main_path, monkeypatch):
    # "đọc ảnh" with an image: the step model saw the OCR text and finished, but the answer model did not get it
    # and asked the student to attach the image (2026-12-04).
    writer = Writer(monkeypatch, text='Ảnh ghi: Lịch thi IT3080 ngày 20/12.')
    steps = iter([agent_runtime.Decision(tool='finish', step='Đọc nội dung ảnh đã gửi')])
    monkeypatch.setattr(agent_runtime, 'decide', lambda context, timeout: next(steps))
    state = {'pending': None, 'history': []}
    result = agent_runtime.run(object(), Intent(action='agent_run'), state, 'session', NOW, 'đọc ảnh',
                               'Lịch thi IT3080 ngày 20/12')
    payload = json.loads(writer.sent[0]['messages'][1]['content'])
    assert payload['goal'] == 'đọc ảnh' and 'IT3080' in payload['attachment']
    assert result.answer.startswith('Ảnh ghi') and result.task_status == 'done'


def run_with_file(monkeypatch, *decisions, goal, attachment):
    steps = iter([agent_runtime.Decision(tool=name, arguments=arguments) for name, arguments in decisions])
    monkeypatch.setattr(agent_runtime, 'decide', lambda context, timeout: next(steps))
    state = {'pending': None, 'history': []}
    return agent_runtime.run(object(), Intent(action='agent_run'), state, 'session', NOW, goal, attachment)


def test_the_regulations_answer_reads_the_attached_file(main_path, monkeypatch):
    calls, seen = [], []
    monkeypatch.setattr(service, 'search', lambda query, mode=None: calls.append(query) or searched())
    monkeypatch.setattr(service_module.StudentAdvisoryService, '_generate',
                        lambda self, question, context, previous=None, attachment=None, **kwargs:
                        seen.append(attachment) or ('Theo tệp bạn gửi, hạn nộp là 20/12.', 'deepseek'))
    result = run_with_file(monkeypatch, ('search_regulations', {'query': 'hạn nộp học bổng'}), ('finish', {}),
                           goal='Hạn nộp trong ảnh này đúng quy định không?', attachment='Hạn nộp hồ sơ: 20/12')
    assert calls == ['hạn nộp học bổng']  # the file is not searched
    assert seen == ['Hạn nộp hồ sơ: 20/12']
    assert result.citations and {'type': 'builtin_skill', 'skill_id': 'document-reader'} in result.actions


def test_a_question_about_the_file_is_answered_without_a_cited_passage(main_path, monkeypatch):
    monkeypatch.setattr(service, 'search', lambda query, mode=None: searched(linear=False))
    monkeypatch.setattr(service_module.StudentAdvisoryService, '_generate',
                        lambda *args, **kwargs: ('Theo tệp bạn gửi, đây là thông báo thi.', 'deepseek'))
    result = run_with_file(monkeypatch, ('search_regulations', {'query': 'tóm tắt'}), ('finish', {}),
                           goal='Tóm tắt giúp mình', attachment='Thông báo lịch thi cuối kỳ')
    assert result.answer.startswith('Theo tệp bạn gửi')
    assert {'type': 'builtin_skill', 'skill_id': 'document-reader'} in result.actions


def test_no_cited_passage_and_an_unread_file_is_still_refused(main_path, monkeypatch):
    monkeypatch.setattr(service, 'search', lambda query, mode=None: searched(linear=False))
    monkeypatch.setattr(service_module.StudentAdvisoryService, '_generate',
                        lambda *args, **kwargs: ('trích đoạn', 'grounded-fallback'))
    result = run_with_file(monkeypatch, ('search_regulations', {'query': 'tóm tắt'}), ('finish', {}),
                           goal='Tóm tắt giúp mình', attachment='Thông báo lịch thi cuối kỳ')
    assert result.answer.startswith('Mình chưa tìm thấy căn cứ') and result.task_status == 'needs_information'


def test_no_attachment_sends_none(main_path, monkeypatch):
    writer = Writer(monkeypatch, text='Chào bạn.')
    run(monkeypatch, ('finish', {}), goal='Xin chào')
    assert 'attachment' not in json.loads(writer.sent[0]['messages'][1]['content'])


def test_an_empty_answer_stops_the_run_without_pretending(main_path, monkeypatch):
    Writer(monkeypatch, text='  ')
    result, state = run(monkeypatch, ('finish', {}), goal='Xin chào bạn ơi giúp mình')
    assert result.task_status == 'unavailable' and 'Chưa soạn được câu trả lời' in result.answer
    assert state['agent_run']['status'] == 'interrupted'


def test_flag_off_finish_still_shows_the_results(monkeypatch):
    monkeypatch.setattr(agent_runtime.chat_store, 'put_state', lambda session, state: None)
    monkeypatch.setattr(agent_answer, 'compose', lambda *args: pytest.fail('the calendar loop has no answer step'))
    monkeypatch.setattr(service, 'search', lambda query, mode=None: searched())
    result, _ = run(monkeypatch, ('search_regulations', {'query': 'đầu ra tiếng anh'}), ('finish', {}))
    assert result.answer.startswith('Trích từ quy chế:')


def test_main_path_limits_come_from_the_settings(main_path, monkeypatch):
    monkeypatch.setattr(agent_runtime, 'settings', dataclasses.replace(agent_runtime.settings, agent_max_steps=2,
                                                                         agent_max_seconds=60))
    assert agent_runtime.limits() == (2, 60)
    monkeypatch.setattr(timetable_tools.lookup, 'answer', lambda query: (f'Bảng lớp {query}', 'done'))
    writer = Writer(monkeypatch)
    result, state = run(monkeypatch, ('read_timetable', {'query': 'IT3080'}), ('read_timetable', {'query': 'IT3081'}),
                        ('finish', {}))
    assert result.task_status == 'partial' and 'đã hết 2 bước' in result.answer  # both reads are answered from
    sent = result.answer + json.dumps(writer.sent, ensure_ascii=False, default=str)
    assert 'Bảng lớp IT3080' in sent and 'Bảng lớp IT3081' in sent
    assert state['agent_run']['status'] == 'paused_limit'


def test_a_last_read_on_the_last_step_is_answered_as_usual(main_path, monkeypatch):
    monkeypatch.setattr(agent_runtime, 'settings', dataclasses.replace(agent_runtime.settings, agent_max_steps=1))
    Writer(monkeypatch)
    result, state = slow_run(monkeypatch, timetable_step(last=True))
    assert result.task_status == 'done' and 'đã hết' not in result.answer
    assert state['agent_run']['status'] == 'completed'


def test_steps_used_up_with_nothing_read_says_so(main_path, monkeypatch):
    monkeypatch.setattr(agent_runtime, 'settings', dataclasses.replace(agent_runtime.settings, agent_max_steps=1))
    result, state = run(monkeypatch, ('read_timetable', {'wrong': 'field'}))
    assert result.task_status == 'waiting' and 'giới hạn 1 bước' in result.answer
    assert state['agent_run']['status'] == 'paused_limit'


def slow_run(monkeypatch, *decisions, read_seconds=0, decide_seconds=0):
    """A run on a fake clock: each read_timetable takes ``read_seconds``, each decision ``decide_seconds``."""
    now = [0.0]
    monkeypatch.setattr(agent_runtime.clock, 'monotonic', lambda: now[0])

    def lookup(query):
        now[0] += read_seconds
        return f'Bảng lớp {query}', 'done'

    steps = iter(decisions)

    def decide(context, timeout):
        now[0] += decide_seconds
        return next(steps)

    monkeypatch.setattr(timetable_tools.lookup, 'answer', lookup)
    monkeypatch.setattr(agent_runtime, 'decide', decide)
    state = {'pending': None, 'history': []}
    result = agent_runtime.run(object(), Intent(action='agent_run'), state, 'session', NOW, 'Lớp IT3080 học lúc nào?')
    return result, state


def timetable_step(query='IT3080', **fields):
    return agent_runtime.Decision(tool='read_timetable', arguments={'query': query}, **fields)


def test_a_last_read_that_used_up_the_time_is_still_answered(main_path, monkeypatch):
    """A portal sign-in of two minutes: the read marked last came in, so its answer is written (agent-review H1)."""
    writer = Writer(monkeypatch)
    result, state = slow_run(monkeypatch, timetable_step(last=True), read_seconds=125)
    assert 'Bảng lớp IT3080' in result.answer + json.dumps(writer.sent, ensure_ascii=False, default=str)
    assert result.task_status == 'done' and 'đã hết' not in result.answer
    assert state['agent_run']['status'] == 'completed'


def test_out_of_time_answers_from_what_was_read_and_can_go_on(main_path, monkeypatch):
    writer = Writer(monkeypatch)
    result, state = slow_run(monkeypatch, timetable_step(), read_seconds=125)
    assert 'Bảng lớp IT3080' in result.answer + json.dumps(writer.sent, ensure_ascii=False, default=str)
    assert result.task_status == 'partial' and 'đã hết 120 giây' in result.answer
    assert state['agent_run']['status'] == 'paused_limit'  # "tiếp tục" goes on from the read


def test_a_finish_decided_past_the_time_is_answered(main_path, monkeypatch):
    Writer(monkeypatch)
    result, state = slow_run(monkeypatch, timetable_step(), agent_runtime.Decision(tool='finish'), decide_seconds=70)
    assert result.task_status == 'done' and state['agent_run']['status'] == 'completed'


def test_out_of_time_with_nothing_read_says_so(main_path, monkeypatch):
    result, state = slow_run(monkeypatch, timetable_step(), decide_seconds=125)
    assert result.task_status == 'waiting' and 'giới hạn 8 bước hoặc 120 giây' in result.answer
    assert state['agent_run']['status'] == 'paused_limit'


def test_out_of_time_and_the_answer_fails_keeps_the_run(main_path, monkeypatch):
    Writer(monkeypatch, text='  ')
    monkeypatch.setattr(agent_answer, '_verbatim', lambda name: False)
    result, state = slow_run(monkeypatch, timetable_step(), read_seconds=125)
    assert result.task_status == 'unavailable' and state['agent_run']['status'] == 'interrupted'
    assert state['agent_run']['trace'][0]['result']


def test_flag_off_keeps_the_calendar_loop_limits():
    assert agent_runtime.limits() == (agent_runtime.MAX_STEPS, agent_runtime.MAX_SECONDS) == (6, 90)


class StreamingWriter:
    """The agent model streaming its answer in pieces when asked to (stream=True), whole otherwise."""

    def __init__(self, monkeypatch, pieces):
        self.sent = []
        writer = self

        class Completions:
            def create(self, **kwargs):
                writer.sent.append(kwargs)
                if not kwargs.get('stream'):
                    message = SimpleNamespace(content=''.join(pieces))
                    return SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop', message=message)])
                return iter([SimpleNamespace(choices=[SimpleNamespace(finish_reason=None,
                                                                      delta=SimpleNamespace(content=piece))])
                             for piece in pieces])

        monkeypatch.setattr(task_intents, 'OpenAI', lambda **kwargs: SimpleNamespace(chat=SimpleNamespace(
            completions=Completions())))


def listened(work):
    """Run ``work`` inside a streamed turn; returns (its result, the sink's events, the turn's steps)."""
    from app.core import progress
    events, turn = [], progress.Turn()
    with progress.reporting_to(lambda kind, payload: events.append((kind, payload)), turn):
        result = work()
    return result, events, turn.steps


def timetable(monkeypatch):
    monkeypatch.setattr(timetable_tools.lookup, 'answer', lambda query: ('| IT3080 | Thứ 3 |', 'done'))


def test_the_agent_answer_streams_while_the_chat_listens(main_path, monkeypatch):
    timetable(monkeypatch)
    words = ['Lớp IT3080 ', 'học vào thứ 3, ', 'tiết 1 đến tiết 3, ', 'ở phòng D9-301. ', 'Bạn nhớ mang theo ',
             'thẻ sinh viên khi vào lớp nhé, ', 'và xem lại TKB trước buổi học.']
    writer = StreamingWriter(monkeypatch, words)
    (result, _), events, _ = listened(lambda: run(monkeypatch, ('read_timetable', {'query': 'IT3080'}), ('finish', {}),
                                                   goal='TKB lớp IT3080'))
    assert writer.sent[-1]['stream'] is True
    shown = [payload for kind, payload in events if kind == 'answer']
    assert shown[0] == '' and len(shown) > 1  # starts empty, then grows
    assert all(''.join(words).startswith(text) for text in shown)
    assert len(shown[-1]) <= len(''.join(words)) - agent_answer.STREAM_HOLD  # the last words wait for the final text
    assert result.answer == ''.join(words).strip()


def test_shown_holds_back_the_unfinished_end():
    assert agent_answer.shown('ngắn') == ''
    text = 'một hai ba ' * 20
    part = agent_answer.shown(text)
    assert text.startswith(part) and part.endswith(' ') and len(part) <= len(text) - agent_answer.STREAM_HOLD


def test_a_mixed_turn_answers_the_regulations_first_then_the_rest(main_path, monkeypatch):
    timetable(monkeypatch)
    monkeypatch.setattr(service, 'search', lambda query, mode=None: searched())
    monkeypatch.setattr(service_module.StudentAdvisoryService, '_generate',
                        lambda self, question, context, *args, **kwargs: ('Trả lời quy chế học lại.', 'deepseek'))
    writer = Writer(monkeypatch, text='Lớp IT3080 học thứ 3, xem [TKB](https://ctt.hust.edu.vn/tkb).')
    result, _ = run(monkeypatch, ('search_regulations', {'query': 'học lại'}), ('read_timetable', {'query': 'IT3080'}),
                    ('finish', {}), goal='Quy định học lại thế nào, và lớp IT3080 học hôm nào?')
    assert result.answer.startswith('Trả lời quy chế học lại.') and result.answer.endswith('xem [TKB](https://ctt.hust.edu.vn/tkb).')
    sent = json.loads(writer.sent[-1]['messages'][1]['content'])
    assert sent['answered_above'] == 'Trả lời quy chế học lại.' and sent['results'] == ['| IT3080 | Thứ 3 |']
    assert result.citations and result.citations[0].url == 'https://ctt.hust.edu.vn/a'  # the grounded part's sources
    assert 'https://ctt.hust.edu.vn/a' in result.links
    assert 'https://ctt.hust.edu.vn/tkb' not in result.links  # not in any tool result: shown as plain text


def test_the_plan_is_one_step_of_its_own(main_path, monkeypatch):
    timetable(monkeypatch)
    Writer(monkeypatch)
    decisions = iter([agent_runtime.Decision(tool='read_timetable', arguments={'query': 'IT3080'},
                                             plan=['Đọc TKB IT3080', 'Trả lời']),
                      agent_runtime.Decision(tool='finish', plan=['Kế hoạch khác'])])
    monkeypatch.setattr(agent_runtime, 'decide', lambda context, timeout: next(decisions))
    state = {'pending': None, 'history': []}
    _, _, steps = listened(lambda: agent_runtime.run(object(), Intent(action='agent_run'), state, 'session', NOW, 'TKB'))
    assert steps[0] == {'id': 1, 'kind': 'plan', 'title': 'Kế hoạch: Đọc TKB IT3080 → Trả lời', 'state': 'done'}
    assert [step['kind'] for step in steps].count('plan') == 1  # once per run
    assert state['agent_run']['plan'] == ['Đọc TKB IT3080', 'Trả lời']


def test_the_model_writes_the_step_lines_itself(main_path, monkeypatch):
    monkeypatch.setattr(service, 'search', lambda query, mode=None: searched())
    monkeypatch.setattr(service_module.StudentAdvisoryService, '_generate',
                        lambda self, question, context, *args, **kwargs: ('Trả lời.', 'deepseek'))
    decisions = iter([
        agent_runtime.Decision(tool='search_regulations', arguments={'query': 'điều kiện tốt nghiệp'},
                               step='  Tra cứu điều kiện   tốt nghiệp trong quy chế…'),
        agent_runtime.Decision(tool='finish', step='Giải thích điều kiện xét tốt nghiệp')])
    monkeypatch.setattr(agent_runtime, 'decide', lambda context, timeout: next(decisions))
    state = {'pending': None, 'history': []}
    _, _, steps = listened(lambda: agent_runtime.run(object(), Intent(action='agent_run'), state, 'session', NOW, 'TN?'))
    # No fixed "Tổng hợp kết quả" / "Soạn câu trả lời": the finish line names the answer step.
    assert [step['title'] for step in steps] == ['Tra cứu điều kiện tốt nghiệp trong quy chế',
                                                 'Giải thích điều kiện xét tốt nghiệp']


def test_without_a_step_line_the_code_names_the_step(main_path, monkeypatch):
    timetable(monkeypatch)
    Writer(monkeypatch)
    decisions = iter([agent_runtime.Decision(tool='read_timetable', arguments={'query': 'IT3080'}),
                      agent_runtime.Decision(tool='finish')])
    monkeypatch.setattr(agent_runtime, 'decide', lambda context, timeout: next(decisions))
    state = {'pending': None, 'history': []}
    _, _, steps = listened(lambda: agent_runtime.run(object(), Intent(action='agent_run'), state, 'session', NOW, 'TKB'))
    assert steps[-1]['title'] == 'Soạn câu trả lời' and 'Tổng hợp kết quả' not in [s['title'] for s in steps]


def test_a_step_line_is_cut_not_refused():
    decision = agent_runtime.Decision(tool='finish', step='chữ ' * 60)
    assert 0 < len(decision.step) <= agent_runtime.STEP_LIMIT


def test_a_reworded_step_is_still_a_repeat(main_path, monkeypatch):
    timetable(monkeypatch)
    decisions = iter([agent_runtime.Decision(tool='read_timetable', arguments={'query': 'IT3080'}, step='Đọc TKB'),
                      agent_runtime.Decision(tool='read_timetable', arguments={'query': 'IT3080'}, step='Đọc lại TKB')])
    monkeypatch.setattr(agent_runtime, 'decide', lambda context, timeout: next(decisions))
    composed = []
    monkeypatch.setattr(agent_runtime.run_end.agent_answer, 'compose',
                        lambda goal, trace, attachment='', **_: composed.append(trace) or reply('Lịch IT3080', 'done'))
    state = {'pending': None, 'history': []}
    result = agent_runtime.run(object(), Intent(action='agent_run'), state, 'session', NOW, 'TKB')
    # Still a repeat (the step's words are not in the signature), and the read already has its result: the answer
    # follows from it instead of "đã dừng để tránh lặp" (2026-12-04).
    assert result.task_status == 'done' and len(composed) == 1
    assert [item['tool'] for item in composed[0]] == ['read_timetable']


def test_an_unknown_tool_still_stops(main_path, monkeypatch):
    monkeypatch.setattr(agent_runtime.chat_store, 'put_state', lambda session, state: None)
    decisions = iter([agent_runtime.Decision(tool='nonexistent_tool')])
    monkeypatch.setattr(agent_runtime, 'decide', lambda context, timeout: next(decisions))
    result = agent_runtime.run(object(), Intent(action='agent_run'), {'pending': None, 'history': []}, 'session', NOW, 'x')
    assert result.task_status == 'needs_information'


def test_the_calendar_loop_keeps_the_code_titles(monkeypatch):
    monkeypatch.setattr(agent_runtime.chat_store, 'put_state', lambda session, state: None)
    decisions = iter([agent_runtime.Decision(tool='ask', arguments={'question': 'Ngày nào?'}, step='Hỏi ngày')])
    monkeypatch.setattr(agent_runtime, 'decide', lambda context, timeout: next(decisions))
    state = {'pending': None, 'history': []}
    _, _, steps = listened(lambda: agent_runtime.run(object(), Intent(action='agent_run'), state, 'session', NOW, 'x'))
    assert [step['title'] for step in steps] == ['Hỏi lại bạn']


def test_the_calendar_loop_shows_no_plan(monkeypatch):
    monkeypatch.setattr(agent_runtime.chat_store, 'put_state', lambda session, state: None)
    decisions = iter([agent_runtime.Decision(tool='ask', arguments={'question': 'Ngày nào?'}, plan=['Đọc lịch'])])
    monkeypatch.setattr(agent_runtime, 'decide', lambda context, timeout: next(decisions))
    state = {'pending': None, 'history': []}
    _, _, steps = listened(lambda: agent_runtime.run(object(), Intent(action='agent_run'), state, 'session', NOW, 'x'))
    assert all(step['kind'] != 'plan' for step in steps) and 'plan' not in state['agent_run']
    with pytest.raises(ValueError):
        agent_runtime.Decision(tool='finish', plan=['x' * 81])


MARKS = ('| Học kỳ | Mã HP | Điểm chữ |\n|---|---|---|\n| 20231 | IT3011 | B |\n'
         '[ctt-sis](https://ctt-sis.hust.edu.vn/marks)')


class NoArguments(agent_answer.agent_tools.Arguments):
    pass


@pytest.fixture
def marks_tool(monkeypatch):
    """A verbatim read (like mcp__academic__get_marks) next to the skills' own tools."""
    from app.core.skills.api import AgentTool
    tool = AgentTool(name='read_marks', description='Đọc điểm.', arguments=NoArguments,
                     run=lambda args: {'text': MARKS}, title=lambda arguments: 'Đọc điểm',
                     render=lambda result: result['text'], verbatim=True)
    real = agent_tools.skill_tools
    monkeypatch.setattr(agent_tools, 'skill_tools', lambda: {**real(), 'read_marks': tool})


def test_a_verbatim_read_is_shown_as_read_without_the_agent_model(main_path, monkeypatch, marks_tool):
    monkeypatch.setattr(task_intents, 'OpenAI', lambda **kwargs: pytest.fail('no answer model for a verbatim table'))
    result, state = run(monkeypatch, ('read_marks', {}), ('finish', {}), goal='Lấy điểm trên ctt-sis')
    assert result.answer == MARKS and result.task_status == 'done'
    assert result.links is None  # the app's own text: its address stays clickable
    assert state['agent_run']['status'] == 'completed'


def test_a_verbatim_read_comes_first_and_the_model_writes_only_the_rest(main_path, monkeypatch, marks_tool):
    timetable(monkeypatch)
    writer = Writer(monkeypatch, text='Lớp IT3080 học thứ 3.')
    result, _ = run(monkeypatch, ('read_marks', {}), ('read_timetable', {'query': 'IT3080'}), ('finish', {}),
                    goal='Điểm của mình và lớp IT3080 học hôm nào?')
    assert result.answer == MARKS + '\n\nLớp IT3080 học thứ 3.'
    sent = json.loads(writer.sent[-1]['messages'][1]['content'])
    assert sent['answered_above'] == MARKS and sent['results'] == ['| IT3080 | Thứ 3 |']
    assert 'https://ctt-sis.hust.edu.vn/marks' in result.links


def test_an_answer_cut_at_the_token_limit_says_so(main_path, monkeypatch):
    timetable(monkeypatch)

    class Completions:
        def create(self, **kwargs):
            message = SimpleNamespace(content='| 20231 | IT3011 | Cấu trúc dữ liệu và')
            return SimpleNamespace(choices=[SimpleNamespace(finish_reason='length', message=message)])

    monkeypatch.setattr(task_intents, 'OpenAI', lambda **kwargs: SimpleNamespace(chat=SimpleNamespace(
        completions=Completions())))
    result, _ = run(monkeypatch, ('read_timetable', {'query': 'IT3080'}), ('finish', {}), goal='TKB lớp IT3080')
    assert result.answer.endswith(agent_answer.CUT_OFF) and result.task_status == 'partial'


def test_a_streamed_answer_cut_at_the_token_limit_says_so(main_path, monkeypatch):
    timetable(monkeypatch)

    class Completions:
        def create(self, **kwargs):
            assert kwargs.get('stream')
            return iter([SimpleNamespace(choices=[SimpleNamespace(finish_reason=None, delta=SimpleNamespace(content='Lớp IT3080 '))]),
                         SimpleNamespace(choices=[SimpleNamespace(finish_reason='length', delta=SimpleNamespace(content='học'))])])

    monkeypatch.setattr(task_intents, 'OpenAI', lambda **kwargs: SimpleNamespace(chat=SimpleNamespace(
        completions=Completions())))
    (result, _), _, _ = listened(lambda: run(monkeypatch, ('read_timetable', {'query': 'IT3080'}), ('finish', {}),
                                             goal='TKB lớp IT3080'))
    assert result.answer == 'Lớp IT3080 học' + agent_answer.CUT_OFF and result.task_status == 'partial'


def test_a_failed_tool_call_reaches_the_answer_model_with_its_message(main_path, monkeypatch):
    """The model was asked what a tool reported and said "no error came back" (live trace 2026-12-17, the same two
    calls): the failed call's message, as the mcp_servers server refused it, now reaches it."""
    writer = Writer(monkeypatch, text='Ngày sai định dạng nên tool báo lỗi; 24/12/2026 là tuần 17.')
    tool = 'mcp__system__school_week'
    result, state = run(monkeypatch, (tool, {'day': 'ngay-khong-hop-le'}), (tool, {'day': '2026-12-24'}),
                        ('finish', {}), goal='Gọi school_week với ngày sai xem báo lỗi gì, rồi với 2026-12-24')
    assert result.task_status == 'done' and state['agent_run']['status'] == 'completed'  # the run went on
    payload = json.loads(writer.sent[0]['messages'][1]['content'])
    [failed] = payload['failed_calls']
    assert failed['tool'] == tool and failed['arguments'] == {'day': 'ngay-khong-hop-le'}
    assert 'ngay-khong-hop-le' in failed['error'] and 'school_week' in failed['error']  # the server's own words
    assert payload['failed_note'] == agent_answer.FAILED_NOTE and payload['results']  # the good call's result too
    assert agent_answer.WRITE_TASK in writer.sent[0]['messages'][0]['content']  # the task itself is unchanged


def test_without_a_failure_the_answer_model_gets_no_failed_calls(main_path, monkeypatch):
    monkeypatch.setattr(timetable_tools.lookup, 'answer', lambda query: ('| IT3080 | Thứ 3 |', 'done'))
    writer = Writer(monkeypatch)
    run(monkeypatch, ('read_timetable', {'query': 'IT3080'}), ('finish', {}), goal='Lớp IT3080 học khi nào?')
    payload = json.loads(writer.sent[0]['messages'][1]['content'])
    assert 'failed_calls' not in payload and 'failed_note' not in payload


def test_quiet_tools_failures_are_not_the_answers_business():
    trace = [{'tool': 'memory', 'error': 'Bộ nhớ đầy.'}, {'tool': 'skill_view', 'error': 'Không có tệp.'},
             {'tool': 'read_timetable', 'arguments': {'query': 'A'}, 'error': 'Không thấy.'},
             {'tool': 'read_timetable', 'arguments': {'query': 'B'}, 'result': {'text': 'ok'}}]
    assert agent_answer.failed_calls(trace) == [{'tool': 'read_timetable', 'arguments': {'query': 'A'},
                                                 'error': 'Không thấy.'}]


def test_with_a_few_seconds_left_the_reads_are_answered_and_no_decision_is_asked(main_path, monkeypatch):
    """A decision started with 3 s left ran out of time and ended the turn as a failed model (2026-12-25)."""
    monkeypatch.setattr(agent_runtime, 'settings', dataclasses.replace(agent_runtime.settings, agent_max_seconds=120))
    Writer(monkeypatch)
    result, state = slow_run(monkeypatch, timetable_step(), read_seconds=117)  # a second decision would raise StopIteration
    assert result.task_status == 'partial' and 'đã hết 120 giây' in result.answer
    assert state['agent_run']['status'] == 'paused_limit'
