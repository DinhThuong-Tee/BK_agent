"""Tool ``list_files``: the work folder's files (services/work_folder/reading.py)."""
from __future__ import annotations

from mcp_servers.services.work_folder import reading
from mcp_servers.services.work_folder.answers import answer


def run(arguments: dict, context) -> dict:
    return answer(reading.list_files, folder=arguments.get("folder", ""), deep=arguments.get("deep", False))
