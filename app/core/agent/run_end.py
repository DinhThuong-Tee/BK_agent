"""How an agent run ends with words for the student: the answer from what it read, also when the run reaches a limit
(steps, seconds, tokens; runtime.limits and runtime.token_limit)."""
from __future__ import annotations

from app.core import progress
from app.core.agent import answer as agent_answer
from app.core.agent import read_cache
from app.core.agent import tools as agent_tools
from app.core.tasks.helpers import reply


def answer(work, state, image_text, now, persist, step=None):
    """The main path's answer from what the run read (agent_answer.compose); a failure keeps the run for "tiếp tục"."""
    goal = '\n'.join(filter(None, [work.get('goal'), work.get('followup')]))
    try:
        with progress.answer_titled(step):
            result = agent_answer.compose(goal, work['trace'], image_text, earlier=read_cache.for_answer(state, now))
    except Exception as exc:  # a routed model's failure is ModelFailed (BaseException): one_turn answers it
        work['status'] = 'interrupted'
        work['failure_type'] = type(exc).__name__
        persist()
        return reply('Chưa soạn được câu trả lời từ kết quả vừa đọc. Chưa lưu lịch hay gửi đăng ký; nhắn tiếp tục '
                     'để thử lại.', 'unavailable')
    work['status'] = 'completed'
    persist()
    return result


def at_limit(work, state, image_text, now, persist, used_up: str, nothing_read: str):
    """The run reached a limit. On the main path what was already read is answered, with a note that the turn used up
    ``used_up`` (the reads used to be lost); with nothing to answer from, or in the calendar loop, ``nothing_read``.
    The run stays open for "tiếp tục" either way."""
    read = any(item.get('result') is not None and agent_tools.shows_result(item['tool']) for item in work['trace'])
    if not (agent_tools.main_path() and read):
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
