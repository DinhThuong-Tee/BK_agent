"""What one turn of the agent loop costs (AGENT_MAIN_PATH), measured offline: no model is called.

A fixed conversation of eight turns (one session, so ``recent``, ``earlier_reads`` and the reuse of a search are real)
goes through the chat pipeline with the main path on. The agent model is a fake ``OpenAI`` client that answers each
call from a script and keeps the messages it was sent: the decisions (``runtime.decide``) and the answer the agent
writes (``answer.write``). The regulations answer model (``_generate``) is faked too and counted as one call.

The test checks what the optimisation of 2026-12-16 keeps true (docs/bk_agent_progress.md, «Chi phí một lượt»):
- the decision prompt's stable part (identity, guidance, protocol, tool catalogue) is built once per turn, not once
  per decision, and every decision of a turn sends the same system prompt;
- the conversation's earlier reads are put together once per turn;
- a read the turn repeats from ``earlier_reads`` is not sent to the model twice.
With ``TURN_COST_REPORT=<file>`` it writes the measurements (model calls, prompt tokens counted with tiktoken's
``o200k_base``, tool reads and how many waits they took one after another) as JSON; ``scripts/measure_agent_turn_cost.py`` runs it and prints the table.
"""
from __future__ import annotations

import itertools
import json
import os
import time
from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.core.agent import prompt_builder
from app.core.agent import read_cache
from app.core.agent import runtime as agent_runtime
from app.core.agent import system_prompt
from app.core.agent import tools as agent_tools
from app.core.clock import LOCAL_TZ
from app.core.tasks import intents as task_intents
from app.core.tasks import task_agent
from app.skill_runtime.personal_calendar import agent_tools as calendar_tools
from app.skill_runtime.student_qa import service as service_module
from app.skill_runtime.student_qa.retrieval import api as retrieval_api
from app.skill_runtime.student_qa.runtime_service import service
from tests.agent.test_agent_main_path import ask, client, flag  # noqa: F401 (fixtures)
from tests.student_qa.test_retrieval_api import searched

# Six passages of about a thousand characters, as a real search returns (retrieval/api.py PASSAGE_CHARS = 1 200).
PASSAGE = ('Sinh viên có học phần bị điểm F phải đăng ký học lại học phần đó ở các học kỳ tiếp theo; điểm học lại '
           'thay cho điểm lần trước khi tính điểm trung bình tích lũy. Sinh viên được đăng ký học cải thiện điểm với '
           'học phần đạt điểm D hoặc D+, kết quả cao hơn được dùng. Học phí học lại tính theo số tín chỉ học phí của '
           'học phần nhân với mức học phí tín chỉ của học kỳ đó. ')
CONTEXT = ''.join(f'[Nguồn: Quy chế đào tạo | Điều {10 + number}. Học lại, học cải thiện | Trang: '
                  f'https://ctt.hust.edu.vn/quy-che-{number}]\n> Văn bản: QĐ 4848\n{PASSAGE * 3}\n\n'
                  for number in range(6))
ANSWER = 'Theo quy chế, học phần điểm F phải học lại; điểm học lại thay điểm cũ khi tính điểm tích lũy.'
# The turn's clock and the slot ids are fixed, so two runs send the same bytes and their tokens compare exactly.
NOW = datetime(2026, 12, 16, 9, 0, tzinfo=LOCAL_TZ)


def offers_parallel() -> bool:
    """Whether the decision prompt offers ``parallel`` (PROTOCOL, since 2026-12-16)."""
    return '"parallel"' in prompt_builder.PROTOCOL


def together(first, second) -> list[dict]:
    """Two independent reads, then finish: in one decision (``parallel``) where PROTOCOL offers it, else one decision
    each, as a model that follows the prompt of the code measured writes them."""
    (tool, arguments, step), (other, other_arguments, other_step) = first, second
    if offers_parallel():
        return [{'step': step + ' và ' + other_step[0].lower() + other_step[1:], 'tool': tool, 'arguments': arguments,
                 'parallel': [{'tool': other, 'arguments': other_arguments}]},
                {'step': 'Trả lời cả hai phần', 'tool': 'finish', 'arguments': {}}]
    return [{'step': step, 'tool': tool, 'arguments': arguments},
            {'step': other_step, 'note': 'Đã có quy định; cần lịch', 'tool': other, 'arguments': other_arguments},
            {'step': 'Trả lời cả hai phần', 'tool': 'finish', 'arguments': {}}]


