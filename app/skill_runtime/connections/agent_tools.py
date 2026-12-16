"""The connections' agent tool (Skill.agent_tools; docs/agent_main_path_plan.md 5g): open the connections card.

The card is the one the keyword route shows (routing.respond): the student checks, links or unlinks Google Calendar,
Telegram and the mailbox there, with its own buttons. The tool reads and writes nothing; Google sign-in still opens in
the system browser from the card. Offered only on the main path (AGENT_MAIN_PATH).
"""
from __future__ import annotations

from typing import Literal

from app.core.skills.api import AgentTool, Draft, Match, ToolArguments, Turn
from app.skill_runtime.connections import routing


class ConnectionsCard(ToolArguments):
    page: Literal['connections', 'mailbox'] = 'connections'


def open_connections(args: ConnectionsCard) -> Draft:
    response = routing.respond(Turn(question=''), Match('connections', args.page))
    return Draft(None, {'page': args.page}, response=response)


OPEN_CONNECTIONS = AgentTool(
    name='open_connections',
    description=('Mở thẻ Kết nối trong chat: xem trạng thái, kết nối hoặc ngắt Google Calendar và Telegram (page = '
                 'connections), hoặc hộp thư Gmail/Outlook dùng gửi đơn (page = mailbox). Sinh viên tự bấm trên thẻ; '
                 'tool không kết nối hay ngắt gì. Chỉ mở khi sinh viên muốn kết nối hay ngắt; hỏi đã kết nối chưa hay '
                 'lịch nhắc qua đâu thì dùng reminder_channels.'),
    arguments=ConnectionsCard, run=open_connections, drafts=True, main_path_only=True,
    title=lambda arguments: 'Mở thẻ hộp thư' if arguments.get('page') == 'mailbox' else 'Mở thẻ Kết nối',
)
