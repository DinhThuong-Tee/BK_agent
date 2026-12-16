"""Declaration of the built-in skill `academic-progress` (see app/core/skills/api.py).

Left out of the intent prompt until a paid eval adds it (docs/skill_expansion_plan.md 2.4): its reading tools run on
the main path through MCP. The /tiendo command is gone (owner, 2026-12-11).
"""
from app.core.skills.api import Skill
from app.skill_runtime.academic_progress.agent_tools import DRAFT_SAVE_MARKS, ESTIMATE_PROGRESS, GET_GPA, GET_MARKS, GET_PROGRAM

SKILL = Skill(
    id='academic-progress',
    handler='command',
    version='0.1.0',
    requires=('study-profile', 'academic-registration'),
    model_invocable=False,
    agent_tools=(ESTIMATE_PROGRESS, DRAFT_SAVE_MARKS),  # main path only
    api_tools=(GET_GPA, GET_MARKS, GET_PROGRAM, ESTIMATE_PROGRESS),  # tools of mcp_servers (mcp_servers/tools/)
)
