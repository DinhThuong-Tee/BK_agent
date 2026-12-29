"""Requests the local app accepts: only from its own page, opened as 127.0.0.1, localhost or bk-agent.localhost.

There is no login (single local user); app/core/entry.py keeps out programs and tabs that did not come from the app's window.
These checks are what keeps another website open in the same browser from driving the API: no CORS headers are sent, the Origin must be the app's own, and Fetch Metadata must not
say cross-site. Used by every state-changing route.
"""
from __future__ import annotations

from fastapi import HTTPException, Request

from app.core import address

REFUSED = "Chỉ thao tác từ ứng dụng BK-Agent trên máy này."
# Host names the server answers to (TrustedHostMiddleware in app/main.py). The Origin checks below only guard
# writes; without a Host check a DNS-rebinding page (evil.example re-resolved to 127.0.0.1) could read every GET
# (chat history, calendar, mailbox address). "testserver" is Starlette TestClient's default host: a web page
# cannot make the browser send it unless the machine's own DNS resolves that name.
# The name shown in the browser (owner, 2026-12-19): browsers send every *.localhost name to this machine, no DNS or
# hosts file. The desktop shell serves it on port 80 too (desktop/shell.py), so the address has no port.
WEB_HOST = "bk-agent.localhost"
TRUSTED_HOSTS = ("127.0.0.1", "localhost", WEB_HOST, "testserver")


def require_loopback_origin(request: Request) -> None:
    """The app's own page: the very address the request came to, or 127.0.0.1 / localhost on its port; no other site.

    On WEB_HOST only the exact address counts: when another program holds port 80, its page there is not ours."""
    port = request.url.port or address.app_port()
    origin = request.headers.get("origin")
    allowed = {f"http://{request.url.netloc}"}
    if request.url.hostname != WEB_HOST:
        allowed |= {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    if origin and origin not in allowed:
        raise HTTPException(403, REFUSED)
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        raise HTTPException(403, REFUSED)


def require_local_json(request: Request) -> None:
    """``require_loopback_origin`` plus a JSON body (a plain HTML form cannot send one cross-site)."""
    require_loopback_origin(request)
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(415, "Cần yêu cầu JSON từ ứng dụng.")


def require_page_click(request: Request) -> None:
    """``require_local_json`` and an Origin that is there: the app's page clicked it. A program on this machine (an
    MCP client, a script) sends no Origin; used where the student's own click is the point (MCP approvals)."""
    require_local_json(request)
    if not request.headers.get("origin"):
        raise HTTPException(403, "Chỉ duyệt được bằng nút trên trang BK-Agent.")


def web_origin(request: Request) -> str | None:
    """The address to bring the browser back to after OAuth when the page is open on WEB_HOST (port 80, or the app's own
    when 80 was taken); None on any other host."""
    port = request.url.port
    if request.url.hostname != WEB_HOST or port not in (None, address.WEB_PORT, address.app_port()):
        return None
    return f"http://{WEB_HOST}" + (f":{port}" if port == address.app_port() else "")


def require_oauth_start(request: Request) -> None:
    """Where /connect may be called: 127.0.0.1, or WEB_HOST, whose flow goes on through the handoff link."""
    if web_origin(request) is None:
        require_oauth_host(request)


def require_oauth_host(request: Request) -> None:
    """OAuth returns to the redirect URI on 127.0.0.1; a flow started on localhost would lose its state cookie."""
    if request.url.hostname != "127.0.0.1":
        raise HTTPException(409, f"Hãy mở ứng dụng tại http://127.0.0.1:{request.url.port or address.app_port()} rồi kết nối lại; "
                                 "Google/Microsoft chỉ trả về địa chỉ này.")
