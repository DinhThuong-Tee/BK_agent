"""Tool ``search_files``: files of the computer with a text in their name or, of a text file, in it (services/computer_files/reading.py)."""
from __future__ import annotations

from mcp_servers.services.computer_files import reading
from mcp_servers.services.computer_files.answers import answer


def run(arguments: dict, context) -> dict:
    return answer(reading.search_files, text=arguments["text"], folder=arguments.get("folder", ""))
