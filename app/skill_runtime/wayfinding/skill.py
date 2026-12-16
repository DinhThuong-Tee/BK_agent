"""Declaration of the built-in skill `wayfinding` (see app/core/skills/api.py).

Runs from a keyword route (routing.py: "chỉ đường đến D9 từ cổng Parabol") and the main path's show_directions,
never from the intent model (the /chiduong command is gone, owner 2026-12-11): left out of the intent prompt, so the golden prompt is unchanged (docs/wayfinding_plan.md, decision 6). Read
only: config/wayfinding/ data built from OpenStreetMap; no map service is called.
"""
from app.core.skills.api import Route, Skill, Stage
from app.skill_runtime.wayfinding import routing
from app.skill_runtime.wayfinding.agent_tools import SHOW_DIRECTIONS
from app.skill_runtime.wayfinding.api_tools import FIND_PLACE, GET_DIRECTIONS, NEXT_CLASS
from app.skill_runtime.wayfinding.task_transfers import TransferNoticesMixin

SKILL = Skill(
    id='wayfinding',
    handler='command',
    version='0.2.0',
    requires=('study-profile', 'personal-calendar'),  # next_class.py reads the saved timetable
    model_invocable=False,
    # After the other keyword routes: connections, skills, projects and forms keep their messages.
    routes=(Route(Stage.KEYWORD, 60, routing.match, routing.respond),),
    api_tools=(FIND_PLACE, GET_DIRECTIONS, NEXT_CLASS),  # tools of mcp_servers (mcp_servers/tools/)
    agent_tools=(SHOW_DIRECTIONS,),  # main path only: the intent model still never picks the skill
    agent_mixin=TransferNoticesMixin,  # turn_notices: two classes too far apart for the break (transfers.py)
)
