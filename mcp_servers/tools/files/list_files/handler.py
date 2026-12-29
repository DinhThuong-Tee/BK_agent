"""Tool ``list_files``: the files of a folder of the computer (services/computer_files/reading.py)."""
from __future__ import annotations

from mcp_servers.services.computer_files import reading
from mcp_servers.services.computer_files.answers import answer


def run(arguments: dict, context) -> dict:
    return answer(reading.list_files, folder=arguments.get("folder", ""), deep=arguments.get("deep", False))