def turns():
    """The conversation: (message, the model's decisions in order). Each decision is what a model that follows the
    protocol writes; dates are next week's, as the «Ngày» table gives them."""
    today = NOW.date()
    monday = today + timedelta(days=7 - today.weekday())
    week = {'from_day': monday.isoformat(), 'to_day': (monday + timedelta(days=6)).isoformat()}
    later = {'from_day': (monday + timedelta(days=7)).isoformat(), 'to_day': (monday + timedelta(days=13)).isoformat()}
    question = 'Quy định học lại thế nào?'
    return [
        ('regulations', question, [
            {'step': 'Tra cứu quy định học lại', 'tool': 'search_regulations', 'arguments': {'query': question},
             'last': True}]),
        ('regulations again', 'Nhắc lại giúp mình quy định học lại', [
            {'step': 'Tra cứu lại quy định học lại', 'tool': 'search_regulations', 'arguments': {'query': question},
             'last': True}]),
        ('free evenings', 'Tuần sau mình rảnh tối nào để ôn thi 2 tiếng?', [
            {'step': 'Đọc hướng dẫn lịch', 'tool': 'skill_view', 'arguments': {'skill': 'personal-calendar'},
             'plan': ['Đọc lịch tuần sau', 'Tìm buổi tối trống', 'Trả lời']},
            {'step': 'Đọc lịch tuần sau', 'note': 'Đã đọc skill; cần lịch tuần sau', 'tool': 'read_schedule',
             'arguments': week},
            {'step': 'Tìm buổi tối còn trống', 'note': 'Đã có lịch tuần sau; tìm 2 tiếng tối',
             'tool': 'find_free_slots', 'arguments': {**week, 'duration_minutes': 120, 'window_start': '18:00',
                                                      'window_end': '22:00'}},
            {'step': 'Liệt kê các tối còn trống', 'tool': 'finish', 'arguments': {}}]),
        ('follow-up from earlier reads', 'Vậy tối thứ 5 tuần sau có trống không?', [
            {'step': 'Trả lời từ lịch vừa đọc', 'tool': 'finish', 'arguments': {}}]),
        ('mixed', 'Học lại thì đăng ký thế nào, và tuần sau mình có lịch gì?',
         together(('search_regulations', {'query': question}, 'Tra cứu quy định học lại'),
                  ('read_schedule', week, 'Đọc lịch tuần sau'))),
        ('out of scope', 'Viết giúp mình bài luận 500 chữ về môi trường', [
            {'step': 'Nói việc này chưa làm được', 'tool': 'finish', 'arguments': {}}]),
        ('calendar draft', 'Tạo lịch họp nhóm 14h30 thứ 6 tuần sau', [
            {'step': 'Lập bản nháp lịch họp nhóm', 'tool': 'draft_calendar_change',
             'arguments': {'operation': 'add', 'events': [{'title': 'Họp nhóm',
                                                           'day': (monday + timedelta(days=4)).isoformat(),
                                                           'start': '14:30', 'end': '15:30'}]}}]),
        ('regulations and calendar', 'Học cải thiện thế nào, và tuần sau nữa mình có lịch gì?',
         together(('search_regulations', {'query': 'Học cải thiện thế nào?'}, 'Tra cứu quy định học cải thiện'),
                  ('read_schedule', later, 'Đọc lịch tuần sau nữa'))),
    ]


class FakeModel:
    """The ``OpenAI`` factory the agent model's clients come from: one scripted answer per call, every call kept."""

    def __init__(self):
        self.decisions: list[dict] = []
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def __call__(self, **_kwargs):
        return self

    def create(self, *, messages, **options):
        kind = 'decide' if options.get('response_format') else 'answer'
        self.calls.append({'kind': kind, 'system': messages[0]['content'], 'user': messages[1]['content']})
        content = json.dumps(self.decisions.pop(0), ensure_ascii=False) if kind == 'decide' else 'Mình đã xem kết quả.'
        usage = SimpleNamespace(prompt_tokens=0, completion_tokens=0, total_tokens=0)
        return SimpleNamespace(usage=usage, choices=[SimpleNamespace(
            finish_reason='stop', message=SimpleNamespace(content=content))])


READ_DELAY = 0.05  # each tool read waits this long, as a disk or network read would, so overlaps are visible


