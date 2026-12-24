"""Tool ``plan_classes`` (skill academic-registration): the clash-free choice a registration draft makes
(``class_table.plan_with_wishes``) from the term's timetable file, by the code the app's own route runs
(services/academic_registration/plan_tool.py). What that refuses is INVALID_INPUT here, with the same words.
"""
from __future__ import annotations

from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.services.academic_registration import plan_tool


def run(arguments: dict, context) -> dict:
    try:
        return plan_tool.run(arguments)
    except plan_tool.Refused as refused:
        raise ToolError(ErrorCode.INVALID_INPUT, str(refused)) from None
