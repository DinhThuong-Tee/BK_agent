"""The wayfinding agent tool (Skill.agent_tools; docs/agent_main_path_plan.md 5g): the way to a building or room.

Runs the same code as the keyword route (directions.answer) on «<đích> từ <điểm đi>»: config/wayfinding/ data built from
OpenStreetMap, no map service; the answer, the route image and the origin picker are the route's own.
The destination must be a place the keyword route would take (routing.destination: a place of the school, a gate, a
named landmark, «lớp tiếp theo»); anything else goes back to the model (ToolRetry), as «X ở đâu?» and places outside
the school stay with the regulations Q&A (decision 5).
Without a starting point the card asks for it and the run waits: the next message that says where the student stands
(``routing.says_where``) goes on with it, so the destination is not asked again.
"""
from __future__ import annotations

from pydantic import Field

from app.core.skills.api import AgentTool, Draft, ToolArguments, ToolRetry
from app.core.tasks.helpers import reply


class Directions(ToolArguments):
    destination: str = Field(min_length=1, max_length=120)
    origin: str | None = Field(default=None, max_length=120)


def show_directions(args: Directions) -> Draft:
    from mcp_servers.services.wayfinding import directions
    from app.skill_runtime.wayfinding import routing
    if routing.destination(args.destination) is None:
        raise ToolRetry(f'"{args.destination}" không phải một tòa, cổng hay mốc trong khu Bách khoa mà bản đồ có. Hỏi '
                        'nơi đó ở đâu hay về một sự kiện thì search_regulations; còn lại thì ask.')
    text = args.destination + (f' từ {args.origin}' if args.origin else '')
    return Draft(None, {'destination': args.destination, 'origin': args.origin}, response=reply(*directions.answer(text)))


def says_where(text: str) -> bool:
    from app.skill_runtime.wayfinding import routing
    return routing.says_where(text)


SHOW_DIRECTIONS = AgentTool(
    name='show_directions',
    description=('Chỉ đường đi bộ trong khuôn viên Bách khoa tới một tòa, phòng hay địa điểm (destination: "D9", '
                 '"D3-5 301", "thư viện Tạ Quang Bửu", "lớp tiếp theo"); origin là điểm đi nếu sinh viên nói (cổng '
                 'Parabol, B5…), bỏ trống thì thẻ hỏi điểm đi. Chỉ khi sinh viên nhờ chỉ đường; "X ở đâu" thì '
                 'search_regulations.'),
    arguments=Directions, run=show_directions, drafts=True, takes_answer=says_where,
    title=lambda arguments: f"Chỉ đường tới {arguments.get('destination', '')}".strip(),
)
