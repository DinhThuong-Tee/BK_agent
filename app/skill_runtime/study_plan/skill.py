"""Declaration of the built-in skill `study-plan` (see app/core/skills/api.py).

Steps only, like `exam-planning`: it plans with the calendar and study-profile tools (skills/study_plan/SKILL.md) and has
no tool, action or route of its own. The app lays out the days and hours itself (frame.py); the answer model writes what
each session is about. Until 2026-12-28 it was a package in user_skills/.
"""
from app.core.skills.api import Skill
from app.skill_runtime.personal_calendar import plan_check
from app.skill_runtime.study_plan import frame

SKILL = Skill(
    id='study-plan',
    handler='task-agent',
    version='1.2.0',
    agent_guide=True,
    answer_check=plan_check.study_plan,
    answer_frame=frame.build,
    requires=('personal-calendar',),
)
