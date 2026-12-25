"""The public MCP Registry (registry.modelcontextprotocol.io): servers other people published, found by a word of their
name (docs/mcp_servers.md «Agent tự tìm MCP server»; owner, 2026-12-25).

Only the keyword leaves this computer: one to three English words, checked here (``check_keyword``), so a name, a student
number or a sentence of the student cannot go with it. Anyone may publish in the registry and nobody vouches for an
entry: ``search`` keeps the ones the app could connect to at all (active, Streamable HTTP over https at a public name, no
header to fill in, so no account) and whose words give no orders (remote_check); ``ranked`` puts what fits the need first
and what asks for money last, and ``charges`` / ``covers`` tell the tools and servers that cannot do the work for the
student at all. It downloads no package and runs nobody's code."""
from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from app.core.mcp import catalog, remote_check
from app.core.pii import own_names, redact_user_text
from app.core.routing_text import fold

if TYPE_CHECKING:
    import httpx

SERVERS_URL = "https://registry.modelcontextprotocol.io/v0.1/servers"
OFFICIAL = "io.modelcontextprotocol.registry/official"  # the registry's own notes on an entry: status, isLatest
TIMEOUT = 8.0
MAX_BYTES = 3_000_000
LIMIT = 100  # the most one request may ask for
TRANSPORT: httpx.BaseTransport | None = None  # tests put a fake registry here
_KEYWORD = re.compile(r"[a-z]{2,20}(?:-[a-z]{2,20}){0,2}")
_WORD = re.compile(r"[a-z]{3,}")
_COMMON = frozenset("the and for with from into that this any get use using find show give need want data tool tools server "
                    "mcp api agent agents current today student".split())
# A price of the call itself, as 2,188 tools of the registry word it (read 2026-12-25). An amount alone is not one: "orders
# up to $10,000", "one ticker per call" and "0 credits" are free tools.
_UNIT = r"(?:call|query|request|search|lookup|run|report|page|image|result|month)\b"
_CHARGES = re.compile(
    r"\bx402\b|\bpay[- ]per\b|^\W*paid\b|\bis a paid\b|\bcharges credits\b|\brequires?\b[^.]{0,40}\bsubscription\b"
    r"|\b(?:costs?|price|pay|paid|fee)\b[\s:(]{0,3}(?:\$\s?\d|\d[\d.]*\s?usdc\b|[1-9][\d.]*\s?credits?\b)"
    rf"|\$\s?\d[\d.]*(?:\s?usdc)?\s?(?:/|per)\s?{_UNIT}|\b\d[\d.]*\s?usdc\s?(?:/|per)\s?{_UNIT}"
    r"|\b[1-9]\d*\s?credits?\s?(?:/|per\b)", re.IGNORECASE)
_FREE = re.compile(r"\W*free\b", re.IGNORECASE)  # "FREE. Lists every service with its price"
_DEMO = re.compile(r"\bdemo\b", re.IGNORECASE)
# Many servers cover one country ("US weather", "Environment Canada"): one that says it covers the world is likelier to
# know Hanoi.
_WORLD = re.compile(r"\b(?:global|globally|worldwide|world|any (?:city|country|location|place)|international)\b", re.IGNORECASE)

# Most free rate servers pass on the euro rates of the European Central Bank: 30 currencies, the dong not among them (its
# daily list, read 2026-12-25). Frankfurter alone does not say so: its second version has the dong.
_DONG = frozenset(("vnd", "dong", "vietnamese"))
_ECB = re.compile(r"\bECB\b|\bEuropean Central Bank\b", re.IGNORECASE)
_MORE_THAN_ECB = re.compile(r"\bVND\b|\bVietnam|\bcentral banks\b", re.IGNORECASE)


class RegistryError(RuntimeError):
    """The registry was not asked (a keyword it should not get) or did not answer; the message is Vietnamese."""


def check_keyword(keyword: str) -> str:
    """The keyword as the registry gets it ("exchange rate" → "exchange-rate": its names hold no spaces)."""
    word = "-".join(keyword.lower().replace("_", " ").replace("-", " ").split())
    if not _KEYWORD.fullmatch(word):
        raise RegistryError("keyword phải là 1–3 từ tiếng Anh không dấu, không số, ví dụ weather, currency, exchange rate.")
    spaced = word.replace("-", " ")
    own = {part for name in own_names.get() for part in fold(name).split()}  # the redaction leaves the student's own name
    if redact_user_text(spaced) != spaced or own & set(spaced.split()):
        raise RegistryError("keyword giống tên người nên không được gửi ra ngoài; dùng từ chỉ loại dịch vụ, ví dụ weather.")
    return word


