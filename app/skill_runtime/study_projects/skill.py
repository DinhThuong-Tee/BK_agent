"""Declaration of the built-in skill `study-projects` (see app/core/skills/api.py)."""
from app.core.skills.api import Route, Skill, Stage
from app.skill_runtime.study_projects import routing
from app.skill_runtime.study_projects.agent_tools import OPEN_PROJECTS
from app.skill_runtime.study_projects.api_tools import SEARCH_PROJECT_DOCUMENTS

SKILL = Skill(
    id='study-projects',
    handler='project-advisor',
    version='1.0.0',
    routes=(Route(Stage.KEYWORD, 30, routing.match, routing.respond),),
    agent_tools=(OPEN_PROJECTS,),
    api_tools=(SEARCH_PROJECT_DOCUMENTS,),  # mcp_servers/study_projects/ (listing: YAML over GET /v1/projects)
)
