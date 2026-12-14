"""Which of the app's own routes an MCP tool may wrap, and the HTTP request one call becomes.

A tool only ever calls this app (http://127.0.0.1:8000, owner 2026-12-09): the endpoint is a documented API route
of the app's OpenAPI schema, written as its path (``/v1/projects/{project_id}``) or as the full local URL
(``catalog.local_path``). Some routes are never wrapped:
- the MCP endpoints and the MCP page's own API, so a call can never approve another call;
- sending mail (only mail_send.py prepare -> «Xác nhận gửi» -> confirm, CLAUDE.md), chat (a «chốt» sent through a
  tool would confirm a draft without its card), running a user skill's script, OAuth, Telegram and the desktop shell.

A route other than GET is a write: each call waits for the student's «Cho phép một lần» on the MCP page (owner,
2026-12-09: "tool ghi chỉ tạo bản nháp"), except the POST routes that only read: ``READ_ONLY`` and the skills' API
tools under ``SKILL_TOOLS`` (``x-read-only`` in the schema).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import quote

from app.core.mcp.catalog import CatalogError, local_path

DENIED_PREFIXES = (
    "/mcp", "/v1/mcp",
    "/v1/chat",
    "/v1/student-requests/mail",
    "/v1/skills/script-runs",
    "/v1/google", "/v1/telegram", "/v1/desktop",
    "/v1/models/signin",
)
READ_ONLY = frozenset({("POST", "/retrieval")})  # POST for its JSON body; it only searches the regulations
SKILL_TOOLS = "/v1/tools"  # the skills' API tools (skill_api.py): POST for a JSON body, read only (registry.validate)
SKILL_DRAFTS = "/v1/drafts"  # the skills' drafting tools (drafts.py): a write, the draft is confirmed on the MCP page
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
_PARAM = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?::([a-z]+))?\}")


@dataclass(frozen=True)
class Endpoint:
    method: str
    path: str
    summary: str = ""
    declared_read_only: bool = False  # the route's OpenAPI operation says ``x-read-only`` (the skills' API tools)

    @property
    def read_only(self) -> bool:
        return (self.method == "GET" or (self.method, self.path) in READ_ONLY or self.declared_read_only
                or (self.method == "POST" and self.path.startswith(SKILL_TOOLS + "/")))

    @property
    def drafts(self) -> bool:
        """A drafting tool: the call drafts first, then waits with the draft's preview (protocol.call_draft)."""
        return self.method == "POST" and self.path.startswith(SKILL_DRAFTS + "/")

    @property
    def path_params(self) -> tuple[str, ...]:
        return tuple(match.group(1) for match in _PARAM.finditer(self.path))

    def as_dict(self) -> dict:
        return {"method": self.method, "path": self.path, "summary": self.summary, "read_only": self.read_only,
                "path_params": list(self.path_params)}


def denied(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in DENIED_PREFIXES)


def available(openapi: dict) -> list[Endpoint]:
    """The app's API routes a tool may wrap: those of its OpenAPI schema (pages and the MCP endpoint are not in it),
    minus the denied ones."""
    found = []
    for path, operations in (openapi.get("paths") or {}).items():
        if denied(path):
            continue
        for method, operation in operations.items():
            if method.upper() in METHODS:
                summary = operation.get("summary") or operation.get("operationId") or ""
                found.append(Endpoint(method.upper(), path, summary, bool(operation.get("x-read-only"))))
    return sorted(found, key=lambda item: (item.path, METHODS.index(item.method)))


def resolve(openapi: dict, method: str, endpoint: str, param_names: Iterable[str]) -> Endpoint:
    """The app route a tool definition names; its path params must be among the tool's required params."""
    path = local_path(endpoint)
    if denied(path):
        raise CatalogError(f"Không bọc được {path}: MCP, chat, gửi mail, chạy script, OAuth, Telegram và vỏ desktop "
                           "chỉ thao tác trong app.")
    match = next((item for item in available(openapi) if item.method == method and item.path == path), None)
    if match is None:
        raise CatalogError(f"App không có endpoint {method} {path}. Chọn một endpoint trong danh sách của trang MCP.")
    missing = [name for name in match.path_params if name not in set(param_names)]
    if missing:
        raise CatalogError("Đường dẫn cần tham số " + ", ".join(missing) + ": hãy khai báo chúng (bắt buộc) ở đầu vào.")
    return match


def request_for(method: str, path: str, arguments: dict) -> tuple[str, dict, dict | None]:
    """(url path, query, JSON body) of one call: path params fill the path; the others go to the query of a GET or
    DELETE, and to the JSON body of the other methods."""
    used: set[str] = set()

    def fill(match: re.Match) -> str:
        name, converter = match.group(1), match.group(2)
        if name not in arguments:
            raise CatalogError(f"Thiếu tham số đường dẫn «{name}».")
        used.add(name)
        return quote(str(arguments[name]), safe="/" if converter == "path" else "")

    url = _PARAM.sub(fill, path)
    rest = {name: value for name, value in arguments.items() if name not in used}
    if method in ("GET", "DELETE"):
        query = {name: (str(value).lower() if isinstance(value, bool) else str(value)) for name, value in rest.items()}
        return url, query, None
    return url, {}, rest
