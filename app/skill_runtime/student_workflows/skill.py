"""Declaration of the built-in skill `student-workflows` (see app/core/skills/api.py)."""
from app.core.skills.api import Skill, TaskAction
from app.skill_runtime.student_workflows.agent_tools import SHOW_WAITING_DRAFT

SKILL = Skill(
    id='student-workflows',
    handler='task-agent',
    version='1.0.0',
    actions=(
        TaskAction('advisory', 10),
        TaskAction('clarify', 20),
        TaskAction('resume', 90),
        TaskAction('cancel', 100),
        TaskAction('confirm', 120),
        TaskAction('agent_run', 160),
        TaskAction('tasks_list', 170),
        TaskAction('task_switch', 180),
    ),
    agent_tools=(SHOW_WAITING_DRAFT,),  # main path only
)
