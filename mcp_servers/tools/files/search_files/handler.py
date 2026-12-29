"""Tool ``search_files``: names and lines of the work folder with a text (services/work_folder/reading.py)."""
from __future__ import annotations

from mcp_servers.services.work_folder import reading
from mcp_servers.services.work_folder.answers import answer


def run(arguments: dict, context) -> dict:
    return answer(reading.search_files, text=arguments["text"], folder=arguments.get("folder", ""))
