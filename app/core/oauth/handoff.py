"""Hand an OAuth flow started in the desktop window over to the system browser.

Google refuses sign-in inside an embedded window (``disallowed_useragent``), so the BK-Agent desktop window opens the
provider's page in the system browser. The flow's state cookie, though, was set in the app window by ``/connect``,
and the provider sends the callback to the system browser, which does not have it. So ``/connect`` also offers a
one-time ``handoff`` link: the system browser opens it, receives the same state cookie and is sent on to the
provider. The callback records its result here and shows a short "go back to the app" page; the app window polls
``/v1/desktop/oauth/<ticket>/result`` and then opens the page the flow came from with the usual ``?google=``/``?mail=``.

A flow started in an ordinary browser on 127.0.0.1 never opens the handoff link and works exactly as before. On
http://bk-agent.localhost (``http_guard.WEB_HOST``) the state cookie would stay on that name, so ``/connect`` sends the
tab itself through the link on 127.0.0.1 (``browser_url``) and ``finish`` sends it back to the page it came from.
Kept in memory, like ``oauth_state.PendingStates``: a restart simply means connecting again.
"""
from __future__ import annotations

import html
import secrets
import threading
import time
from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.http_guard import require_oauth_host

router = APIRouter(prefix="/v1/desktop/oauth", tags=["desktop"])
PREFIX = "/v1/desktop/oauth"
CALLBACK_BASE = "http://127.0.0.1:8000"  # where the registered redirect URIs live, so where the cookie must be set
TTL = 600
LIMIT = 20
RESULTS = ("connected", "denied", "failed")


@dataclass
class Handoff:
    state: str
    cookie: str
    cookie_path: str
    provider_url: str
    query_key: str  # "google" or "mail": the result parameter the return page already understands
    return_to: str  # a fixed page from the connect route's own allowlist, never taken from the browser
    expires: float
    opened: bool = False
    result: str | None = None
    back_to: str | None = None  # http_guard.web_origin: the same tab returns there; None: the window polls the result


lock = threading.Lock()
tickets: dict[str, Handoff] = {}


def _prune(now: float) -> None:
    for key in [key for key, item in tickets.items() if item.expires <= now]:
        tickets.pop(key, None)


def offer(state: str, *, cookie: str, cookie_path: str, provider_url: str, query_key: str, return_to: str,
          back_to: str | None = None, now: float | None = None) -> str:
    """Register a flow that may be finished in the system browser; returns the local handoff path."""
    now = time.monotonic() if now is None else now
    with lock:
        _prune(now)
        if len(tickets) >= LIMIT:
            raise HTTPException(429, "Quá nhiều lượt kết nối. Thử lại sau 10 phút.")
        ticket = secrets.token_urlsafe(32)
        tickets[ticket] = Handoff(state, cookie, cookie_path, provider_url, query_key, return_to, now + TTL,
                                  back_to=back_to)
    return f"{PREFIX}/{ticket}"


def browser_url(path: str) -> str:
    """The handoff link for a tab that is not on 127.0.0.1."""
    return CALLBACK_BASE + path


def finish(state: str, result: str, now: float | None = None) -> HTMLResponse | RedirectResponse | None:
    """Called by an OAuth callback. When the flow went through the system browser, record ``result`` for the app
    window and return the page that browser should show (or the way back to WEB_HOST); otherwise None (the callback redirects as before)."""
    now = time.monotonic() if now is None else now
    with lock:
        _prune(now)
        ticket, item = next(((key, item) for key, item in tickets.items() if item.state == state and item.opened),
                            (None, None))
        if item is None:
            return None
        item.result = result if result in RESULTS else "failed"
        if item.back_to:
            tickets.pop(ticket)  # nobody polls: the tab itself goes back
            return RedirectResponse(f"{item.back_to}{item.return_to}?{item.query_key}={item.result}", status_code=303)
    return done_page(item.result)


def done_page(result: str) -> HTMLResponse:
    text = {
        "connected": "Đã kết nối xong.",
        "denied": "Bạn đã không cấp quyền, nên chưa kết nối.",
        "failed": "Kết nối không thành công. Thử lại từ cửa sổ BK-Agent.",
    }.get(result, "Kết nối không thành công. Thử lại từ cửa sổ BK-Agent.")
    body = (
        "<!doctype html><html lang=\"vi\"><head><meta charset=\"utf-8\"><title>BK-Agent</title>"
        "<style>body{font-family:'Segoe UI',system-ui,sans-serif;background:#faf9f5;color:#1f1e1d;"
        "display:grid;place-items:center;min-height:100vh;margin:0}main{max-width:28rem;padding:1rem;text-align:center}"
        "@media(prefers-color-scheme:dark){body{background:#262624;color:#f5f4ef}}</style></head>"
        f"<body><main><h1>{html.escape(text)}</h1><p>Quay lại cửa sổ BK-Agent. Bạn có thể đóng thẻ này.</p></main></body></html>"
    )
    return HTMLResponse(body, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.get("/{ticket}", dependencies=[Depends(require_oauth_host)])
def open_in_browser(ticket: str) -> RedirectResponse:
    """The system browser's first stop: give it the flow's state cookie, then send it to the provider. Once only."""
    now = time.monotonic()
    with lock:
        _prune(now)
        item = tickets.get(ticket)
        if item is None or item.opened:
            raise HTTPException(400, "Liên kết kết nối đã hết hạn hoặc đã được dùng. Kết nối lại từ cửa sổ BK-Agent.")
        item.opened = True
    response = RedirectResponse(item.provider_url, status_code=303)
    response.set_cookie(item.cookie, item.state, max_age=TTL, httponly=True, samesite="lax", path=item.cookie_path)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/{ticket}/result")
def result(ticket: str) -> dict:
    """Polled by the app window: ``next`` is the page to open once the browser has finished the flow."""
    with lock:
        _prune(time.monotonic())
        item = tickets.get(ticket)
        if item is None:
            raise HTTPException(404, "Lượt kết nối đã hết hạn. Kết nối lại.")
        if item.result is None:
            return {"done": False}
        tickets.pop(ticket, None)
    return {"done": True, "result": item.result, "next": f"{item.return_to}?{item.query_key}={item.result}"}
