"""Declaration of the built-in skill `personal-calendar` (see app/core/skills/api.py)."""
from app.core.skills.api import Skill, TaskAction

from app.skill_runtime.personal_calendar.task_calendar import CalendarTaskMixin
from app.skill_runtime.personal_calendar.agent_tools import (DRAFT_CALENDAR, DRAFT_CALENDAR_CHANGE, DRAFT_GOOGLE_COPY,
                                                         FIND_FREE_SLOTS, READ_SCHEDULE, REMINDER_CHANNELS)

SKILL = Skill(
    id='personal-calendar',
    handler='task-agent',
    version='1.0.0',
    requires=('connections', 'study-profile'),
    actions=(
        TaskAction('calendar_add', 30, method='calendar'),
        TaskAction('calendar_update', 40, method='calendar'),
        TaskAction('calendar_list', 50, method='calendar_list', opens_task=False),
        TaskAction('calendar_delete', 60, method='calendar'),
        # Only from the agent's draft_google_copy (no IntentLine: the intent model never chooses it).
        TaskAction('calendar_mirror', 65, method='calendar_mirror'),
    ),
    agent_mixin=CalendarTaskMixin,
    # mcp_servers/personal_calendar/ (deprecated: the server mcp_servers has the same tools, bước 4d of
    # docs/mcp_server_plan.md; these routes stay, its runs: app tools call them)
    api_tools=(READ_SCHEDULE, FIND_FREE_SLOTS, REMINDER_CHANNELS),
    draft_api_tools=(DRAFT_CALENDAR_CHANGE, DRAFT_GOOGLE_COPY),  # MCP write tools, approved on the MCP page
    agent_tools=(READ_SCHEDULE, FIND_FREE_SLOTS, DRAFT_CALENDAR, DRAFT_CALENDAR_CHANGE, REMINDER_CHANNELS,
                 DRAFT_GOOGLE_COPY),
)
