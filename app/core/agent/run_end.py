"""How an agent run ends with words for the student: the answer from what it read, also when the run reaches a limit
(steps, seconds, tokens; runtime.limits and runtime.token_limit)."""
from __future__ import annotations

from app.core import progress
from app.core.agent import answer as agent_answer
from app.core.agent import file_tools
from app.core.agent import read_cache
from app.core.agent import tools as agent_tools
from app.core.chat import follow_up
from app.core.routing_text import has_strong_question
from app.core.tasks.advisory_memory import fresh_advisory, keep_advisory
from app.core.tasks.helpers import reply

UNANSWERED = 'Mình chưa soạn được phần trả lời câu hỏi của bạn; hãy hỏi lại riêng câu đó.'
HELD_MEMORY = ('\n\n_(Lượt này có tệp đính kèm hoặc đọc lịch Google nên điều cần ghi nhớ chưa được lưu; bạn duyệt ở Cá nhân hóa → Bộ nhớ.)_')


def with_held_memory(work, result, persist):
    """The run's answer, saying once that what it wanted to remember waits for the student (memory/store.py
    ``turn_has_file``). A write that is saved stays unsaid (owner, 2026-12-03); this one needs the student."""
    if work.get('held_told') or work['status'] not in {'completed', 'drafted', 'paused_limit'} or not any(
            item.get('tool') == 'memory' and (item.get('result') or {}).get('held') for item in work['trace']):
        return result
    work['held_told'] = True
    persist()
    return result.model_copy(update={'answer': result.answer + HELD_MEMORY})


def with_written_files(work, result, persist):
    """The run's answer with the card of each edited copy it made and each set of files it moved or deleted, once, also when
    the run then failed or stopped at another card: what was made or done must be seen."""
    new = [item for item in file_tools.written(work['trace']) if not item.get('told')]
    if not new:
        return result
    for item in new:
        item['told'] = True
    persist()
    return result.model_copy(update={'actions': [*(item['written'] for item in new), *result.actions]})


def answer(work, state, image_text, now, persist, step=None):
    """The main path's answer from what the run read (agent_answer.compose); a failure keeps the run for "tiếp tục"."""
    goal = '\n'.join(filter(None, [work.get('goal'), work.get('followup')]))
    try:
        with progress.answer_titled(step):
            result = agent_answer.compose(goal, work['trace'], image_text, earlier=read_cache.for_answer(state, now),
                                          previous=read_cache.previous_question(state, now),
                                          kept=read_cache.entries(state, now), now=now)
    except Exception as exc:  # a routed model's failure is ModelFailed (BaseException): one_turn answers it
        work['status'] = 'interrupted'
        work['failure_type'] = type(exc).__name__
        persist()
        return reply('Chưa soạn được câu trả lời từ kết quả vừa đọc. Chưa lưu lịch hay gửi đăng ký; nhắn tiếp tục '
                     'để thử lại.', 'unavailable')
    work['status'] = 'completed'
    if agent_answer.answering_tool(work['trace']) is not None:  # a regulations answer: a form asked next cites it
        asked = str(work.get('goal') or '')
        earlier = fresh_advisory(state, now).get('topic')
        keep_advisory(state, follow_up.previous_for(asked, earlier) or asked, result.citations, now)
    persist()
    return result


def with_answer(work, image_text, card):
    """A card that ends the run (a form, an email), with the answer to the question asked in the same message above it.

    The run ends at the card, so "được nghỉ tối đa bao nhiêu học kỳ, và mở luôn mẫu đơn" used to show the form only,
    although the regulations had been read (don04 of evals/agent/multi_step.jsonl, 2026-12-22). Only for a skill tool
    that writes its own answer, and only when the student asked: a rule read to choose the form is not answered."""
    goal = '\n'.join(filter(None, [work.get('goal'), work.get('followup')]))
    if not ('?' in goal or has_strong_question(goal)):
        return card
    read = [item for item in work['trace'] if agent_answer.answering_tool([item]) is not None]
    if not read:
        return card
    try:
        own = agent_answer.compose(goal, read, image_text)
    except Exception:  # the card is made: it is shown, and the missing part is said (ModelFailed goes to one_turn)
        return card.model_copy(update={'answer': UNANSWERED + '\n\n' + card.answer})
    actions = [*own.actions, *(action for action in card.actions if action not in own.actions)]
    # The card may name the rule of an earlier answer ("Căn cứ từ câu trả lời trước: Điều 17"): its source stays too.
    cited = {citation.id for citation in own.citations}
    citations = [*own.citations, *(citation for citation in card.citations if citation.id not in cited)]
    return own.model_copy(update={'answer': own.answer + '\n\n' + card.answer, 'actions': actions,
                                  'citations': citations, 'task_status': card.task_status})


def at_limit(work, state, image_text, now, persist, used_up: str, nothing_read: str):
    """The run reached a limit. What was already read is answered, with a note that the turn used up ``used_up`` (the
    reads used to be lost); with nothing to answer from, ``nothing_read``. The run stays open for "tiếp tục" either way."""
    read = any(item.get('result') is not None and agent_tools.shows_result(item['tool']) for item in work['trace'])
    if not read:
        work['status'] = 'paused_limit'
        persist()
        return reply(nothing_read, 'waiting')
    result = answer(work, state, image_text, now, persist)
    if work['status'] != 'completed':
        return result
    work['status'] = 'paused_limit'
    persist()
    note = (f'\n\n_(Lượt này đã hết {used_up} nên mình trả lời từ những gì đã đọc được. Nếu còn thiếu, nhắn '
            'tiếp tục để mình làm nốt.)_')
    return result.model_copy(update={'answer': result.answer + note, 'task_status':
                                     'partial' if result.task_status in (None, 'done') else result.task_status})
