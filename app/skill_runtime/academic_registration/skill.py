"""Declaration of the built-in skill `academic-registration` (see app/core/skills/api.py)."""
from app.core.skills.api import Skill, TaskAction

from app.skill_runtime.academic_registration.agent_tools import DRAFT_REGISTRATION
from app.skill_runtime.academic_registration.api_tools import PLAN_CLASSES
from app.skill_runtime.academic_registration.task_registration import RegistrationTaskMixin

SKILL = Skill(
    id='academic-registration',
    handler='task-agent',
    version='1.0.0',
    requires=('study-profile', 'personal-calendar'),
    actions=(
        TaskAction('course_register', 70, method='registration'),
        TaskAction('class_register', 80, method='registration'),
    ),
    agent_mixin=RegistrationTaskMixin,
    agent_tools=(DRAFT_REGISTRATION,),
    api_tools=(PLAN_CLASSES,),  # tools of mcp_servers (mcp_servers/tools/)
    draft_api_tools=(DRAFT_REGISTRATION,),  # MCP write tool: approved, then «Tiếp tục» on the MCP page
)
