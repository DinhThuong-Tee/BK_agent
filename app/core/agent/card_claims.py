"""An answer that sends the student to a card which is not there.

«Bản nháp sửa đã sẵn sàng, bạn bấm «Cho phép một lần» để ghi» was written after the run had only read the file: no draft
tool had run, so there was no card and nothing to press (seen on the app, 2026-12-30, on a second «làm lại giúp mình»).
The prompt already says that such work ends at a drafting tool; here the code checks it when the run finishes. The run
goes on once with what is missing (``checked`` gives None); an answer that still names a button gets ``NO_CARD``.
"""
from __future__ import annotations

import re

from app.core.agent import answer as agent_answer

_BUTTON = re.compile(r'cho phép một lần|xác nhận gửi', re.IGNORECASE)
GO_ON = ('Câu trả lời vừa soạn mời sinh viên bấm nút duyệt, nhưng lượt này chưa có tool lập nháp nào chạy nên không có thẻ '
         'nào để bấm (thẻ của lượt trước đã đóng). Gọi tool lập nháp của việc đó ngay bây giờ; không làm được thì finish '
         'và nói rõ là chưa lập được bản nháp.')
NO_CARD = '\n\n_(Lượt này app chưa lập bản nháp nào nên không có nút duyệt để bấm, và chưa có gì thay đổi. Bạn nhắn lại việc cần làm nhé.)_'


def _names_a_missing_card(work: dict, state: dict, result) -> bool:
    if not _BUTTON.search(result.answer or '') or state.get('pending'):
        return False
    asked = ' '.join(filter(None, [work.get('goal'), work.get('followup')]))
    if _BUTTON.search(asked):  # a question about the button itself
        return False
    return work.get('status') == 'completed' and agent_answer.answering_tool(work['trace']) is None


def checked(work: dict, state: dict, result):
    """The finished run's answer, or None when the run must go on and make the card its answer named."""
    if not _names_a_missing_card(work, state, result):
        return result
    if work.get('card_missed'):
        return result.model_copy(update={'answer': result.answer + NO_CARD})
    work['card_missed'] = True
    work['status'] = 'running'
    work['trace'] = [*work['trace'], {'error': GO_ON}]
    return None
