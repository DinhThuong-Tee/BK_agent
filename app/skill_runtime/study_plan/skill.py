"""Declaration of the built-in skill `study-plan` (see app/core/skills/api.py).

Steps only, like `exam-planning`: it plans with the calendar and study-profile tools (skills/study_plan/SKILL.md) and has
no tool, action or route of its own. Until 2026-12-28 it was a package in user_skills/.
"""
from app.core.skills.api import Skill
from app.skill_runtime.personal_calendar import plan_check

SKILL = Skill(
    id='study-plan',
    handler='task-agent',
    version='1.1.0',
    agent_guide=True,
    answer_check=plan_check.study_plan,
    requires=('personal-calendar',),
)
