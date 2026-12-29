"""A big file fetched in the background and never by halves: the search model, a new version of the app, newer regulations.

It takes its place only when its SHA-256 is the expected one. What has arrived waits beside that place as ``.part``: a lost
connection is tried again until it comes back, from where it stopped, also after the app was closed in between.
"""
from __future__ import annotations

import hashlib
import logging
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from app.core.files import put_in_place

logger = logging.getLogger(__name__)
WAITS = (5, 15, 30, 60)  # seconds between tries without a new byte; the last one for as long as it takes
SPARE_BYTES = 200 * 1024**2
MB = 1_000_000
CANNOT_WRITE = "Không ghi được tệp vào thư mục dữ liệu của app. Kiểm tra ổ đĩa rồi thử lại."
OFFLINE = "Chưa kết nối được tới nơi tải (mất mạng, hoặc Wi-Fi cần đăng nhập). Có mạng lại là app tự tải tiếp."
Tell = Callable[[str, str], None]  # ("downloading", "") or ("waiting", why)


class Failed(RuntimeError):
    """Trying again by itself would not help; the message is for the student."""


class Paused(Exception):
    """``stop`` was set."""


@dataclass(frozen=True)
class Remote:
    url: str
    size: int
    sha256: str


def size_of(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _part(target: Path) -> Path:
    return target.with_name(target.name + ".part")


def arrived(target: Path) -> int:
    return size_of(target) or size_of(_part(target))


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_room(folder: Path, missing: int, spare: int = SPARE_BYTES) -> None:
    free = shutil.disk_usage(folder).free
    if missing > 0 and free < missing + spare:
        raise Failed(f"Ổ đĩa chỉ còn {free / MB:,.0f} MB, cần ít nhất {(missing + spare) / MB:,.0f} MB. Dọn bớt rồi thử lại.".replace(",", "."))


def fetch(remote: Remote, target: Path, stop: threading.Event, tell: Tell) -> None:
    """Returns when ``target`` is the whole file. Failed, Paused, or OSError when the disk refuses."""
    import httpx  # not needed to open the app

    part = _part(target)
    if size_of(target) == remote.size:
        return
    tries = broken = 0
    while True:
        have = size_of(part)
        if have < remote.size:
            try:
                _receive(remote, part, have, stop, tell)
            except httpx.HTTPError as error:
                tries = 0 if size_of(part) > have else tries + 1
                seconds = WAITS[min(tries, len(WAITS) - 1)]
                logger.warning("download: %s at %s bytes (%s); next try in %s s", target.name, size_of(part), type(error).__name__, seconds)
                tell("waiting", OFFLINE)
                if stop.wait(seconds):
                    raise Paused from None
                continue
        if sha256(part) == remote.sha256:
            put_in_place(part, target)
            return
        part.unlink()
        broken += 1
        if broken == 2:
            raise Failed("Tệp tải về hai lần đều sai nội dung, có thể mạng này đã sửa nó. Hãy thử lại bằng mạng khác.")


def _another_file(response, size: int) -> bool:
    """A file is there, of another size than was announced: waiting does not help. A Wi-Fi sign-in page is no file."""
    if response.status_code not in (200, 206) or not response.headers.get("content-type", "").startswith("application/"):
        return False
    total = response.headers.get("content-range", "").rpartition("/")[2] or response.headers.get("content-length", "")
    return total.isdigit() and int(total) != size


def _receive(remote: Remote, part: Path, have: int, stop: threading.Event, tell: Tell) -> None:
    """Append what is missing to ``part``; httpx.HTTPError when it may pass by itself."""
    import httpx

    headers = {"Accept-Encoding": "identity", "User-Agent": "BK-Agent", **({"Range": f"bytes={have}-"} if have else {})}
    with httpx.stream("GET", remote.url, headers=headers, follow_redirects=True, timeout=30) as response:
        whole = response.status_code == 200 and response.headers.get("content-length") == str(remote.size)
        rest = response.status_code == 206 and response.headers.get("content-range") == f"bytes {have}-{remote.size - 1}/{remote.size}"
        if response.status_code in (404, 410):
            raise Failed("Nơi tải không còn tệp này. Thử lại sau; nếu vẫn vậy thì cài bản BK-Agent mới nhất.")
        if _another_file(response, remote.size):
            raise Failed("Tệp ở nơi tải không khớp với thông tin đã công bố nên app không lấy. Hãy thử lại sau.")
        if not (whole or rest):  # too many requests, a server error, the sign-in page of a Wi-Fi network
            raise httpx.HTTPError(f"answered {response.status_code}")
        tell("downloading", "")
        with part.open("ab" if rest else "wb") as output:
            for chunk in response.iter_raw():  # as it comes: gathered into bigger pieces, a cut line would lose the last one
                output.write(chunk)
                if stop.is_set():
                    raise Paused
