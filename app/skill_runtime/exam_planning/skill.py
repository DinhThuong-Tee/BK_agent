"""Declaration of the built-in skill `exam-planning` (see app/core/skills/api.py).

Steps only: it plans with the calendar and study-profile tools (skills/exam_planning/SKILL.md) and has no tool, action
or route of its own.
"""
from app.core.skills.api import Skill

SKILL = Skill(
    id='exam-planning',
    handler='task-agent',
    version='1.0.0',
    agent_guide=True,
)
