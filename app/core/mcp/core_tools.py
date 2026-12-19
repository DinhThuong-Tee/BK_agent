"""Tools of the app's own core as API / MCP tools: served at POST /v1/tools/core/<name> (skill_api.py) and wrapped by
the tool school_week of the MCP server mcp_servers (mcp_servers/tools/system/school_week/; docs/mcp_plan.md M1). Same shape as ``Skill.api_tools``; read only.

- ``school_week``: which week of the HUST school year a date is in, and the days off that week
  (``app/core/school_calendar``, from config/school_calendar.yaml).
"""
from __future__ import annotations

from datetime import date, timedelta

from pydantic import Field

from app.core import school_calendar
from app.core.clock import now_local
from app.core.skills.api import AgentTool, ToolArguments

SERVER = "bk_agent"
PATH_ID = "core"


class Day(ToolArguments):
    day: date | None = Field(None, description="Ngày cần tra; bỏ trống = hôm nay")


def school_week(args: Day) -> dict:
    day = args.day or now_local().date()
    year = school_calendar.year_of(day)
    if year is None:
        return {"found": False, "day": day.isoformat(),
                "text": f"{day:%d/%m/%Y} không nằm trong năm học nào có kế hoạch trong config/school_calendar.yaml."}
    monday = day - timedelta(days=day.weekday())
    off = {when.isoformat(): name for when, name in year.holidays.items() if monday <= when <= monday + timedelta(days=6)}
    week = year.week_of(day)
    lines = [f"{day:%d/%m/%Y} là tuần {week} của năm học {year.name}."]
    lines += [f"- Nghỉ {when}: {name}" for when, name in sorted(off.items())]
    return {"found": True, "day": day.isoformat(), "school_year": year.name, "week": week, "days_off": off,
            "text": "\n".join(lines)}


SCHOOL_WEEK = AgentTool(
    name="school_week",
    description=("Tra một ngày là tuần thứ mấy của năm học HUST (tuần ghi trong thời khóa biểu, như «Tuần 2-9,11-18») "
                 "và các ngày nghỉ trong tuần đó, theo kế hoạch năm học chính thức."),
    arguments=Day, run=school_week, title=lambda _: "Tra tuần học", render=lambda result: result.get("text", ""))

CORE_TOOLS: tuple[AgentTool, ...] = (SCHOOL_WEEK,)