class Reads:
    """The tool reads, with the time span of each (``agent_tools.execute_read``)."""

    def __init__(self, monkeypatch):
        self.spans: list[tuple[float, float]] = []
        real = agent_tools.execute_read

        def timed(*args, **kwargs):
            started = time.perf_counter()
            time.sleep(READ_DELAY)
            try:
                return real(*args, **kwargs)
            finally:
                self.spans.append((started, time.perf_counter()))
        monkeypatch.setattr(agent_tools, 'execute_read', timed)

    @property
    def count(self) -> int:
        return len(self.spans)

    def waits(self, first: int) -> int:
        """How many times the turn waited for reads one after another: overlapping reads are one wait."""
        waits, end = 0, None
        for started, finished in sorted(self.spans[first:]):
            if end is None or started >= end:
                waits += 1
                end = finished
            else:
                end = max(end, finished)
        return waits


class Counter:
    """Calls of a function, through a wrapper put on its module."""

    def __init__(self, monkeypatch, module, name):
        self.count = 0
        real = getattr(module, name)

        def counted(*args, **kwargs):
            self.count += 1
            return real(*args, **kwargs)
        monkeypatch.setattr(module, name, counted)


_ENCODING = None


def tokens(text: str) -> list[int]:
    global _ENCODING
    if _ENCODING is None:
        import tiktoken
        _ENCODING = tiktoken.get_encoding('o200k_base')
    return _ENCODING.encode(text, disallowed_special=())


def common_prefix(left: list[int], right: list[int]) -> int:
    size = 0
    for a, b in zip(left, right):
        if a != b:
            break
        size += 1
    return size


def measure(calls_before: list[dict], calls: list[dict]) -> dict:
    """Prompt tokens of a turn's agent-model calls; ``cached``: the tokens at the start of each call that an earlier
    call of the conversation began with (what a provider's prefix cache can serve), ``fresh`` the rest."""
    seen = [tokens(call['system'] + '\n' + call['user']) for call in calls_before]
    total = cached = 0
    for call in calls:
        encoded = tokens(call['system'] + '\n' + call['user'])
        total += len(encoded)
        cached += max((common_prefix(encoded, earlier) for earlier in seen), default=0)
        seen.append(encoded)
    return {'prompt_tokens': total, 'cached_prefix_tokens': cached, 'fresh_tokens': total - cached}


@pytest.fixture
def conversation(client, flag, monkeypatch):  # noqa: F811 (fixtures)
    fake = FakeModel()
    monkeypatch.setattr(task_intents, 'OpenAI', fake)
    monkeypatch.setattr(task_agent, 'now_local', lambda: NOW)
    numbers = itertools.count(1)
    monkeypatch.setattr(calendar_tools, 'uuid4', lambda: UUID(int=next(numbers)))
    generated = []
    monkeypatch.setattr(service, 'search', lambda query, mode=None: searched(context=CONTEXT))
    monkeypatch.setattr(service_module.StudentAdvisoryService, '_generate',
                        lambda self, question, context, *args, **kwargs: generated.append(question) or (ANSWER, 'deepseek'))
    reads = Reads(monkeypatch)
    searches = Counter(monkeypatch, retrieval_api, 'retrieve')
    catalogs = Counter(monkeypatch, agent_tools, 'catalog')
    stable = Counter(monkeypatch, system_prompt, '_guidance_parts')
    earlier = Counter(monkeypatch, read_cache, 'for_prompt')
    retrieval_api._recent.clear()
    session = str(uuid4())
    rows = []
    for name, message, decisions in turns():
        fake.decisions = list(decisions)
        before = {counter: counter.count for counter in (reads, searches, catalogs, stable, earlier)}
        first = len(fake.calls)
        answers = len(generated)
        started = time.perf_counter()
        result = ask(client, message, session)
        seconds = time.perf_counter() - started
        assert not fake.decisions, (name, result)
        made = fake.calls[first:]
        rows.append({'turn': name, 'answer': result['answer'], 'task_status': result['task_status'],
                     'calls': made, 'model_calls': len(made) + len(generated) - answers,
                     'decisions': sum(call['kind'] == 'decide' for call in made),
                     'answers': sum(call['kind'] == 'answer' for call in made),
                     'regulation_answers': len(generated) - answers,
                     'tool_reads': reads.count - before[reads], 'read_waits': reads.waits(before[reads]),
                     'searches': searches.count - before[searches],
                     'catalog_builds': catalogs.count - before[catalogs],
                     'stable_builds': stable.count - before[stable],
                     'earlier_read_builds': earlier.count - before[earlier], 'seconds': seconds,
                     **measure(fake.calls[:first], made)})
    retrieval_api._recent.clear()
    return rows


