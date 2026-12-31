"""Fetching from the school's websites and nowhere else.

A page is fetched only from ``hust.edu.vn`` or a subdomain, over https. A file it links to may also be on Google Drive or
in the school's storage bucket (the corpus rule, scripts/CLAUDE.md): ``linked=True``. Redirects are followed one at a
time and each address is checked again.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit

MAX_BYTES = 25 * 1024 * 1024
TIMEOUT = 30
SECONDS = 180  # for the whole body: a server that trickles bytes does not hold the worker forever
REDIRECTS = 5
HEADERS = {"User-Agent": "BK-Agent/1.0"}
_DRIVE_FILE = re.compile(r"^/(?:file/d/|uc$|open$)")
_DRIVE_ID = re.compile(r"/file/d/([\w-]+)|[?&]id=([\w-]+)")


class Refused(ValueError):
    """An address that is not fetched, or an answer that is not used; the message is for the student."""


class Busy(Refused):
    """The site takes no more requests for now (429). ``after``: the seconds it asked for, 0 when it did not say."""

    def __init__(self, after: int = 0):
        super().__init__("Trang của Trường đang giới hạn số lần tải (lỗi 429). Đợi ít phút rồi thử lại.")
        self.after = after


@dataclass(frozen=True)
class Fetched:
    url: str
    content_type: str
    data: bytes

    @property
    def is_pdf(self) -> bool:
        return self.data[:1024].lstrip().startswith(b"%PDF-")


def school_host(host: str | None) -> bool:
    host = (host or "").lower().rstrip(".")
    return host == "hust.edu.vn" or host.endswith(".hust.edu.vn")


def check(url: str, *, linked: bool = False) -> str:
    """``url`` as it is fetched (https), or Refused."""
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:
        raise Refused("Địa chỉ không hợp lệ.") from None
    host = (parts.hostname or "").lower()
    outside = linked and (host == "drive.google.com" and _DRIVE_FILE.match(parts.path)
                          or host == "drive.usercontent.google.com"
                          or host == "storage.googleapis.com" and parts.path.startswith("/hust-files/"))
    if (parts.scheme not in ("http", "https") or parts.username or parts.password or port not in (None, 80, 443)
            or "\\" in url or not (school_host(host) or outside)):
        raise Refused("Chỉ lấy được văn bản từ trang chính thức *.hust.edu.vn (và tệp các trang đó dẫn tới).")
    return urlunsplit(("https", host, parts.path or "/", parts.query, ""))


def _direct(url: str) -> str:
    """A Drive view link as the address that gives the file."""
    parts = urlsplit(url)
    if parts.hostname != "drive.google.com":
        return url
    found = _DRIVE_ID.search(url)
    return f"https://drive.google.com/uc?export=download&id={found[1] or found[2]}" if found else url


def fetch(url: str, *, linked: bool = False, json_body: dict | None = None, max_bytes: int = MAX_BYTES) -> Fetched:
    url = _direct(check(url, linked=linked))
    began = time.monotonic()
    import requests  # on first use: the app starts without an HTTP client library (tests/desktop_shell)

    try:
        with requests.Session() as session:
            for _ in range(REDIRECTS + 1):
                with session.request("GET" if json_body is None else "POST", url, json=json_body, headers=HEADERS,
                                     timeout=TIMEOUT, stream=True, allow_redirects=False) as response:
                    if response.is_redirect:
                        url = check(urljoin(url, response.headers["location"]), linked=linked)
                        continue
                    if response.status_code == 429:
                        after = response.headers.get("retry-after", "")
                        raise Busy(int(after) if after.isdigit() else 0)
                    if response.status_code != 200:
                        raise Refused(f"Trang của Trường trả lỗi {response.status_code}.")
                    data = bytearray()
                    for piece in response.iter_content(64 * 1024):
                        data += piece
                        if len(data) > max_bytes:
                            raise Refused(f"Tệp lớn hơn {max_bytes // (1024 * 1024)} MB nên app không lấy.")
                        if time.monotonic() - began > SECONDS:
                            raise Refused("Tải quá lâu; hãy thử lại sau.")
                    return Fetched(url, response.headers.get("content-type", ""), bytes(data))
            raise Refused("Trang chuyển hướng quá nhiều lần.")
    except requests.RequestException:
        raise Refused("Không tải được từ trang của Trường. Kiểm tra mạng rồi thử lại.") from None
