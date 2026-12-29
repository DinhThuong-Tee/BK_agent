"""Move a file or folder that was just written into its place.

Windows refuses the rename while another program has something of it open, and an antivirus opens whatever was just
written: on the owner's computer 1 of 12 unpacked folders was refused (WinError 5), and free again within 0.1 s
(2026-12-29). So every "write beside it, then rename" of the app goes through ``put_in_place``, which waits a little.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

FILE_WAIT = 2.0  # seconds; the student's own Excel may hold the file for good, so do not make them wait for long
FOLDER_WAIT = 20.0  # an antivirus has thousands of files to look at
PAUSE = 0.05


def put_in_place(source: Path | str, target: Path | str, wait: float | None = None, *, new: bool = False) -> None:
    """``os.replace``: over an old file, never over a folder; ``new``: over nothing (FileExistsError when a file appeared
    there meanwhile), except the same name in other small and capital letters. OSError when Windows still refuses after ``wait`` seconds (by default FILE_WAIT or FOLDER_WAIT)."""
    folder = os.path.isdir(source)
    if (folder or new) and os.path.lexists(target) and not (os.path.normcase(source) == os.path.normcase(target) and str(source) != str(target)):
        raise FileExistsError(f"{target} is already there")
    give_up = time.monotonic() + (wait if wait is not None else FOLDER_WAIT if folder else FILE_WAIT)
    while True:
        try:
            (os.rename if new else os.replace)(source, target)  # on Windows a rename never goes over a file
            return
        except PermissionError:
            if os.name != "nt" or time.monotonic() >= give_up:
                raise
            time.sleep(PAUSE)
