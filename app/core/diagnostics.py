"""One text file for whoever helps the student: versions, the state of this computer's parts, and the end of the logs, without
secrets and personal data. The student reads it on the page «Ứng dụng», or saves it from the window that says the app did not
start (desktop/shell.py), and sends it on by hand: the app sends it nowhere.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from app.core import paths, pii, tracing
from app.core.clock import LOCAL_TZ
from app.core.persona import personalization

LOGS = {"app.log": 400, "setup.log": 80}  # file of HOME/logs → how many lines of its end
MAX_TAIL = 400_000  # bytes read from the end of a log: Inno Setup writes a line for every file


def file_name() -> str:
    return f"BK-Agent-chan-doan-{datetime.now(LOCAL_TZ):%Y-%m-%d-%H%M}.txt"


def _tail(log: Path, lines: int) -> list[str]:
    try:
        with log.open("rb") as stream:
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - MAX_TAIL))
            text = stream.read()
    except OSError:
        return ["(không có)"]
    encoding = "utf-16-le" if text[1:2] == b"\0" else "utf-8"
    return text.decode(encoding, "replace").splitlines()[-lines:]


def _own_words() -> list[tuple[re.Pattern, str]]:
    """This student in a path or a line: the Windows account and the name they gave the app."""
    home = Path.home()
    found = [(str(home), "<thư mục của bạn>"), (home.as_posix(), "<thư mục của bạn>"), (home.name, "<tên tài khoản>")]
    try:
        found.append((personalization.load().get("name", ""), "<tên của bạn>"))
    except Exception:  # noqa: BLE001 - this file is wanted exactly when something is broken
        pass
    return [(re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", re.IGNORECASE), instead) for word, instead in found if len(word) > 1]


def clean(text: str) -> str:
    """Keys and tokens first, then this student, then other people, addresses, mail and numbers."""
    text = tracing.redact(text)
    for pattern, instead in _own_words():
        text = pattern.sub(instead, text)
    return "\n".join(pii.redact_user_text(line) for line in text.split("\n"))


def report(checked: Iterable[tuple[str, str, str]] = ()) -> str:
    """``checked``: (part, state, what it says) of the page's check (checkup.py); none when the app did not start."""
    free = shutil.disk_usage(paths.HOME).free / 1e9 if paths.HOME.is_dir() else 0
    lines = ["BK-Agent, gói chẩn đoán", f"Lúc: {datetime.now(LOCAL_TZ):%d/%m/%Y %H:%M}",
             f"Phiên bản: {paths.APP_VERSION or 'chạy từ mã nguồn'}, quy chế {paths.CORPUS_VERSION or '(trong mã nguồn)'}",
             f"Windows: {platform.version()}, {platform.machine()}, Python {platform.python_version()}",
             f"Chương trình: {paths.PROGRAM}", f"Dữ liệu: {paths.HOME}, ổ đĩa còn {free:.1f} GB", ""]
    lines += [f"[{state}] {part}: {text}" for part, state, text in checked]
    for name, count in LOGS.items():
        lines += ["", f"=== {name}, {count} dòng cuối ===", *_tail(paths.HOME / "logs" / name, count)]
    return clean("\n".join(lines)) + "\n"
