"""The held-work agent tool (Skill.agent_tools; docs/agent_main_path_plan.md 5g): show the waiting draft again.

Only the student confirms or cancels a draft: with the card's buttons, or by typing "chốt" / "hủy" on its own, which
code reads (app/core/chat/main_path.py::turn_intent). A longer sentence about the waiting draft ("thôi hủy cái vừa rồi
nha", "ừ đúng rồi đó, cứ tiếp tục đi bạn") reaches the agent loop. This tool draws the draft's card again, as a typed
"tiếp tục" does (the ``resume`` action), so the student presses «Cho phép một lần» or «Hủy» there. The tool never
confirms or cancels anything.
"""
from __future__ import annotations

from app.core.skills.api import AgentTool, Draft, ToolArguments
from app.core.tasks.intent_schema import Intent


class NoArguments(ToolArguments):
    pass


def show_waiting_draft(args: NoArguments) -> Draft:
    return Draft(Intent(action='resume'), {})


SHOW_WAITING_DRAFT = AgentTool(
    name='show_waiting_draft',
    description=('Hiện lại thẻ của bản nháp đang chờ (mục tasks có active=true) khi sinh viên nói về nó bằng một câu '
                 '(muốn hủy, đồng ý, tiếp tục hay xem lại, ví dụ "thôi hủy cái vừa rồi nha", "ừ cứ tiếp tục đi"): sinh '
                 'viên tự bấm «Cho phép một lần» hoặc «Hủy» trên thẻ. Tool không xác nhận hay hủy thay sinh viên. Hỏi lịch đã lưu («lịch ngày '
                 'mai có gì») không phải nói về bản nháp: đọc lịch. '
                 'Không có arguments.'),
    arguments=NoArguments, run=show_waiting_draft, drafts=True,
    title=lambda arguments: 'Hiện lại bản nháp đang chờ',
)
