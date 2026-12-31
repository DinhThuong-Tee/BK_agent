"""Who may use the running app: its own window and its own MCP server (owner, 2026-12-30; docs/packaging_plan.md, C4). No
browser tab: the owner took out «Mở trên web», the one way there, the same day.

The app listens on this computer without a login, so any program here, or another Windows user of the same computer, could
read the history by asking the port. The desktop shell therefore turns the check on (``guard``) before the server starts.
From then on a request needs one of:

- the cookie of this run. The window gets it by coming in through ``/enter/<key>?to=<path>`` (``window_path``), with a key made
  for the run that never leaves this process and its window;
- the ``X-BK-Agent-Server`` header with the key the app gives only to the MCP server it starts (server_link.KEY). It opens the
  door and nothing more: that the caller is the app's own agent is what ``X-BK-Agent-Key`` says, where it matters;
- an address in ``OPEN``, which shows nothing of the student or has a check of its own.

All of it is in memory. Run with uvicorn alone (development, tests) the check is off. It does not stop a program that runs as
the same Windows user and reads the app's memory or its files; nothing on the user's own account can.
"""
from __future__ import annotations

import hmac
import re
import secrets
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from app.core import address, plain_page
from app.core.desktop_events import safe_page_path

SERVER_HEADER = "X-BK-Agent-Server"  # mcp_servers/core/upstream.py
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
HEADING = "BK-Agent chỉ dùng trong cửa sổ của app"
HOW = "Trình duyệt không vào được trang này. Hãy mở BK-Agent từ biểu tượng ở khay hệ thống, cạnh đồng hồ, hoặc từ menu Start."
CLOSED = "Chỉ cửa sổ BK-Agent dùng được địa chỉ này. Nếu bạn đang ở trong cửa sổ đó, hãy đóng hẳn rồi mở lại BK-Agent."

router = APIRouter()
_working = 0  # requests being answered now (in_flight)
_state: dict[str, str] = {}  # "cookie", "window", "server"; empty while the check is off


def guard(server_key: str) -> None:
    """Turn the check on for this run; what an earlier run gave out is worth nothing."""
    _state.update(cookie=secrets.token_urlsafe(32), window=secrets.token_urlsafe(32), server=server_key)


def unguard() -> None:
    _state.clear()


def in_flight() -> int:
    """Requests being answered now, a streamed answer until its end: a file on its way, a script of a skill, a school page
    read for another agent. The app does not close itself meanwhile (app/core/idle.py)."""
    return _working


def window_path(to: str) -> str:
    """The path that shows ``to`` in the app's window. WebView2 may load it twice while it starts, and may have lost the
    cookie since, so the key is good until the app quits."""
    return f"/enter/{_state['window']}?to={quote(to, safe='')}" if _state else to


def _same(sent: str | None, kept: str | None) -> bool:
    return bool(sent and kept) and hmac.compare_digest(sent.encode(), kept.encode())


def _cookie_name() -> str:
    """Cookies do not tell ports apart: with the port in the name, two copies of the app on one computer (one from the repo,
    one installed) do not put each other's pages out."""
    return f"bk_agent_{address.app_port()}"


def _has_cookie(request: Request) -> bool:
    return _same(request.cookies.get(_cookie_name()), _state.get("cookie"))


@router.get("/enter/{key}", include_in_schema=False)
def enter(request: Request, key: str, to: str = "/") -> Response:
    """Give the window this run's cookie and show ``to``, a page of this app."""
    page = safe_page_path(to) or "/"
    response: Response = RedirectResponse(page, status_code=303)
    if _state and not _has_cookie(request):
        if not _same(key, _state.get("window")):
            return plain_page.answer(HEADING, HOW, 401)
        response.set_cookie(_cookie_name(), _state["cookie"], httponly=True, samesite="strict", path="/")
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
            global _working  # only ever changed on the server's one event loop
            _working += 1
            try:
                await self.app(scope, receive, send)
            finally:
                _working -= 1
            return
        await self.app(scope, receive, send)
