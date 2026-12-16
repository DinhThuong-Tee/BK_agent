"""Declaration of the built-in skill `custom-skills` (see app/core/skills/api.py)."""
from app.core.skills.api import Route, Skill, Stage
from app.skill_runtime.custom_skills import routing
from app.skill_runtime.custom_skills.agent_tools import LIST_USER_SKILLS, OPEN_SKILLS, USE_USER_SKILL

SKILL = Skill(
    id='custom-skills',
    handler='skill-library',
    version='1.0.0',
    routes=(Route(Stage.KEYWORD, 20, routing.match_listing, routing.respond),
            Route(Stage.KEYWORD, 40, routing.match_management, routing.respond)),
    agent_tools=(LIST_USER_SKILLS, USE_USER_SKILL, OPEN_SKILLS),  # main path only
    api_tools=(LIST_USER_SKILLS,),  # mcp_servers/custom_skills/ (deprecated: mcp_servers/tools/list_user_skills calls it)
)
