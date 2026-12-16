"""Tool ``school_week`` (the app's core), ``runs: local``: the same function the app serves at
``/v1/tools/core/school_week`` (app/core/mcp/core_tools.py), over config/school_calendar.yaml; no app needed.
"""
from __future__ import annotations

from pydantic import ValidationError

from app.core.mcp import core_tools
from mcp_servers.core.errors import ErrorCode, ToolError


def run(arguments: dict, context) -> dict:
    try:
        day = core_tools.Day(**arguments)
    except ValidationError:
        raise ToolError(ErrorCode.INVALID_INPUT, "Ngày phải là YYYY-MM-DD có thật.") from None
    return core_tools.school_week(day)
