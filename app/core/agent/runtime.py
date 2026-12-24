"""Bounded model -> validated tool -> observation loop; external writes stay in TaskAgent."""
from __future__ import annotations

import contextvars
import copy
import json
import time as clock
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, ValidationError, field_validator

from app import chat_store
from app.core import progress, tracing
from app.core.agent import calls as agent_calls
from app.core.agent import prompt_builder
from app.core.agent import questions as agent_questions
from app.core.agent import read_cache
from app.core.agent import rest as agent_rest
from app.core.agent import run_end
from app.core.agent import system_prompt
from app.core.agent import tools as agent_tools
from app.core.chat import route_hint
from app.core.memory import context as memory_context
from app.core.memory import store as memory_store
from app.core.memory import tool as memory_tool
from app.core.models import llm
from app.core.tasks import memory as task_memory
from app.core.tasks import intents as task_intents
from app.core.settings import TURN_TEXT_LIMIT, settings
from app.core.pii import redact_user_data
from app.core.skills.api import ToolRetry, ToolStop
from app.core.tasks.intent_schema import Intent

MAX_STEPS = 6     # the calendar loop (AGENT_MAIN_PATH off)
MAX_SECONDS = 90
# Main path: below this no decision is asked; it would fail the turn and lose the reads (2 s each, p95 4 s; 2026-12-25).
MIN_DECISION_SECONDS = 5


def limits() -> tuple[int, int]:
    """(steps, seconds) of one run: AGENT_MAX_STEPS / AGENT_MAX_SECONDS on the main path, else the calendar loop's."""
    if agent_tools.main_path():
        return settings.agent_max_steps, settings.agent_max_seconds
    return MAX_STEPS, MAX_SECONDS


def token_limit() -> int | None:
    """The tokens one run's decisions may use (AGENT_MAX_TOKENS, plan D5) on the main path; the calendar loop has none.
    The answer written at ``finish`` (agent/answer.py) is one more call, capped by its own max_tokens."""
    return settings.agent_max_tokens if agent_tools.main_path() else None


def used_tokens(response, prompt: str, user: str) -> int:
    """The tokens one decision call used: the endpoint's ``usage``, or an estimate (3 characters a token, on the high
    side for Vietnamese) when it reports none, so a cap never goes unchecked."""
    usage = getattr(response, 'usage', None)
    total = getattr(usage, 'total_tokens', None)
    if isinstance(total, int) and total > 0:
        return total
    parts = (getattr(usage, 'prompt_tokens', None), getattr(usage, 'completion_tokens', None))
    if all(isinstance(part, int) for part in parts) and sum(parts) > 0:
        return sum(parts)
    try:
        content = response.choices[0].message.content or ''
    except (AttributeError, IndexError, TypeError):
        content = ''
    return (len(prompt) + len(user) + len(content)) // 3 + 1
# Step lines in the chat (progress.report): each tool named with the range or size the model chose for it this time,
# and what it found as the step's detail. Counts only, never the student's events or grades. The skills' tools write
# their lines themselves (AgentTool.title / found: "Đọc lịch 01/12–07/12 (máy và Google)", "Lập bản nháp lịch: 3 buổi").
TOOL_TITLES = {'ask': 'Hỏi lại bạn', 'ask_user': 'Hỏi lại bạn', 'finish': 'Tổng hợp kết quả', 'skill_view': 'Đọc hướng dẫn skill'}


def tool_title(tool: str, arguments: dict) -> str:
    if tool == 'memory':
        return memory_tool.memory_title(arguments)
    if tool == 'session_search':
        return memory_tool.search_title(arguments)
    skill_tool = agent_tools.skill_tool(tool)
    if skill_tool:
        return skill_tool.title(arguments)
    title = TOOL_TITLES.get(tool, tool)
    if tool == 'skill_view' and arguments.get('skill'):
        title += ' ' + str(arguments['skill'])[:80] + (f" ({str(arguments['file'])[:120]})" if arguments.get('file') else '')
    return title


def found(tool: str, result: dict) -> str:
    if tool == 'memory':
        return memory_tool.memory_found(result)
    if tool == 'session_search':
        return memory_tool.search_found(result)
    skill_tool = agent_tools.skill_tool(tool)
    if skill_tool:
        return skill_tool.found(result)
    if tool == 'skill_view':
        return 'Đã đọc ' + str(result.get('file') or 'SKILL.md')
    return ''


STEP_LIMIT = 100
NOTE_LIMIT = 200

# A run keeps every step it made (with its "tiếp tục" turns, up to TRACE_LIMIT; AGENT_MAX_STEPS is at most 20), so
# the answer at finish sees every result. The model's ``observations`` keep the newest steps whole within
# OBSERVATION_CHARS; an older result past that is one line (``found``), as Hermes's compressor folds the head of a
# context. A skill_view stays whole (it is guidance, already cut at SKILL_VIEW_LIMIT), and so does an error.
TRACE_LIMIT = 20
OBSERVATION_CHARS = 24_000
OMITTED = 'Kết quả đầy đủ đã lược khỏi ngữ cảnh (app vẫn dùng khi trả lời).'


