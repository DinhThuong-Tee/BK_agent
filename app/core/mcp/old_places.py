"""The student's MCP settings that sat among the app's own files until 2026-12-29 move to ``HOME`` (bước 8a of
docs/packaging_plan.md):

- a server they added, ``mcp_servers/<name>/`` → ``user_mcp/<name>/``;
- a «Cho agent ngoài gọi» switch that was on, ``external: true`` in ``mcp_servers/servers.yaml`` →
  ``data/mcp-switches.json``, and the ``external`` lines leave servers.yaml.

``move`` runs when the desktop app opens, once it knows no other copy of the app is running (desktop/shell.py). With
nothing left to move it only looks. It is for the repo on its own data: a packaged app never had them there, and a trial
on another folder (``BK_AGENT_HOME``) must not take the owner's. What cannot be moved now stays for the next start."""
from __future__ import annotations

import logging
import re
from pathlib import Path

import yaml

from app.core.files import put_in_place
from app.core.mcp import server_link
from app.core.paths import HOME, PROGRAM

logger = logging.getLogger(__name__)

OLD_ROOT = PROGRAM / "mcp_servers"
EXTERNAL = re.compile(r"^  external: (?:true|false)[ \t]*\r?\n", re.MULTILINE)


def move() -> None:
    if HOME != PROGRAM:
        return
    try:
        _move_switches()
        for head in sorted(OLD_ROOT.glob("*/server.yaml")):
            _move_server(head.parent)
    except Exception:  # noqa: BLE001 - the app opens with or without them
        logger.exception("MCP: old settings could not be moved, trying again at the next start")


def _move_switches() -> None:
    """The new file first, then the old lines: stopped in between, the next start does it again."""
    servers = OLD_ROOT / "servers.yaml"
    text = servers.read_bytes().decode("utf-8") if servers.is_file() else ""
    kept = EXTERNAL.sub("", text)
    if kept == text:
        return
    for name, entry in yaml.safe_load(text).items():
        if isinstance(entry, dict) and entry.get("external") is True and name not in server_link.switches():
            server_link.set_switch(name, True)
            logger.info("MCP: the switch of %s moved to %s", name, server_link.SWITCHES)
    temporary = servers.with_suffix(".yaml.tmp")
    temporary.write_bytes(kept.encode("utf-8"))
    put_in_place(temporary, servers)


def _move_server(folder: Path) -> None:
    from app.core.mcp import catalog  # only when there is a server to move: it loads pydantic before the window opens

    target = catalog.MCP_ROOT / folder.name
    if target.exists():
        logger.warning("MCP: %s stays, there is already a server in %s", folder, target)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        put_in_place(folder, target, wait=0)  # not just written, and the window is waiting to open
    except OSError:
        logger.exception("MCP: %s could not be moved, trying again at the next start", folder)
        return
    logger.info("MCP: server %s moved to %s", folder.name, target)
