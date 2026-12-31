"""Declaration of the built-in skill `academic-progress` (see app/core/skills/api.py).

Its reading tools run in the agent loop through MCP (docs/lich_su/skill_expansion_plan.md 2.4). The /tiendo command is gone (owner, 2026-12-11).
"""
from app.core.skills.api import Skill
from app.skill_runtime.academic_progress.agent_tools import DRAFT_SAVE_MARKS, ESTIMATE_PROGRESS, GET_GPA, GET_MARKS, GET_PROGRAM

SKILL = Skill(
    id='academic-progress',
    handler='command',
    version='0.1.0',
    requires=('study-profile', 'academic-registration'),
    agent_tools=(ESTIMATE_PROGRESS, DRAFT_SAVE_MARKS),  # main path only
    api_tools=(GET_GPA, GET_MARKS, GET_PROGRAM, ESTIMATE_PROGRESS),  # tools of mcp_servers (mcp_servers/tools/)
)
