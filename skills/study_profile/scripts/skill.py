"""Declaration of the built-in skill `study-profile` (see app/core/skills/api.py)."""
from app.core.skills.api import Skill, TaskAction

from skills.study_profile.scripts.task_profile import StudyProfileTaskMixin
from skills.study_profile.scripts.agent_data import READ_GRAPH

from skills.study_profile.scripts.api_tools import CHECK_REGISTRATION, UPCOMING_DEADLINES

SKILL = Skill(
    id='study-profile',
    handler='task-agent',
    version='1.0.0',
    actions=(
        TaskAction('index_document', 130, method='index_document'),
        TaskAction('graph_query', 140, method='graph_query', opens_task=False),
    ),
    agent_mixin=StudyProfileTaskMixin,
    agent_tools=(READ_GRAPH,),
    api_tools=(READ_GRAPH, CHECK_REGISTRATION, UPCOMING_DEADLINES),  # mcp_servers/study_profile/
)
