"""The reads of the conversation's earlier questions, kept for its next ones (owner, 2026-12-15).

Each question starts a new agent run with an empty trace (runtime._run), so what the earlier questions read (the
regulations passages, the timetable, the study graph …) used to survive only as the answer written from it. When a run
is replaced by the next question, its reads move here, in the chat state (``state['read_cache']``), stamped with the
run's goal and time. A read stays while it belongs to one of the last ``READ_CACHE_TURNS`` questions and is younger
than ``READ_CACHE_MINUTES``; 0 minutes turns the cache off.

Two uses:
- ``earlier_reads`` in the decision context and ``earlier_results`` for the answer model: a question that follows up
  on, or asks again about, what was read can be answered from it without reading again. ``for_prompt`` is put
  together once per run (runtime._turn_data) and ``repeated_in`` shortens a read the run made again;
- ``reusable``: a tool marked ``AgentTool.reusable`` (data that does not change within the hour, such as the
  regulations corpus) called again with the same arguments gets the kept result instead of running again.
Only reads are kept: never a draft, a memory write, a skill_view, an error or a call the student allowed first.
The student's own data (calendar, marks) may change after a read: the prompt tells the model to read it again when the
goal needs it as it is now.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from app.core.agent import tools as agent_tools
from app.core.chat import follow_up
from app.core.settings import settings

KEY = 'read_cache'
ENTRY_CHARS = 16_000    # a larger result is not kept (the chat state is saved after every step)
PROMPT_CHARS = 12_000   # of earlier reads shown to the decision model; older ones fold to one line
ANSWER_CHARS = 12_000   # of earlier results shown to the answer model
MAX_ENTRIES = 24
NOT_KEPT = {'skill_view', 'memory', 'ask', 'finish'}
OMITTED = 'Kết quả đầy đủ đã lược khỏi ngữ cảnh; gọi lại tool nếu cần.'


def enabled() -> bool:
    return settings.read_cache_minutes > 0


def _keeps(item: dict) -> bool:
    name = item.get('tool') or ''
    if name in NOT_KEPT or 'result' not in item or item.get('error') or not isinstance(item['result'], dict):
        return False
    if agent_tools.drafts(name) or agent_tools.asks_first(name) is not None:
        return False
    return len(json.dumps(_kept_result(item['result']), ensure_ascii=False, default=str)) <= ENTRY_CHARS


def _kept_result(result: dict) -> dict:
    """The result without its card: a follow-up reads the text, and the card would push it over ENTRY_CHARS."""
    return {key: value for key, value in result.items() if key not in ('card', 'card_text')}


def _signature(tool: str, arguments: dict) -> str:
    return json.dumps([tool, arguments or {}], sort_keys=True, ensure_ascii=False, default=str)


def _at(entry: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(entry['at'])
    except (KeyError, TypeError, ValueError):
        return None


def entries(state: dict, now: datetime) -> list[dict]:
    """The kept reads still fresh, oldest first: from the last READ_CACHE_TURNS questions, within READ_CACHE_MINUTES."""
    if not enabled():
        return []
    kept = [entry for entry in state.get(KEY) or [] if isinstance(entry, dict)]
    runs = list(dict.fromkeys(entry.get('run') for entry in kept))[-settings.read_cache_turns:]
    oldest = now - timedelta(minutes=settings.read_cache_minutes)
    fresh = []
    for entry in kept:
        at = _at(entry)
        if entry.get('run') not in runs or at is None or (at.tzinfo is None) != (now.tzinfo is None):
            continue
        if oldest <= at <= now + timedelta(minutes=5):  # a time ahead of now (a clock set back) is not trusted
            fresh.append(entry)
    return fresh


def _topic(goal: str, earlier: str, trace: list[dict]) -> str:
    """The question a follow-up asked after this run goes on from: the goal, or, when the goal is a follow-up itself,
    the question its chain started from, so "Còn K67 thì sao?", "Còn K66 thì sao?" both stay on the one that names the
    topic. A follow-up with words of its own moves the chain to the search the model wrote in full for it: after "Còn
    học phí K66 thì sao?", "Còn K65 thì sao?" asks about the fees (it was answered as the scholarship question before
    them, eval of 2026-12-25)."""
    started = follow_up.previous_for(goal, earlier)
    if started is None:
        return goal
    if not follow_up.names_nothing(goal):
        for item in trace:
            query = str((item.get('arguments') or {}).get('query') or '')
            if query and _keeps(item) and _answers(item['tool']) and not follow_up.is_follow_up(query):
                return query[:300]
    return started


def _answers(tool: str) -> bool:
    """A tool that writes its own answer (the regulations)."""
    return getattr(agent_tools.skill_tool(tool), 'answer', None) is not None


def keep(state: dict, work: dict, now: datetime) -> None:
    """Move a finished run's reads into the cache (newer reads of the same tool and arguments replace older ones),
    and drop what is no longer fresh. ``topic`` (``_topic``) is what a follow-up asked next goes on from."""
    if not enabled():
        state.pop(KEY, None)
        return
    at = work.get('started_at') or now.isoformat()
    goal = str(work.get('goal') or '')[:300]
    # As the run saw it when it started: the earlier question may have expired since.
    topic = _topic(goal, previous_question(state, _at({'at': at}) or now), work.get('trace') or [])
    new = [{'run': work.get('id'), 'goal': goal, 'topic': topic, 'at': at, 'tool': item['tool'],
            'arguments': item.get('arguments') or {}, 'result': _kept_result(item['result'])}
           for item in work.get('trace') or [] if _keeps(item)]
    signatures = {_signature(entry['tool'], entry['arguments']) for entry in new}
    older = [entry for entry in state.get(KEY) or []
             if isinstance(entry, dict) and _signature(entry.get('tool'), entry.get('arguments')) not in signatures]
    state[KEY] = older + new
    state[KEY] = entries(state, now)[-MAX_ENTRIES:]


def reusable(state: dict, name: str, arguments: dict, now: datetime) -> dict | None:
    """The kept result of the same call when its tool is marked ``reusable``, or None."""
    if not getattr(agent_tools.skill_tool(name), 'reusable', False):
        return None
    signature = _signature(name, arguments)
    for entry in reversed(entries(state, now)):
        if _signature(entry['tool'], entry['arguments']) == signature:
            return entry
    return None


def reused_detail(entry: dict) -> str:
    at = _at(entry)
    return 'Dùng lại kết quả đã tra' + (f' lúc {at:%H:%M}' if at else '')


def for_prompt(state: dict, now: datetime) -> list[dict]:
    """``earlier_reads`` for the decision model: the newest whole within PROMPT_CHARS, older ones as one line."""
    from app.core.agent import runtime as agent_runtime  # found(): one line per tool, as the run's own observations

    shown, used = [], 0
    for entry in reversed(entries(state, now)):
        item = {'goal': entry['goal'], 'at': entry['at'], 'tool': entry['tool'], 'arguments': entry['arguments'],
                'result': entry['result']}
        size = len(json.dumps(item, ensure_ascii=False, default=str))
        if not shown or used + size <= PROMPT_CHARS:  # the newest read is always whole (as runtime.observations)
            used += size
        else:
            summary = agent_runtime.found(entry['tool'], entry['result'])
            item = {**{key: item[key] for key in ('goal', 'at', 'tool', 'arguments')},
                    'result_summary': ' '.join(filter(None, [summary, OMITTED]))}
        shown.append(item)
    return shown[::-1]


REPEATED = 'Lượt này đã đọc lại đúng lời gọi này; kết quả ở observations.'


def repeated_in(earlier: list[dict], trace: list[dict]) -> list[dict]:
    """``earlier_reads`` (``for_prompt``) for one decision of a run: an earlier read that this run made again, with the
    same tool and arguments and a result (a ``reusable`` call gets the kept result), keeps only its goal, time and call,
    since the same result is in ``observations``: the model is not sent it twice (2026-12-16)."""
    again = {_signature(item.get('tool'), item.get('arguments')) for item in trace if 'result' in item}
    if not again:
        return earlier
    return [{**{key: entry[key] for key in ('goal', 'at', 'tool', 'arguments')}, 'result_summary': REPEATED}
            if _signature(entry['tool'], entry['arguments']) in again else entry for entry in earlier]


def previous_question(state: dict, now: datetime) -> str:
    """The student's words of the last earlier question that a tool writing its own answer (the regulations) was read
    for, or ''; for a follow-up, the question its chain started from (``topic``)."""
    for entry in reversed(entries(state, now)):
        if _answers(entry['tool']):
            return entry.get('topic') or entry['goal']  # an entry kept before 2026-12-25 has no topic
    return ''


def for_answer(state: dict, now: datetime) -> list[str]:
    """``earlier_results`` for the answer model: what each earlier read shows the student, newest first within
    ANSWER_CHARS. A tool that writes its own answer (the regulations, with its sources) is left out: the model calls
    it again, and a ``reusable`` call gets the kept passages."""
    texts, used = [], 0
    for entry in reversed(entries(state, now)):
        name = entry['tool']
        if not agent_tools.shows_result(name) or _answers(name):
            continue
        text = agent_tools.render_result(name, entry['result'])
        if not text:
            continue
        at = _at(entry)
        text = f"[Đã đọc{f' lúc {at:%H:%M}' if at else ''} cho câu hỏi: {entry['goal']}]\n{text}"
        if used + len(text) > ANSWER_CHARS:
            break
        texts.append(text)
        used += len(text)
    return texts[::-1]
