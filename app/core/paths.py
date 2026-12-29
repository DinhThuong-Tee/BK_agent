"""The three folders every path of the app starts from (docs/packaging_plan.md, bước 8a).

- ``PROGRAM``: the code and the files that come with it. An update replaces them, so the app never writes there.
- ``HOME``: what belongs to the user: ``data/``, ``logs/``, ``user_skills/``, ``user_mcp/`` and the search model in
  ``.cache/``. An update never touches it.
- ``CORPUS``: the regulations with their sources, the school calendar and the search index. Read only, except that the
  repo rebuilds its own index.

Run from the repo, all three are the repo. The packaged app has ``release.json`` beside its code (its ``corpus`` is the
version of the regulations it came with): ``HOME`` is then ``%LOCALAPPDATA%\\BK-Agent`` and ``CORPUS`` the newer of
``PROGRAM/corpus`` and the ones downloaded since, ``HOME/corpus/<version>``. Under each of the three a file keeps the
path it has in the repo. ``BK_AGENT_HOME`` in the environment moves ``HOME``, for a trial on an empty folder.

The MCP server does not import ``app``: mcp_servers/core/config.py finds ``HOME`` by the same rule, and
tests/core/test_paths.py holds the two together.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Mapping

RELEASE = "release.json"
HOME_VARIABLE = "BK_AGENT_HOME"
VERSION = re.compile(r"[0-9]+(?:\.[0-9]+)*")


def is_packaged(program: Path) -> bool:
    return (program / RELEASE).is_file()


def find_home(program: Path, env: Mapping[str, str]) -> Path:
    chosen = env.get(HOME_VARIABLE, "").strip()
    if chosen:
        return Path(chosen).resolve()
    if not is_packaged(program):
        return program
    return Path(env.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "BK-Agent"


def _version(text: object) -> tuple[int, ...]:
    """(2026, 12, 29) of "2026.12.29"; () of anything else, older than every version."""
    return tuple(map(int, text.split("."))) if isinstance(text, str) and VERSION.fullmatch(text) else ()


def find_corpus(program: Path, home: Path) -> Path:
    if not is_packaged(program):
        return program
    try:
        release = json.loads((program / RELEASE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        release = None
    choices = [(_version(release.get("corpus") if isinstance(release, dict) else None), program / "corpus")]
    downloaded = home / "corpus"
    if downloaded.is_dir():
        choices += [(_version(folder.name), folder) for folder in downloaded.iterdir() if folder.is_dir()]
    return max(choices, key=lambda choice: choice[0])[1]  # the first of equals: the one that came with the app


PROGRAM = Path(__file__).resolve().parents[2]
PACKAGED = is_packaged(PROGRAM)
HOME = find_home(PROGRAM, os.environ)
CORPUS = find_corpus(PROGRAM, HOME)
