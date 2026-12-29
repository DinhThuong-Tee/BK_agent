"""Who may use the running app: its own window, a browser tab opened from it, and its own MCP server (owner, 2026-12-30;
docs/packaging_plan.md, C4).

The app listens on this computer without a login, so any program here, or another Windows user of the same computer, could
read the history by asking the port. The desktop shell therefore turns the check on (``guard``) before the server starts.
From then on a request needs one of:

- the cookie of this run. A page gets it by coming in through ``/enter/<key>?to=<path>``. The window has a key for the whole
  run (``window_path``); «Mở trên web» makes one that works once, for ``TTL`` seconds (``browser_path``), because the address
  of a browser tab stays in its history;
- the ``X-BK-Agent-Server`` header with the key the app gives only to the MCP server it starts (server_link.KEY). It opens the
  door and nothing more: that the caller is the app's own agent is what ``X-BK-Agent-Key`` says, where it matters;
- an address in ``OPEN``, which shows nothing of the student or has a check of its own.

All of it is in memory: when the app opens again the old tabs are out, and the student opens them again from the window.
Run with uvicorn alone (development, tests) the check is off. It does not stop a program that runs as the same Windows user
and reads the app's memory or its files; nothing on the user's own account can.
"""
from __future__ import annotations

import hmac
import re
import secrets
import threading
import time
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from app.core import address, plain_page
from app.core.desktop_events import safe_page_path

SERVER_HEADER = "X-BK-Agent-Server"  # mcp_servers/core/upstream.py
TTL = 120.0  # a browser that was closed needs a while to come up
OPEN = tuple((methods, re.compile(path)) for methods, path in (
    ({"GET"}, r"/enter/[^/]+"),
    ({"GET"}, r"/health"),
    ({"GET"}, r"/assets/.+"),
    # Google and the mail providers send the system browser back here; the flow's own state cookie is checked there, and the
    # handoff link that sets it works once (app/core/oauth/handoff.py).
    ({"GET"}, r"/v1/google/callback"),
    ({"GET"}, r"/v1/student-requests/mail/[^/]+/callback"),
    ({"GET"}, r"/v1/desktop/oauth/[^/]+"),
    # For agents outside the app: the student's own MCP servers, each closed until «Cho agent ngoài gọi» (mcp/protocol.py),
    # and the picture of a route, which such an agent gets by its address.
    ({"GET", "POST", "DELETE"}, r"/mcp/[^/]+"),
    ({"GET"}, r"/v1/wayfinding/image/[^/]+"),
))
HEADING = "Hãy mở trang này từ BK-Agent"
HOW = ("Trang này chỉ vào được từ cửa sổ BK-Agent. Mở BK-Agent (biểu tượng ở khay hệ thống, cạnh đồng hồ), "
       "rồi bấm «Mở trên web» ở góc trên bên phải.")
CLOSED = "Trang này không còn nối với BK-Agent. Mở cửa sổ BK-Agent rồi bấm «Mở trên web» để vào lại."

router = APIRouter()
_lock = threading.Lock()
_state: dict[str, str] = {}  # "cookie", "window", "server"; empty while the check is off
_tickets: dict[str, float] = {}  # one-time key: when it ends


def guard(server_key: str) -> None:
    """Turn the check on for this run; what an earlier run gave out is worth nothing."""
    with _lock:
        _tickets.clear()
        _state.update(cookie=secrets.token_urlsafe(32), window=secrets.token_urlsafe(32), server=server_key)


def unguard() -> None:
    with _lock:
        _tickets.clear()
        _state.clear()


def window_path(to: str) -> str:
    """The path that shows ``to`` in the app's window. WebView2 may load it twice while it starts, and may have lost the
    cookie since, so this key is good until the app quits; it never leaves this process and its window."""
    return _enter(_state["window"], to) if _state else to


def browser_path(to: str) -> str:
    """The path that shows ``to`` in the system browser: works once, soon."""
    if not _state:
        return to
    now = time.monotonic()
    key = secrets.token_urlsafe(32)
    with _lock:
        for old in [old for old, ends in _tickets.items() if ends <= now]:
            del _tickets[old]
        _tickets[key] = now + TTL
    return _enter(key, to)


def _enter(key: str, to: str) -> str:
    return f"/enter/{key}?to={quote(to, safe='')}"


def _same(sent: str | None, kept: str | None) -> bool:
    return bool(sent and kept) and hmac.compare_digest(sent.encode(), kept.encode())


def _cookie_name() -> str:
    """Cookies do not tell ports apart: with the port in the name, two copies of the app on one computer (one from the repo,
    one installed) do not put each other's pages out."""
    return f"bk_agent_{address.app_port()}"


def _has_cookie(request: Request) -> bool:
    return _same(request.cookies.get(_cookie_name()), _state.get("cookie"))


def _takes(key: str) -> bool:
    if _same(key, _state.get("window")):
        return True
    with _lock:
        return _tickets.pop(key, 0.0) > time.monotonic()


@router.get("/enter/{key}", include_in_schema=False)
def enter(request: Request, key: str, to: str = "/") -> Response:
    """Give the browser this run's cookie and show ``to``, a page of this app. A tab that is in already (the address loaded
    again from its history) just goes on."""
    page = safe_page_path(to) or "/"
    response: Response = RedirectResponse(page, status_code=303)
    if _state and not _has_cookie(request):
        if not _takes(key):
            return plain_page.answer(HEADING, HOW, 401)
        # Lax, not Strict: Google sends the tab back to this app from its own site.
        response.set_cookie(_cookie_name(), _state["cookie"], httponly=True, samesite="lax", path="/")
    response.headers.update(plain_page.PRIVATE)
    return response


def _allowed(request: Request) -> bool:
    if not _state or any(request.method in methods and path.fullmatch(request.scope["path"]) for methods, path in OPEN):
        return True
    return _has_cookie(request) or _same(request.headers.get(SERVER_HEADER), _state.get("server"))


class Door:
    """The ASGI middleware (app/main.py). A plain class, not Starlette's BaseHTTPMiddleware, so a streamed answer stays one."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http":
            request = Request(scope)
            if not _allowed(request):
                wants_page = request.method == "GET" and "text/html" in request.headers.get("accept", "")
                refusal = plain_page.answer(HEADING, HOW, 401) if wants_page else JSONResponse(
                    {"detail": CLOSED}, status_code=401, headers=plain_page.PRIVATE)
                await refusal(scope, receive, send)
                return
        await self.app(scope, receive, send)
