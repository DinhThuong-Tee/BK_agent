"""Tool ``read_file``: a page of a text file of the work folder (services/work_folder/reading.py). A Word, PDF, PowerPoint
or Excel file is read by the app before it gets here (app/core/agent/file_tools.py)."""
from __future__ import annotations

from mcp_servers.services.work_folder import reading
from mcp_servers.services.work_folder.answers import answer


def run(arguments: dict, context) -> dict:
    return answer(reading.read_file, path=arguments["path"], start_line=arguments.get("start_line", 1))
