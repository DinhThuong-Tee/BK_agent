"""The app's own installer (scripts/release/bk-agent.iss) run on the copy of the app that is open.

``HOME/updates`` keeps one for this version, which puts itself there when it installs, and one for the version before, to go
back to. Only the standard library: opening.py uses it when the rest of the app may be broken.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from app.core import paths

FOLDER = paths.HOME / "updates"
LOG = paths.HOME / "logs" / "setup.log"
NOT_SWAPPED = 10  # its exit code when the new version could not take the place of the old one
_NAME = re.compile(rf"BK-Agent-Setup-({paths.VERSION.pattern})\.exe(\.part)?")


def file_of(version: str) -> Path:
    return FOLDER / f"BK-Agent-Setup-{version}.exe"


def run(version: str, *switches: str) -> subprocess.Popen:
    """It goes on after the app has quit, which it asks for itself once the new version has arrived beside the old one."""
    LOG.parent.mkdir(parents=True, exist_ok=True)
    apart = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    return subprocess.Popen([str(file_of(version)), "/SUPPRESSMSGBOXES", "/NORESTART", f"/DIR={paths.PROGRAM}", f"/LOG={LOG}", *switches],
                            cwd=FOLDER, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=apart)


def keep_only(versions: set[str | None]) -> None:
    """Delete the installers of other versions."""
    if FOLDER.is_dir():
        for path in FOLDER.iterdir():
            found = _NAME.fullmatch(path.name)
            if found and found[1] not in versions:
                path.unlink(missing_ok=True)
