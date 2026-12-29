"""Tool ``read_file``: a page of a text file of the computer (services/computer_files/reading.py). A Word, PDF, PowerPoint
or Excel file is read by the app before it gets here (app/core/agent/file_tools.py)."""
from __future__ import annotations

from mcp_servers.services.computer_files import reading
from mcp_servers.services.computer_files.answers import answer


def run(arguments: dict, context) -> dict:
    return answer(reading.read_file, path=arguments["path"], start_line=arguments.get("start_line", 1))