def record(work: dict, item: dict, note: str = '') -> None:
    """One step's observation into the run's trace, with the model's note on why it took the step (main path)."""
    if note:
        item = {**item, 'note': note}
    work['trace'] = [*work['trace'], item][-TRACE_LIMIT:]


def observations(trace: list[dict]) -> list[dict]:
    """The trace as the decision model reads it: the newest steps whole, older large results as one line each."""
    shown, used = [], 0
    for item in reversed(trace):
        size = len(json.dumps(item, ensure_ascii=False, default=str))
        whole = 'result' not in item or item.get('tool') == 'skill_view'
        if whole or not shown or used + size <= OBSERVATION_CHARS:
            shown.append(item)
            used += size
            continue
        summary = found(item['tool'], item['result']) if isinstance(item['result'], dict) else ''
        folded = {'tool': item['tool'], 'arguments': item.get('arguments', {}),
                  'result_summary': ' '.join(filter(None, [summary, OMITTED]))}
        if item.get('note'):
            folded['note'] = item['note']
        shown.append(folded)
    return shown[::-1]


MAX_PARALLEL = 3  # reads besides the decision's own tool in one step


class Read(BaseModel):
    """One more read of a step (``Decision.parallel``)."""
    model_config = ConfigDict(extra='forbid')
    tool: str = Field(min_length=1, max_length=140)
    arguments: dict = Field(default_factory=dict)


class Decision(BaseModel):
    model_config = ConfigDict(extra='forbid')
    tool: str = Field(min_length=1, max_length=140)  # an MCP name: mcp__<server ≤ 40>__<tool ≤ 64>
    arguments: dict = Field(default_factory=dict)
    # Main path: the model may name its plan with the first step of a task of several (progress.plan); never a result.
    plan: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(default_factory=list, max_length=6)
    # Main path: this read is the last step (a regulations question): the answer follows it at once, with no decision
    # call to choose finish (docs/agent_main_path_plan.md, D1). Never part of the loop's signature.
    last: bool = False
    # Main path: the step's line in the chat, written by the model for this request ("Tra cứu điều kiện tốt nghiệp
    # trong quy chế"); the code's title (tool_title) only when it wrote none. Never part of the loop's signature.
    step: str = ''
    # Main path: why this step, in a line (the ReAct "thought": what is known, what is still needed). Kept with the
    # step's observation, so the next steps and a "tiếp tục" see it; never shown to the student, never part of the
    # loop's signature.
    note: str = ''
    # Main path: other reads independent of ``tool`` (none needs the other's result), run at the same time as it
    # (``_read_batch``, 2026-12-16): only reading tools, never a draft, a call that asks first, memory, ask or finish.
    # PROTOCOL offers it in «Các trường của JSON» (2026-12-16, after the paid eval the owner allowed).
    parallel: list[Read] = Field(default_factory=list, max_length=MAX_PARALLEL)
    # The tokens the call that made this decision used (``used_tokens``), for the turn's cap; 0 when no model made it.
    _tokens: int = PrivateAttr(default=0)

    @field_validator('step', mode='before')
    @classmethod
    def _one_line(cls, value) -> str:
        """One short line: a long or odd one is cut, never a reason to reject the whole decision."""
        return _clip_line(value, STEP_LIMIT).rstrip('….').strip()

    @field_validator('note', mode='before')
    @classmethod
    def _note_line(cls, value) -> str:
        return _clip_line(value, NOTE_LIMIT)


def _clip_line(value, limit: int) -> str:
    words = ' '.join(str(value or '').split())
    if len(words) > limit:
        words = words[:limit].rsplit(' ', 1)[0]
    return words


def step_title(decision: Decision) -> str:
    """The step's line: the model's own on the main path, the code's otherwise (and when it wrote none)."""
    if decision.step and agent_tools.main_path():
        return decision.step
    return tool_title(decision.tool, decision.arguments)


DECISION_TOKENS = 2000  # one decision's JSON; a draft of 14 titled sessions is about 1000 tokens
REPAIR_SECONDS = 12  # the second try of a decision whose JSON was wrong


