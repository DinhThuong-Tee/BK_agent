"""What the school published lately, and one document with the files it links to.

Two sources are listed: the handbook of ctsv.hust.edu.vn (its own API; the page itself is drawn by scripts) and the RSS
feeds of hust.edu.vn. Any other page of ``*.hust.edu.vn`` can be opened by its address.
"""
from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit

from app.skill_runtime.student_qa.school_updates import extract, files, web

CTSV = "https://ctsv.hust.edu.vn"
CTSV_API = CTSV + "/api-t/HWAdmin/"
FEEDS = {f"https://hust.edu.vn/vi/{section}/rss/": name for section, name in
         (("sinh-vien", "Sinh viên"), ("dao-tao", "Đào tạo"), ("tuyen-sinh", "Tuyển sinh"))}
_CTSV_PAGE = re.compile(r"^/so-tay-sv/(\d+)(?:/|$)")
MAX_ATTACHMENTS = 20
_NO_NAME = re.compile(r"\W*(?:(?:xem|tải|tải về|chi tiết|download)\W+)*(?:(?:tại|ở)\s+đây|link|here)?\W*", re.IGNORECASE)  # «TẠI ĐÂY.»


@dataclass(frozen=True)
class Item:
    url: str
    title: str
    source: str  # where it was listed
    date: str  # YYYY-MM-DD, "" when unknown


@dataclass(frozen=True)
class Attachment:
    url: str
    name: str


@dataclass(frozen=True)
class Document:
    url: str
    title: str
    date: str
    text: str  # Markdown; "" for a file, which is read when it is added
    attachments: list[Attachment] = field(default_factory=list)
    data: bytes = b""  # the PDF, Word… file, when the address is one


def normal(url: str) -> str:
    """One document, one address: https, no fragment or trailing slash, a CTSV article by its number."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    article = _CTSV_PAGE.match(parts.path) if host == "ctsv.hust.edu.vn" else None
    path = f"/so-tay-sv/{article[1]}" if article else parts.path.rstrip("/")
    return urlunsplit(("https", host, path, parts.query, ""))


def _slug(title: str) -> str:
    folded = title.lower().replace("đ", "d")
    import unicodedata
    folded = "".join(char for char in unicodedata.normalize("NFD", folded) if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "-", folded).strip("-")[:80] or "bai-viet"


def _ctsv(api: str, body: dict) -> dict:
    fetched = web.fetch(CTSV_API + api, json_body=body)
    try:
        found = json.loads(fetched.data.decode("utf-8-sig"))
    except ValueError:
        raise web.Refused("Trang CTSV trả dữ liệu app không đọc được; có thể trang đã đổi.") from None
    return found if isinstance(found, dict) else {}


def list_ctsv() -> list[Item]:
    items = []
    for row in _ctsv("GetWebTitleLst", {}).get("WebTitleLst") or []:
        kind = str(row.get("TypeDoc") or "")
        # «Sổ tay SV@…» and «Nhập học»; a name starting with "." or "_" is one the site hides.
        if str(row.get("Status")) != "1" or not (kind.startswith("Sổ tay SV") or kind.lower().endswith("nhập học") and kind[0] not in "._"):
            continue
        title = " ".join(str(row.get("Title") or "").split())
        if title and str(row.get("DocumentID") or "").isdigit():
            items.append(Item(f"{CTSV}/so-tay-sv/{row['DocumentID']}/{_slug(title)}", title, "Công tác Sinh viên",
                              str(row.get("TimeCreate") or "")[:10]))
    if not items:
        raise web.Refused("Trang CTSV không trả bài nào; có thể trang đã đổi.")
    return items


def list_feed(url: str, name: str) -> list[Item]:
    data = web.fetch(url).data
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise web.Refused("Nguồn tin của Trường có dạng app không nhận.")
    try:
        tree = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        raise web.Refused("Không đọc được nguồn tin của Trường; có thể trang đã đổi.") from None
    items = []
    for entry in tree.iter("item"):
        link, title = (entry.findtext("link") or "").strip(), html.unescape((entry.findtext("title") or "").strip())
        try:
            date = parsedate_to_datetime(entry.findtext("pubDate") or "").date().isoformat()
        except (TypeError, ValueError):
            date = ""
        if title and web.school_host(urlsplit(link).hostname):
            items.append(Item(link, " ".join(title.split()), name, date))
    return items


def sources() -> list[tuple[str, object]]:
    """(name, list) of every source; one that fails does not stop the others."""
    return [("Công tác Sinh viên", list_ctsv),
            *((name, lambda url=url, name=name: list_feed(url, name)) for url, name in FEEDS.items())]


def _attachments(node, base: str) -> list[Attachment]:
    found: dict[str, Attachment] = {}
    for link in extract.walk(node):
        href = link.attrs.get("href", "").strip() if link.tag == "a" else ""
        if not href:
            continue
        url = urljoin(base, href)
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if not (parts.path.lower().endswith(files.SUFFIXES) or host == "drive.google.com" and "/file/d/" in parts.path):
            continue
        try:
            web.check(url, linked=True)
        except web.Refused:
            continue
        name = extract._inline(link)
        if len(name) < 8 or _NO_NAME.fullmatch(name):  # the file's own name says more; a Drive link has none
            name = (unquote(parts.path.rsplit("/", 1)[-1]) if parts.path.lower().endswith(files.SUFFIXES)
                    else f"Tệp đính kèm {len(found) + 1}" if _NO_NAME.fullmatch(name) else name)
        found.setdefault(url, Attachment(url, name[:200]))
    return list(found.values())[:MAX_ATTACHMENTS]


def document(url: str) -> Document:
    url = web.check(url)
    parts = urlsplit(url)
    article = _CTSV_PAGE.match(parts.path) if parts.hostname == "ctsv.hust.edu.vn" else None
    if article:
        info = _ctsv("GetWebTitleInfo", {"DocumentID": article[1]}).get("WebTitleInfo") or {}
        body = str(info.get("Description") or "")
        if not body:
            raise web.Refused("Không thấy bài này trên trang CTSV.")
        tree = extract.parse(body)
        return Document(url, " ".join(str(info.get("Title") or "").split()) or url, str(info.get("TimeCreate") or "")[:10],
                        extract.markdown(tree), _attachments(tree, url))
    fetched = web.fetch(url)
    if files.kind(fetched.data):
        name = unquote(urlsplit(fetched.url).path.rsplit("/", 1)[-1]) or "Văn bản"
        return Document(url, name, "", "", data=fetched.data)
    tree = extract.parse(fetched.data.decode("utf-8", "replace"))
    nodes = list(extract.walk(tree))
    meta = {node.attrs.get("property", ""): node.attrs.get("content", "") for node in nodes if node.tag == "meta"}
    heading = next((extract._inline(node) for tag in ("h1", "title") for node in nodes if node.tag == tag), "")
    body = (next((node for node in nodes if node.attrs.get("id") == "news-bodyhtml"), None)
            or next((node for node in nodes if node.tag in ("article", "main")), None)
            or next((node for node in nodes if node.tag == "body"), tree))
    text = extract.markdown(body)
    attachments = _attachments(body, fetched.url)
    if not text and not attachments:
        raise web.Refused("Trang này không có chữ để lấy (nội dung có thể được vẽ bằng mã chạy trong trình duyệt).")
    return Document(url, meta.get("og:title") or heading or url,
                    (meta.get("article:modified_time") or meta.get("article:published_time") or "")[:10], text, attachments)
