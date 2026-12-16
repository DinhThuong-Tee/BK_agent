"""Declaration of the built-in skill `timetable-lookup` (see app/core/skills/api.py).

Left out of the intent prompt until a paid eval adds it (docs/skill_expansion_plan.md 2.4): its tools run on the
main path, and a keyword route (routing.py) answers «hôm nay học gì» / «xuất lịch học» without the intent model. The
/tkb and /homnay commands are gone (owner, 2026-12-11).
"""
from app.core.skills.api import Route, Skill, Stage
from app.skill_runtime.timetable_lookup import routing
from app.skill_runtime.timetable_lookup.agent_tools import (DRAFT_PORTAL_TIMETABLE_CALENDAR, DRAFT_PORTAL_TIMETABLE_REFRESH,
                                                         DRAFT_TIMETABLE_FILE_REFRESH, EXPORT_CLASS_CALENDAR,
                                                         READ_PORTAL_TIMETABLE, READ_TIMETABLE)
from app.skill_runtime.timetable_lookup.task_compare import TimetableChangeNoticesMixin
from app.skill_runtime.timetable_lookup.task_refresh import ClassRefreshMixin


class TimetableTaskMixin(ClassRefreshMixin, TimetableChangeNoticesMixin):
    """The class refresh drafts (task_refresh.py) and the notice of a changed timetable file (task_compare.py)."""


from app.skill_runtime.timetable_lookup.api_tools import CLASSES_ON, COMPARE_TIMETABLE

SKILL = Skill(
    id='timetable-lookup',
    handler='command',
    version='0.1.0',
    # saved_days.py: saved classes and the walk between them (wayfinding), the .ics file (personal-calendar);
    # task_refresh.py: the overlap check of the study profile (study-profile)
    requires=('academic-registration', 'wayfinding', 'personal-calendar', 'study-profile'),
    model_invocable=False,
    # main path only; the QLĐT timetable is read, and put in the calendar only on request (portal_timetable.py)
    api_tools=(READ_TIMETABLE, READ_PORTAL_TIMETABLE, CLASSES_ON, COMPARE_TIMETABLE),  # tools of mcp_servers (mcp_servers/tools/)
    # MCP write tools: the QLĐT timetable into the calendar, approved on the MCP page (docs/mcp_plan.md M3)
    draft_api_tools=(DRAFT_PORTAL_TIMETABLE_CALENDAR, DRAFT_PORTAL_TIMETABLE_REFRESH),
    agent_tools=(READ_TIMETABLE, READ_PORTAL_TIMETABLE, DRAFT_PORTAL_TIMETABLE_CALENDAR,
                 DRAFT_PORTAL_TIMETABLE_REFRESH, DRAFT_TIMETABLE_FILE_REFRESH, EXPORT_CLASS_CALENDAR),
    agent_mixin=TimetableTaskMixin,  # class refresh drafts; turn_notices: a new timetable file differs
    # «hôm nay học gì», «lịch học tuần này», «xuất lịch học»: after the forms (50), before wayfinding (60)
    routes=(Route(Stage.KEYWORD, 55, routing.match, routing.respond),),
)