def decide(context, timeout, response_observer=None):
    client = llm.make_client('intent', config=settings, timeout=timeout, factory=task_intents.OpenAI)
    # Main path: the shared system prompt with the decision protocol, skills index and tools as its system message
    # (agent/system_prompt.py, docs/agent_main_path_plan.md 5c); otherwise the calendar loop's own classifier prompt.
    prompt = system_prompt.build_decision_prompt() if agent_tools.main_path() else prompt_builder.LEGACY
    model = llm.intent_models(settings)[0]
    options = llm.thinking_options(model, settings)
    user = json.dumps(redact_user_data(context), ensure_ascii=False)
    messages = [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': user}]
    tokens = 0
    for last_try in (False, True):  # a JSON the schema rejects is sent back once, with what was wrong in it
        with tracing.naming('agent-decide'):
            response = client.chat.completions.create(model=model, temperature=0, max_tokens=DECISION_TOKENS,
                response_format={'type': 'json_object'}, messages=messages, **options)
        tokens += used_tokens(response, prompt, user)
        if response.choices[0].finish_reason == 'length':
            raise ValueError('Incomplete agent decision')
        content = response.choices[0].message.content or '{}'
        if response_observer is not None:
            response_observer(content)
        try:
            decision = Decision.model_validate_json(content)
            break
        except ValidationError as exc:
            if last_try:
                raise
            problems = '; '.join(f"{'.'.join(map(str, error['loc'])) or 'json'}: {error['msg']}" for error in exc.errors()[:5])
            messages = [*messages, {'role': 'assistant', 'content': content[:4000]},
                        {'role': 'user', 'content': f'JSON trên không hợp lệ ({problems}). Trả lại đúng một JSON theo '
                                                    'schema, không thêm chữ.'}]
            options = {**options, 'timeout': min(REPAIR_SECONDS, timeout)}
    decision._tokens = tokens
    return decision


def run(agent, intent, state, session, now, user_text='', image_text=''):
    """The loop. A Dừng or a failed model puts the chat state back as before the turn (no half-made draft), except the run: once a step has finished it is kept as ``interrupted`` with its reads, and "tiếp tục"
    continues it (task_agent's resume)."""
    before = copy.deepcopy(state)
    try:
        with tracing.observe('agent-run', as_type='agent', input=tracing.content({'goal': user_text or intent.query}),
                             metadata={'action': intent.action, 'max_steps': limits()[0]}) as run_trace:
            with system_prompt.turn_cache():  # the prompt's stable part once per run (agent/system_prompt.py)
                result = _run(agent, intent, state, session, now, user_text, image_text)
            run_trace.update(output=tracing.content(result.answer),
                             metadata={'status': (state.get('agent_run') or {}).get('status'),
                                       'tokens': (state.get('agent_run') or {}).get('tokens'),
                                       'task_status': result.task_status})
            return result
    except progress.Stopped as stopped:  # Dừng, or the model failed (router.ModelFailed is a Stopped)
        kept = {key: state.get(key) for key in ('agent_run', 'agent_run_history', 'memory_snapshot', read_cache.KEY,
                                                agent_questions.ANSWERED)}
        state.clear()
        state.update(before)
        if kept['memory_snapshot'] is not None:  # a memory write stays done (docs/memory.md): so does its snapshot
            state['memory_snapshot'] = kept['memory_snapshot']
        if kept[read_cache.KEY] is not None:  # the earlier questions' reads moved there at the start of this turn
            state[read_cache.KEY] = kept[read_cache.KEY]
        if kept[agent_questions.ANSWERED] is not None:  # a question answered this turn stays answered
            state[agent_questions.ANSWERED] = kept[agent_questions.ANSWERED]
        work = kept['agent_run'] or {}
        if work.get('trace'):
            # The reads that finished stay with the run, so "tiếp tục" goes on from them instead of starting over;
            # the draft and the held work are as before the turn, and nothing was written outside.
            work['status'] = 'interrupted'
            work['failure_type'] = 'stopped' if type(stopped) is progress.Stopped else type(stopped).__name__
            state['agent_run'] = work
            if kept['agent_run_history'] is not None:
                state['agent_run_history'] = kept['agent_run_history']
            progress.keep_for_resume()
        chat_store.put_state(session, state)
        raise


def _run(agent, intent, state, session, now, user_text='', image_text=''):
    from app.core.tasks.task_agent import reply

    old = state.get('agent_run') or {}
    continuing = intent.continuation is True or intent.action == 'resume'
    pending = state.get('pending') or {}
    # A drafted run whose draft still waits unconfirmed is the same goal ("Buổi tối cũng được, thêm 1 buổi nữa",
    # skill_specs 7.6 continuation): the new draft replaces that one instead of the run starting over.
    open_draft = (old.get('status') == 'drafted' and old.get('pending_id') and pending.get('id') == old['pending_id']
                  and not pending.get('confirmed'))
    # Main path (every message runs here, docs/agent_main_path_plan.md 5e): a waiting draft stays on the page while
    # the run reads or answers; only a new draft replaces the run's own (the draft branch of _loop), and a draft of
    # other work is held by TaskAgent.execute when a new one opens. The calendar loop clears it here, as before.
    keep_draft = agent_tools.main_path()
    the_rest = continuing and agent_rest.asked_for(user_text, old)  # of a run that ended at a card
    if continuing and old and (open_draft or the_rest or old.get('status') not in {'drafted', 'completed', 'cancelled'}):
        if open_draft and not keep_draft:
            state['pending'] = None
        work = old
        if agent_questions.stale(work):  # the card was answered meanwhile: the agent never runs twice for it
            return reply(agent_questions.ALREADY, 'needs_information')
        if (user_text and not (agent_calls.ANSWER.get() or {}).get('allow')  # «Cho phép một lần» is no new goal
                and agent_questions.ANSWER.get() is None):  # nor is a question card's answer: it is the ask's result
            work['followup'] = user_text[:TURN_TEXT_LIMIT]
        if the_rest and not open_draft:
            agent_rest.resume(state, work, now)
        # Read-only observations can be recomputed; do not replay any terminal action.
        work['status'] = 'running'
    else:
        if not keep_draft:
            task_memory.archive_pending(state)
            state['pending'] = None
        work = {'id': str(uuid4()), 'goal': user_text or intent.query, 'trace': [], 'status': 'running',
                # What a tool kept (the free slots a plan was made of) serves the next message, "ok, lập lịch đi" (lich08).
                'scratch': dict(old.get('scratch') or {}) if keep_draft else {}, 'started_at': now.isoformat()}
        if old:
            read_cache.keep(state, old, now)  # its reads serve the next questions (agent/read_cache.py)
            state['agent_run_history'] = [*state.get('agent_run_history', []),
                {key: old.get(key) for key in ('id', 'goal', 'status')}][-8:]
        state['agent_run'] = work
    started = clock.monotonic()
    persist = lambda: chat_store.put_state(session, state)
    persist()
    seen = set()
    views = []
    tool_trace = [tracing.NOTHING]  # the step's tool in the trace; ended by the next step or when the run returns
    _answered_call(work, now, views, persist)
    _answered_question(state, work, now, persist, user_text)
    try:
        return _loop(agent, work, state, session, now, image_text, started, persist, seen, views, tool_trace)
    finally:
        tool_trace[0].end()


def _answered_call(work, now, views, persist):
    """The MCP call the run waited on (agent/calls.py): run it once when this turn is its «Cho phép một lần», else
    note why it did not run; either way the run goes on from there. Not interruptible: a call that started is let
    finish, and its result is kept with the run before the next step."""
    call, outcome = agent_calls.take(work, now)
    if call is None:
        return
    persist()  # the call is out of the run's state before it runs: a second answer finds nothing to run
    name = call['tool']
    tool = agent_tools.find(name)
    if outcome != 'allow' or tool is None:
        record(work, {'tool': name, 'arguments': call['arguments'], 'error': outcome or agent_calls.UNANSWERED})
    else:
        progress.report(tool_title(name, call['arguments']))
        with tracing.observe(name, as_type='tool', input=tracing.content(call['arguments']),
                             metadata={'approved': True}) as traced:
            try:
                result = agent_tools.execute_read(name, tool.arguments.model_validate(call['arguments']), work, now)
            except (ToolRetry, ValidationError) as exc:
                traced.update(level='ERROR', status_message=tracing.failure(exc))
                record(work, {'tool': name, 'arguments': call['arguments'],
                              'error': str(exc) if isinstance(exc, ToolRetry) else agent_tools.argument_error(exc)})
            else:
                traced.update(output=tracing.content(result))
                record(work, {'tool': name, 'arguments': call['arguments'], 'result': result})
                views.append(agent_tools.render_result(name, result))
    persist()


def _answered_question(state, work, now, persist, typed):
    """The question card the run waited on (agent/questions.py): its answer, a skip, the message typed instead or a
    timeout becomes the result of the run's ``ask_user`` call, in the trace with the time the student took."""
    card, result, outcome = agent_questions.take(state, work, now, typed)
    if card is None:
        return
    with tracing.observe('ask_user', as_type='tool', input=tracing.content({'questions': card['questions']}),
                         metadata={'question_id': card['id'], 'outcome': outcome,
                                   'wait_seconds': agent_questions.wait_seconds(card, now)}) as traced:
        traced.update(output=tracing.content(result))
    record(work, {'tool': 'ask_user', 'arguments': {'questions': card['questions']}, 'result': result})
    persist()


def _calendar_context(work, state, image_text, remaining_steps, now) -> dict:
    """The calendar loop's context (AGENT_MAIN_PATH off), as it always was."""
    return {'now': now.isoformat(), 'goal': work['goal'], 'followup': work.get('followup'),
            'recent': state.get('history', [])[-8:], 'tasks': task_memory.context(state),
            'ocr_data_only': image_text[:10000], 'catalog': agent_tools.catalog(),
            'skills': agent_tools.skill_index(),
            'observations': observations(work['trace']), 'remaining_steps': remaining_steps}


def _turn_data(state, now) -> dict:
    """The main path's data that stays the same for the whole run: the conversation from its transcript
    (app/core/memory/context.py: the summary of the older turns and the recent ones; the chat state's short history
    when there is no transcript, no session or PostgreSQL) and the earlier questions' reads (agent/read_cache.py)."""
    conversation = memory_context.for_prompt()
    return {'now': now.isoformat(), 'recent': conversation.get('recent') or state.get('history', [])[-8:],
            'summary': conversation.get('summary'), 'earlier_reads': read_cache.for_prompt(state, now)}


def _main_context(work, state, image_text, turn, remaining_steps) -> dict:
    """One decision's context on the main path. The skills and the catalogue are in the system prompt
    (agent/system_prompt.py). The keys run from what stays the same for the whole run to what each step changes
    (observations grow at their end, remaining_steps last), so a decision's message begins with the previous one's
    and the provider's prefix cache serves it (2026-12-16). An earlier read this run made again is one line there:
    its result is in observations."""
    context = {'now': turn['now'], 'goal': work['goal'], 'followup': work.get('followup'), 'recent': turn['recent']}
    if turn.get('suggested_skill'):
        context['suggested_skill'] = turn['suggested_skill']
    if turn['summary']:
        context['summary'] = turn['summary']
    context.update(tasks=task_memory.context(state), ocr_data_only=image_text[:10000])
    earlier = read_cache.repeated_in(turn['earlier_reads'], work['trace'])
    if earlier:
        context['earlier_reads'] = earlier
    context.update(observations=observations(work['trace']), remaining_steps=remaining_steps)
    return context


NOT_PARALLEL = {'memory', 'ask', 'ask_user', 'finish'}  # memory writes this computer's notes; the others end the step


def _extra_reads(decision, work, seen, note) -> list[tuple]:
    """The decision's ``parallel`` reads that may run (main path): a reading tool of the catalogue, valid arguments,
    not the same call twice in the run. One that may not is an error in the observations, as a step's would be."""
    if not decision.parallel or not agent_tools.main_path():
        return []
    calls = []
    for extra in decision.parallel:
        signature = json.dumps({'tool': extra.tool, 'arguments': extra.arguments}, sort_keys=True, ensure_ascii=False)
        tool = agent_tools.find(extra.tool)
        if (tool is None or tool.terminal or extra.tool in NOT_PARALLEL or agent_tools.asks_first(extra.tool) is not None
                or extra.tool == decision.tool and extra.arguments == decision.arguments):
            record(work, {'tool': extra.tool, 'arguments': extra.arguments,
                          'error': 'Chỉ chạy song song được tool đọc trong danh mục (không phải bản nháp, memory, ask_user, finish).'}, note)
            continue
        if signature in seen:
            continue  # already read in this run: its result is in the observations
        try:
            arguments = tool.arguments.model_validate(extra.arguments)
        except ValidationError as exc:
            record(work, {'tool': extra.tool, 'arguments': extra.arguments, 'error': agent_tools.argument_error(exc)}, note)
            continue
        seen.add(signature)
        calls.append((extra.tool, arguments, tracing.start(extra.tool, as_type='tool', input=tracing.content(
            extra.arguments), metadata={'parallel': True}), note))
    return calls


def _read_batch(calls, state, work, now) -> list[tuple]:
    """(result, kept entry, error) of each read, in order. The same call of a reusable tool in one of the last
    questions gets its kept result (agent/read_cache.py); the others run at the same time, each in a copy of the
    turn's context; one read alone runs as it always did."""
    def one(name, arguments, traced=tracing.NOTHING):
        try:
            with tracing.within(traced):  # what the tool runs (an MCP call, a search) nests under its span
                return agent_tools.execute_read(name, arguments, work, now), None
        except Exception as exc:  # handed back with the read it belongs to
            return None, exc

    kept = [read_cache.reusable(state, name, arguments.model_dump(mode='json'), now) for name, arguments, *_ in calls]
    todo = [index for index, entry in enumerate(kept) if entry is None]
    if len(todo) == 1:
        name, arguments, traced = calls[todo[0]][:3]
        ran = {todo[0]: progress.interruptible(lambda: one(name, arguments, traced))}
    elif todo:
        def all_reads():
            with ThreadPoolExecutor(max_workers=len(todo), thread_name_prefix='agent-read') as pool:
                futures = {index: pool.submit(contextvars.copy_context().run, one, *calls[index][:3]) for index in todo}
                return {index: future.result() for index, future in futures.items()}
        ran = progress.interruptible(all_reads)
    else:
        ran = {}
    outcomes = []
    for index, entry in enumerate(kept):
        if entry is not None:
            outcomes.append((copy.deepcopy(entry['result']), entry, None))
        else:
            result, error = ran[index]
            outcomes.append((result, None, error))
    return outcomes


def _loop(agent, work, state, session, now, image_text, started, persist, seen, views, tool_trace):
    """The steps of ``_run``: decide, check, run one tool; ``tool_trace[0]`` is the step's tool in the trace."""
    from app.core.tasks.task_agent import reply

    max_steps, max_seconds = limits()
    max_tokens = token_limit()
    least = MIN_DECISION_SECONDS if agent_tools.main_path() else 0

    def stopped(used_up: str, nothing_read: str = ''):
        return run_end.at_limit(work, state, image_text, now, persist, used_up, nothing_read or (
            f'Đã dừng ở giới hạn {max_steps} bước hoặc {max_seconds} giây để tránh vòng lặp và chi phí ngoài dự kiến. '
            'Chưa lưu lịch hay gửi đăng ký; nhắn tiếp tục để xử lý phần còn lại.'))

    tokens = 0  # this turn's decisions; a "tiếp tục" turn starts again from 0
    refused = set()  # drafts a tool refused: the same call may run again once something new was read
    finish_now = False  # the previous read was marked last: finish without asking the model again
    # Main path: what does not change while the run goes on is read once (the conversation's transcript and the
    # earlier questions' reads: nothing in a run writes either); the steps only add observations.
    turn = _turn_data(state, now) if agent_tools.main_path() else {}
    if agent_tools.main_path() and not work['trace']:
        # A new run: the reads a skill can start from the student's words alone (the regulations passages) run while
        # the model makes its first decision (goal 3b); the same words the model sees.
        agent_tools.prefetch(redact_user_data(work.get('goal') or ''))
        if not (work.get('followup') or image_text or state.get('pending')):  # a new message alone (chat/route_hint.py)
            turn['suggested_skill'] = route_hint.suggested(work.get('goal') or '')
    for step in range(max_steps):
        tool_trace[0].end()
        progress.checkpoint()  # between steps only: every tool here reads or drafts, none writes outside
        remaining = max_seconds - (clock.monotonic() - started)
        if remaining <= least and not finish_now:  # the read marked last is in: its answer is still written
            return stopped(f'{max_seconds} giây')
        if max_tokens is not None and tokens >= max_tokens and not finish_now:
            spent = f'{max_tokens:,}'.replace(',', '.') + ' token cho các bước suy luận'
            return stopped(spent, f'Đã dừng vì lượt này đã dùng hết giới hạn {spent}, để tránh chi phí ngoài dự kiến. '
                           'Chưa lưu lịch hay gửi đăng ký; nhắn tiếp tục để xử lý phần còn lại.')
        context = (None if finish_now else  # no model call, so no context to build
                   _main_context(work, state, image_text, turn, max_steps - step) if agent_tools.main_path()
                   else _calendar_context(work, state, image_text, max_steps - step, now))
        try:
            decision = (Decision(tool='finish') if finish_now else
                        progress.interruptible(lambda: decide(context, min(settings.intent_timeout_seconds, remaining))))
        except Exception as exc:
            work['status'] = 'interrupted'
            work['failure_type'] = type(exc).__name__
            persist()
            return reply('AI điều phối đang không phản hồi hoặc trả dữ liệu chưa hợp lệ. Chưa lưu lịch hay gửi đăng ký. Tiến trình đã giữ; nhắn tiếp tục để thử lại.', 'unavailable')
        tokens += decision._tokens
        work['tokens'] = tokens
        if decision.plan and not work.get('plan') and agent_tools.main_path():
            work['plan'] = decision.plan  # shown once per run; "tiếp tục" does not show it again
            progress.plan(decision.plan)
        signature = json.dumps(decision.model_dump(exclude={'plan', 'step', 'last', 'note', 'parallel'}), sort_keys=True,
                               ensure_ascii=False)
        note = decision.note if agent_tools.main_path() else ''
        if signature in seen and agent_tools.main_path() and any(item.get('result') for item in work['trace']):
            # The same step again after it gave its result (a memory patch sent twice, 2026-12-04): the work is
            # done, so the answer follows from what was read instead of a "stopped to avoid a loop" message.
            decision = Decision(tool='finish')
            signature = None
        if decision.tool == 'ask' and agent_tools.main_path():  # the old plain question: a card with one text answer
            decision = Decision(tool='ask_user', step=decision.step, arguments={'questions': [
                {'id': 'answer', 'question': str(decision.arguments.get('question') or '')[:300], 'type': 'text'}]})
        tool = agent_tools.find(decision.tool)
        # Main-path finish is no step of its own: its line names the answer step that follows (agent_answer.compose).
        answers = decision.tool == 'finish' and agent_tools.main_path()
        # A memory write is no step in the chat either (owner, 2026-12-03): it shows on the «Bộ nhớ» page only.
        quiet = answers or decision.tool == 'memory'
        if tool and not quiet:
            progress.report(step_title(decision))
        if not tool or signature in seen:
            work['status'] = 'needs_information'
            persist()
            return reply('Mình chưa xác định được bước tiếp theo hợp lệ và đã dừng để tránh lặp. Bạn muốn tiếp tục phần nào?', 'needs_information')
        seen.add(signature)
        tool_trace[0] = tracing.start(decision.tool, as_type='tool', input=tracing.content(decision.arguments),
                                      metadata={'step': step + 1, 'title': step_title(decision)})
        if clock.monotonic() - started >= max_seconds and not answers:  # a finish only writes the answer
            return stopped(f'{max_seconds} giây')
        try:
            args = tool.arguments.model_validate(decision.arguments)
        except ValidationError as exc:
            tool_trace[0].update(level='ERROR', status_message=tracing.failure(exc))
            record(work, {'tool': decision.tool, 'arguments': decision.arguments,
                          'error': agent_tools.argument_error(exc)}, note)
            persist()
            continue
        if decision.tool == 'ask':
            work['status'] = 'needs_information'
            persist()
            # The question is model-written: no address in it is clickable (review F026).
            return reply(args.question + '\nChưa lưu lịch hay thực hiện đăng ký.', 'needs_information', links=[])
        if decision.tool == 'ask_user':  # the run waits for the student's answer on its card (agent/questions.py)
            card = agent_questions.ask(work, args, now)
            work['status'] = 'needs_information'
            tool_trace[0].update(output=tracing.content({'questions': card['questions']}),
                                 metadata={'awaiting_answer': True, 'question_id': card['question_id']})
            persist()
            result = reply(agent_questions.text(args), 'needs_information', links=[])  # model-written: no links
            result.actions.append(card)
            return result
        if decision.tool == 'finish' and agent_tools.main_path():
            tool_trace[0].end()
            return run_end.answer(work, state, image_text, now, persist, decision.step)
        if decision.tool == 'finish':
            work['status'] = 'completed'
            persist()
            if not views:
                views = [agent_tools.render_result(item['tool'], item['result']) for item in work['trace']
                         if item.get('result') and agent_tools.shows_result(item['tool'])]
            return reply('\n\n'.join(views) or 'Chưa có kết quả công cụ. Bạn muốn đọc lịch, tìm giờ trống hay xem dữ liệu học tập?', 'done' if views else 'needs_information')
        target = agent_tools.asks_first(decision.tool)
        if target is not None:  # an MCP call the student allows first (agent/calls.py): the run waits at its card
            values = args.model_dump(mode='json', exclude_none=True)
            try:
                agent_tools.check_call(decision.tool, values)
            except ToolRetry as exc:
                tool_trace[0].update(level='ERROR', status_message=tracing.failure(exc))
                record(work, {'tool': decision.tool, 'arguments': values, 'error': str(exc)}, note)
                persist()
                continue
            tool_trace[0].update(metadata={'awaiting_approval': True})
            card = agent_calls.ask(work, decision.tool, values, target, tool.description, now)
            work['status'] = 'awaiting_call'
            persist()
            result = reply(agent_calls.text(target), 'awaiting_confirmation')
            result.actions.append(card)
            return result
        if agent_tools.drafts(decision.tool):  # draft_calendar, draft_registration, open_request_form: the run ends here
            try:
                if repeated := agent_rest.refuse_repeat(work, decision.tool):
                    raise ToolRetry(repeated)
                with tracing.within(tool_trace[0]):
                    made = agent_tools.make_draft(decision.tool, args, work, now)
                if made.intent is not None and made.intent.action == 'resume' and not state.get('pending'):
                    raise ToolRetry('Không có bản nháp nào đang chờ.')  # show_waiting_draft with nothing waiting
                if made.intent is not None and made.intent.action == 'resume' and (
                        unchanged := agent_rest.refuse_unchanged(state, work.get('followup'))):
                    raise ToolRetry(unchanged)
            except ToolRetry as exc:  # a slot that is not in the latest search: the model chooses again
                refused.add(signature)
                tool_trace[0].update(level='ERROR', status_message=tracing.failure(exc))
                record(work, {'tool': decision.tool, 'arguments': args.model_dump(mode='json'), 'error': str(exc)}, note)
                persist()
                continue
            except ToolStop as exc:  # the calendar changed under the draft: nothing is drafted
                tool_trace[0].update(level='ERROR', status_message=tracing.failure(exc))
                work['status'] = 'needs_information'
                persist()
                return reply(str(exc), 'needs_information')
            if made.intent is None:  # a card the skill shows itself (the form card): nothing waits in the TaskAgent
                result = run_end.with_answer(work, image_text, made.response)
                agent_rest.card_opened(work, decision.tool)
                work['status'] = 'completed'
            elif made.intent.action == 'resume':
                # show_waiting_draft: the waiting draft's card again, as "tiếp tục" typed; it is not replaced, and the
                # student confirms or cancels it there (no run confirms or cancels a draft).
                result = agent.execute(made.intent, state, session)
                work['pending_id'] = state['pending']['id'] if state.get('pending') else None
                work['status'] = 'drafted' if work['pending_id'] else 'completed'
            else:
                # The draft is read like a typed request: with the student's own words (and a photographed class
                # table), a reminder that names no channel also goes to Google once it is connected
                # (personal-calendar before_intent), and a pasted class table is kept (academic-registration).
                words = '\n'.join(filter(None, [work.get('goal'), work.get('followup')]))
                waiting = state.get('pending') or {}
                if agent_tools.main_path() and waiting.get('id') == work.get('pending_id') and not waiting.get('confirmed'):
                    state['pending'] = None  # the run's own unconfirmed draft: the new one replaces it, not held
                agent._run_hooks('before_intent', made.intent, state, words, image_text)
                result = agent.execute(made.intent, state, session)
                work['pending_id'] = state.get('pending', {}).get('id') if state.get('pending') else None
                # Main path: "drafted" only while a card waits (a course registration is a checklist: nothing waits,
                # and tasks/gate.py must not keep the run open for it). The calendar loop keeps its old status.
                waits = work['pending_id'] or not agent_tools.main_path()
                work['status'] = 'drafted' if waits else 'completed'
            tool_trace[0].update(output=tracing.content({'task_status': result.task_status, **made.record}))
            record(work, {'tool': decision.tool, 'result': {'status': result.task_status, **made.record}}, note)
            persist()
            return result
        # A read-only tool (run never writes outside), with the decision's independent reads at the same time.
        # Dừng ends the wait at once (run() keeps the reads that finished).
        calls = [(decision.tool, args, tool_trace[0], note)] + _extra_reads(decision, work, seen, note)
        outcomes = _read_batch(calls, state, work, now)
        failed = False
        for (name, call_args, traced, call_note), (result, reused, error) in zip(calls, outcomes):
            if traced is not tool_trace[0]:  # a parallel read: its own line, after the decision's own
                progress.report(tool_title(name, call_args.model_dump(mode='json')))
            if isinstance(error, ToolRetry):
                # The tool's own words for the model (Google not readable: read this computer, or ask); the run goes
                # on (T-WF-10, T-X-07). No upstream exception text or secret-bearing URLs enter the transcript.
                traced.update(level='ERROR', status_message=tracing.failure(error))
                progress.failed(str(error))  # the tool's own words, shown on its step (never upstream error text)
                record(work, {'tool': name, 'arguments': call_args.model_dump(mode='json'), 'error': str(error)}, call_note)
                if traced is not tool_trace[0]:
                    traced.end()
                failed = True
                continue
            if error is not None:
                traced.update(level='ERROR', status_message=tracing.failure(error))
                progress.failed('Không đọc được dữ liệu này')
                # No upstream exception text or secret-bearing URLs enter the transcript.
                for _, _, other, _ in calls[1:]:
                    other.end()  # the parallel reads' spans; the decision's own ends with the run
                work['status'] = 'interrupted'
                persist()
                return reply('Chưa đọc được lịch hoặc đồ thị trong phạm vi yêu cầu. Nếu cần cả Google, hãy kiểm tra kết nối Google. Chưa thực hiện thay đổi; tiến trình được giữ.', 'unavailable')
            if name == 'memory' and result.get('success'):
                memory_store.refresh_snapshot(state)  # the next steps and turns see the write, not the old snapshot
            if not (quiet and traced is tool_trace[0]):  # a quiet step has no line: its detail would land on the one before
                progress.detail(' · '.join(filter(None, [found(name, result),
                                                         reused and read_cache.reused_detail(reused)])))
            traced.update(output=tracing.content(result), metadata={'found': found(name, result)})
            if traced is not tool_trace[0]:
                traced.end()
            record(work, {'tool': name, 'arguments': call_args.model_dump(mode='json'), 'result': result}, call_note)
            if name != 'skill_view':  # guidance for the model, not something to show the student
                views.append(agent_tools.render_result(name, result))
        persist()
        if outcomes[0][2] is not None:
            continue  # the decision's own read failed: the model chooses again
        seen -= refused
        finish_now = (decision.last and not failed and decision.tool != 'skill_view' and agent_tools.main_path())
    if finish_now:  # the last step allowed was a read marked last: nothing is left but its answer
        return run_end.answer(work, state, image_text, now, persist)
    return stopped(f'{max_steps} bước')