def test_the_conversation_runs_and_its_cost_is_reported(conversation):
    path = os.environ.get('TURN_COST_REPORT')
    if path:  # written first, so a run on code without these changes still reports its numbers
        calls = bool(os.environ.get('TURN_COST_CALLS'))  # also the messages of every call, to see where tokens go
        report = [{key: value for key, value in row.items() if calls or key not in {'calls', 'answer'}}
                  for row in conversation]
        with open(path, 'w', encoding='utf-8') as file:
            json.dump(report, file, ensure_ascii=False, indent=1)
    by_name = {row['turn']: row for row in conversation}
    assert by_name['regulations']['answer'].startswith(ANSWER)
    assert by_name['regulations again']['searches'] == 0  # the earlier search is reused (read_cache.reusable)
    assert by_name['calendar draft']['task_status'] == 'awaiting_confirmation'
    assert by_name['free evenings']['decisions'] == 4 and by_name['free evenings']['answers'] == 1
    assert by_name['free evenings']['read_waits'] == 3  # skill_view, read_schedule, find_free_slots: each needs the last


def test_independent_reads_wait_once_in_one_decision(conversation):
    """A regulations question with the calendar: both reads in one decision (PROTOCOL offers ``parallel``), so the turn
    waits for its reads once and asks the model twice (the reads, then finish) instead of three times."""
    row = {row['turn']: row for row in conversation}['regulations and calendar']
    assert row['tool_reads'] == 2 and row['read_waits'] == 1 and row['decisions'] == 2
    mixed = {row['turn']: row for row in conversation}['mixed']
    assert mixed['decisions'] == 2  # its search is kept from the first question; the calendar is read with it


def test_the_stable_part_and_the_earlier_reads_are_built_once_per_turn(conversation):
    for row in conversation:
        assert row['catalog_builds'] == 1 and row['stable_builds'] == 1, row['turn']
        assert row['earlier_read_builds'] == 1, row['turn']
        decisions = [call for call in row['calls'] if call['kind'] == 'decide']
        assert len({call['system'] for call in decisions}) == 1, row['turn']  # one system prompt for the whole turn


def test_each_decision_begins_with_the_previous_one(conversation):
    """The keys of a decision's message run from what the turn keeps to what each step adds, so the provider's prefix
    cache serves the previous decision's message (runtime._main_context)."""
    [row] = [row for row in conversation if row['turn'] == 'free evenings']
    messages = [call['user'] for call in row['calls'] if call['kind'] == 'decide']
    for previous, current in zip(messages, messages[1:]):
        shared = previous.split('"observations"')[0]
        assert current.startswith(shared) and '"earlier_reads"' in shared
    assert list(json.loads(messages[-1]))[-2:] == ['observations', 'remaining_steps']


def test_a_read_made_again_is_sent_once(conversation):
    """The mixed turn searches again what the first question searched: its passages are in observations, and its
    earlier_reads entry keeps only the call (read_cache.repeated_in)."""
    [row] = [row for row in conversation if row['turn'] == 'mixed']
    first, second = [json.loads(call['user']) for call in row['calls'] if call['kind'] == 'decide'][:2]
    # (with ``parallel`` the first decision read both, so the second is finish's)
    search = [entry for entry in first['earlier_reads'] if entry['tool'] == 'search_regulations']
    assert search and 'result' in search[0]
    again = [entry for entry in second['earlier_reads'] if entry['tool'] == 'search_regulations']
    assert again[0]['result_summary'] == read_cache.REPEATED and 'result' not in again[0]
    assert second['observations'][0]['result']['passages']
    read_now = {(item['tool'], json.dumps(item['arguments'], sort_keys=True)) for item in second['observations']}
    for entry in second['earlier_reads']:  # only the calls this turn made again are folded; the others stay whole
        again = (entry['tool'], json.dumps(entry['arguments'], sort_keys=True)) in read_now
        assert ('result' not in entry) == again, entry['tool']
    assert any('result' in entry for entry in second['earlier_reads'])
