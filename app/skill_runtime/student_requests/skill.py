"""Declaration of the built-in skill `student-requests` (see app/core/skills/api.py)."""
from app.core.skills.api import Route, Skill, Stage
from app.skill_runtime.student_requests import routing
from app.skill_runtime.student_requests.agent_tools import COMPOSE_MESSAGE, OPEN_REQUEST_FORM

SKILL = Skill(
    id='student-requests',
    handler='student-request-composer',
    version='1.0.0',
    routes=(Route(Stage.KEYWORD, 50, routing.match, routing.respond),),
    agent_tools=(OPEN_REQUEST_FORM, COMPOSE_MESSAGE),
)
