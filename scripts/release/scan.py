"""Nothing private leaves this computer in a release: look at every file of the built folder before it is packed.

The build takes only what git holds and a few named files, so this finds a mistake, it is not what keeps secrets out.
Three looks: a file that has no business there (a database, a log, a key), text shaped like a key or token in our own
part, and the owner's own words (``forbidden.txt`` beside the signing key: mail addresses, student code) anywhere.
"""
from __future__ import annotations

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.release.common import PRIVATE, Stop

FORBIDDEN = PRIVATE / "forbidden.txt"
CLIENT = "config/google-client.json"  # the shared Google client: it is meant to be inside, and is not secret in an installed app
TOP = {"__pycache__", "app", "bk_agent.py", "config", "corpus", "desktop", "licenses", "mcp_servers", "python", "python-wasi", "release.json",
       "run_local.py", "skills", "webview2"}
OTHERS = ("python/", "python-wasi/", "licenses/", "webview2/")  # other people's files: example keys are part of their documentation
NAMES = re.compile(r"(^|/)(\.env[^/]*|[^/]*\.(sqlite3?|db|log|pem|key|pfx|p12|bak|tmp)([-.][^/]*)?|[^/]*(token|cookie|secret)[^/]*\.(bin|json|txt))$",
                   re.IGNORECASE)
KEYS = {
    "khóa OpenAI/DeepSeek": rb"\bsk-[A-Za-z0-9_-]{20,}",
    "khóa Google": rb"\bAIza[0-9A-Za-z_-]{35}",
    "client secret của Google": rb"\bGOCSPX-[A-Za-z0-9_-]{20,}",
    "token Google": rb"\bya29\.[A-Za-z0-9_-]{20,}|\b1//0[A-Za-z0-9_-]{30,}",
    "khóa Groq": rb"\bgsk_[A-Za-z0-9]{20,}",
    "token GitHub": rb"\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}",
    "token Telegram": rb"\b\d{8,10}:[A-Za-z0-9_-]{35}\b",
    "JWT": rb"\beyJ[A-Za-z0-9_-]{20,}\.eyJ[A-Za-z0-9_-]{20,}\.",
    "khóa riêng": rb"-----BEGIN [A-Z ]*PRIVATE KEY-----\s+[A-Za-z0-9+/=]{20,}",
}


def forbidden_words() -> list[bytes]:
    if not FORBIDDEN.is_file():
        raise Stop(f"chưa có {FORBIDDEN}. Tạo tệp đó, mỗi dòng một chuỗi không được lọt vào bản phát hành "
                   "(email, mã số sinh viên, tên tài khoản Windows của bạn).")
    words = [line.strip() for line in FORBIDDEN.read_text(encoding="utf-8").splitlines()]
    return [word.lower().encode("utf-8") for word in words if word and not word.startswith("#")]


def _look_at(name: str, data: bytes, words: list[bytes]) -> list[str]:
    """What is wrong with one file, one line each; a found key is never printed."""
    lowered = data.lower()
    found = [f"{name}: có chuỗi thứ {index} trong danh sách cấm" for index, word in enumerate(words, 1) if word in lowered]
    if name.startswith(OTHERS):
        return found
    if NAMES.search(name):
        found.append(f"{name}: loại tệp không được đi kèm")
    if name != CLIENT:
        found += [f"{name}: có {what}" for what, pattern in KEYS.items() if re.search(pattern, data)]
    return found


def look(program: Path, words: list[bytes], top: set[str] = TOP) -> tuple[list[str], list[str]]:
    """(what is wrong, the list of files with their hash and size). ``top``: all that may be at the top of the folder."""
    found = [f"không thuộc bản phát hành: {path.name}" for path in program.iterdir() if path.name not in top]
    paths = sorted(program.rglob("*"))
    found += [f"{path.relative_to(program).as_posix()}: liên kết" for path in paths if path.is_symlink()]

    def one(path: Path) -> tuple[list[str], str]:
        name, data = path.relative_to(program).as_posix(), path.read_bytes()
        return _look_at(name, data, words), f"{hashlib.sha256(data).hexdigest()} {len(data):>10} {name}"

    with ThreadPoolExecutor(8) as pool:  # most of the time goes to opening 14,000 files the antivirus has not seen
        seen = list(pool.map(one, [path for path in paths if path.is_file()]))
    return found + [line for lines, _ in seen for line in lines], [line for _, line in seen]


def check(program: Path, top: set[str] = TOP) -> list[str]:
    """Stops the build on any finding; else the list of files."""
    problems, files = look(program, forbidden_words(), top)
    if problems:
        raise Stop("bản dựng có thứ không được phát hành:\n  " + "\n  ".join(problems[:40]))
    return files
