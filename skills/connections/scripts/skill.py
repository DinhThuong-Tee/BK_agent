"""Declaration of the built-in skill `connections` (see app/core/skills/api.py)."""
from app.core.skills.api import Route, Skill, Stage, TaskAction
from skills.connections.scripts import routing
from skills.connections.scripts.agent_tools import OPEN_CONNECTIONS

SKILL = Skill(
    id='connections',
    handler='task-agent',
    version='1.0.0',
    routes=(Route(Stage.KEYWORD, 10, routing.match, routing.respond),),
    agent_tools=(OPEN_CONNECTIONS,),
    actions=(
        TaskAction('google_connect', 110, method='google_connect', opens_task=False),
        TaskAction('telegram_pair', 150, method='telegram_pair', opens_task=False),
    ),
)
