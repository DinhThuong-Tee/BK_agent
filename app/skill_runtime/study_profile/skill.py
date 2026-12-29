"""Declaration of the built-in skill `study-profile` (see app/core/skills/api.py)."""
from app.core.skills.api import Skill, TaskAction

from app.skill_runtime.study_profile.task_profile import StudyProfileTaskMixin
from app.skill_runtime.study_profile.agent_data import READ_GRAPH
from app.skill_runtime.study_profile.draft_facts import DRAFT_PROFILE_FACTS

from app.skill_runtime.study_profile.api_tools import CHECK_REGISTRATION, UPCOMING_DEADLINES

SKILL = Skill(
    id='study-profile',
    handler='task-agent',
    version='1.0.0',
    actions=(
        TaskAction('index_document', 130, method='index_document'),
        TaskAction('graph_query', 140, method='graph_query', opens_task=False),
    ),
    agent_mixin=StudyProfileTaskMixin,
    agent_tools=(READ_GRAPH, DRAFT_PROFILE_FACTS),
    api_tools=(READ_GRAPH, CHECK_REGISTRATION, UPCOMING_DEADLINES),  # tools of mcp_servers (mcp_servers/tools/)
)