def _fetch(keyword: str) -> list:
    import httpx

    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=False, transport=TRANSPORT) as client, client.stream(
                "GET", SERVERS_URL, params={"search": keyword, "version": "latest", "limit": LIMIT}) as response:
            if response.status_code != 200:
                raise RegistryError(f"MCP Registry trả lỗi HTTP {response.status_code}.")
            body = b""
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise RegistryError("MCP Registry trả về quá nhiều dữ liệu.")
        found = json.loads(body)
    except httpx.HTTPError as failure:
        raise RegistryError(f"Không kết nối được MCP Registry ({type(failure).__name__}).") from None
    except ValueError:
        raise RegistryError("MCP Registry trả dữ liệu không đọc được.") from None
    servers = found.get("servers") if isinstance(found, dict) else None
    return servers if isinstance(servers, list) else []


def public_url(url: object) -> str | None:
    """``url`` when a server found by the agent may be there: what the catalog accepts, at a public name (a server on
    this computer or at a bare address is only ever added by the student on the MCP page)."""
    if not isinstance(url, str) or "{" in url or len(url) > 500:
        return None
    try:
        kept = catalog.remote_url(url)
    except catalog.CatalogError:
        return None
    host = (urlsplit(kept).hostname or "").lower()
    return None if host in remote_check.LOOPBACK or remote_check.is_address(host) or "." not in host else kept


def _words_of(value: object, limit: int) -> str:
    return " ".join(remote_check.visible(value).split())[:limit] if isinstance(value, str) else ""


def _entry(item: object) -> dict | None:
    server = item.get("server") if isinstance(item, dict) else None
    if not isinstance(server, dict) or not isinstance(server.get("name"), str):
        return None
    notes = (item.get("_meta") or {}).get(OFFICIAL) if isinstance(item.get("_meta"), dict) else None
    if isinstance(notes, dict) and (notes.get("status", "active") != "active" or notes.get("isLatest") is False):
        return None
    remotes = server.get("remotes") if isinstance(server.get("remotes"), list) else []
    url = next((kept for remote in remotes if isinstance(remote, dict) and remote.get("type") == "streamable-http"
                and not remote.get("headers") and (kept := public_url(remote.get("url")))), None)
    entry = {"name": _words_of(server["name"], 200), "title": _words_of(server.get("title"), 80),
             "description": _words_of(server.get("description"), 300), "url": url}
    if url is None or not entry["name"] or remote_check.threat(entry["name"], entry["title"], entry["description"]):
        return None
    return {**entry, "title": entry["title"] or entry["name"]}


def search(keyword: str) -> list[dict]:
    """``{name, title, description, url}`` of the servers whose name holds ``keyword`` and that could be connected to,
    one per address, in the registry's order. RegistryError when it was not asked or did not answer."""
    entries: dict[str, dict] = {}
    for item in _fetch(check_keyword(keyword)):
        entry = _entry(item)
        if entry is not None:
            entries.setdefault(entry["url"], entry)
    return list(entries.values())


def words(text: str) -> set[str]:
    """The words of a need that tell one server or tool from another ("rates" also as "rate")."""
    found = {word for word in _WORD.findall(text.lower()) if word not in _COMMON}
    return found | {word[:-1] for word in found if word.endswith("s") and len(word) > 4}


def charges(description: str, server: str = "") -> bool:
    """Whether a tool costs money, credits or a subscription by its own words or those of its ``server`` ("Pay-per-call
    …"): the app has none to give. One that starts with "Free" does not."""
    return not _FREE.match(description) and bool(_CHARGES.search(description) or _CHARGES.search(server))


def covers(need: set[str], text: str) -> bool:
    """False when ``text`` (all the words of a server) names a source that cannot have what the need asks: the dong from
    the European Central Bank alone."""
    return not (need & _DONG and _ECB.search(text)) or bool(_MORE_THAN_ECB.search(text))


def fit(need: set[str], name: str, description: str) -> int:
    """How well a server or a tool fits the need: words in its name count twice, covering the world counts for it and a price
    against it."""
    text = f"{name} {description}"
    score = 2 * len(need & words(name)) + len(need & words(description))
    if score <= 0:
        return 0
    return score + (2 if _WORLD.search(text) else 0) - (4 if charges(description) else 0) - (2 if _DEMO.search(text) else 0)


def ranked(entries: list[dict], need: set[str]) -> list[dict]:
    """The entries, the best fit first; equal ones keep the registry's order."""
    return sorted(entries, key=lambda entry: -fit(need, f"{entry['name']} {entry['title']}", entry["description"]))
