"""Explicit, one-way local event publishing through Google OAuth consent.

The OAuth client is the student's own when they added one (``CLIENT_FILE``), else the one that comes with the packaged
app (``SHARED_CLIENT``, type Desktop, put there by scripts/release/build.py; not in git). Google does not treat a Desktop
client's secret as a secret: every flow carries PKCE. Such a client may come back to any port of this computer; a client
of type Web only to the redirect URI registered for it."""
from __future__ import annotations

from contextlib import contextmanager
import hmac
import json
import logging
import threading
import time
from functools import partial
from pathlib import Path
from datetime import datetime
from urllib.parse import quote
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Depends
from fastapi.responses import RedirectResponse, JSONResponse
from pydantic import BaseModel, ConfigDict

from app.core import address, google_data, local_secrets
from app.core.oauth import clients as oauth_clients
from app.core.oauth import handoff as oauth_handoff
from app.core.oauth.state import PendingStates
from app.core.http_guard import require_local_json, require_loopback_origin, require_oauth_start, web_origin
from app.core.clock import LOCAL_TZ, LOCAL_TZ_NAME, LOCAL_UTC_OFFSET
from app.core.paths import HOME, PROGRAM, missing_part

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/google", tags=["google-calendar"])
CLIENT_FILE = HOME / "data" / "google-calendar-client.json"
TOKEN_FILE = HOME / "data" / "google-calendar-token.bin"
SHARED_CLIENT = PROGRAM / "config" / "google-client.json"
CALLBACK = "/v1/google/callback"
SCOPES = ["https://www.googleapis.com/auth/calendar.events.owned"]
EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
lock = threading.RLock()
pending = PendingStates(ttl=600, limit=20)  # state -> (expires, PKCE verifier)
destinations: dict[str, str] = {}


def redirect_uri() -> str:
    return address.app_url() + CALLBACK


def client_file() -> Path | None:
    """The OAuth client in use: the student's own, else the packaged app's; None: Google is not set up."""
    return next((path for path in (CLIENT_FILE, SHARED_CLIENT) if oauth_clients.exists(path)), None)


def new_flow(**kwargs):
    try:
        from google_auth_oauthlib.flow import Flow
    except ImportError:
        raise HTTPException(503, missing_part("phần đăng nhập Google", "Chạy pip install -r requirements.txt."))
    try:
        # The upload from the setup page (encrypted) or a JSON file (app/core/oauth/clients.py).
        config = oauth_clients.load(client_file())
        kind = "web" if "web" in config else "installed"
        client = config[kind]
        # Never accept endpoint URLs from a client file as network destinations.
        safe_config = {kind: {
            "client_id": client["client_id"], "client_secret": client["client_secret"],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(503, "Chưa thiết lập Google Calendar: mở Trình kết nối → Google Calendar và làm theo các "
                                 "bước để chọn tệp JSON của OAuth client.")
    return Flow.from_client_config(safe_config, scopes=SCOPES, redirect_uri=redirect_uri(), **kwargs)


def save_credentials(credentials):
    """DPAPI-encrypted for this Windows user, replaced atomically (app/core/local_secrets.py)."""
    local_secrets.save(TOKEN_FILE, json.loads(credentials.to_json()))


class GoogleUnreachable(HTTPException):
    """Google could not be reached: the connection itself is still fine (plan item K2).

    Raised by ``credentials()`` and by the read phase (``read_calendar``, ``resolve_private_events``) before any
    calendar write, so nothing was written; the calendar task keeps its draft.
    """
    REFRESH = ("Không kết nối được tới Google để làm mới phiên đăng nhập (mất mạng hoặc Google không "
               "phản hồi). Kết nối Google của bạn vẫn còn; hãy kiểm tra mạng rồi thử lại.")
    READ = ("Không đọc được lịch Google (mất mạng hoặc Google tạm thời không phản hồi). "
            "Chưa thay đổi gì trên Google; hãy kiểm tra mạng rồi thử lại.")

    def __init__(self, detail: str = REFRESH) -> None:
        super().__init__(503, detail)


# Total time one publish/delete batch may spend on Google before the rest is left for "tiếp tục".
BATCH_DEADLINE = 60


def network_failure(exc: Exception) -> bool:
    """No answer from Google at all (connection refused/reset, timeout): later calls in a batch would fail too."""
    from requests.exceptions import ConnectionError as RequestsConnectionError, Timeout
    return isinstance(exc, (RequestsConnectionError, Timeout))


def check_read(response) -> None:
    """A read Google could not answer (5xx) means unreachable, not a broken session or an unknown write result."""
    if response.status_code >= 500:
        raise GoogleUnreachable(GoogleUnreachable.READ)
    if response.status_code == 401:
        # Access revoked while the token still looked valid: nothing was written, the chat asks to reconnect (#73).
        raise HTTPException(401, "Phiên Google đã hết hiệu lực. Hãy kết nối lại.")
    response.raise_for_status()


def guarded_get(session, url, **kwargs):
    """GET for the read phase: no answer from Google becomes GoogleUnreachable, so the draft is kept."""
    try:
        return session.get(url, **kwargs)
    except Exception as exc:
        if network_failure(exc):
            raise GoogleUnreachable(GoogleUnreachable.READ) from None
        raise


def credentials():
    from google.oauth2.credentials import Credentials
    from google.auth.exceptions import RefreshError, TransportError
    from google.auth.transport.requests import Request as GoogleRequest
    try:
        info = local_secrets.load(TOKEN_FILE)
        if info is None:
            raise ValueError("No readable Google token")
        # Credentials were obtained solely from Google's token endpoint.
        info["token_uri"] = "https://oauth2.googleapis.com/token"
        result = Credentials.from_authorized_user_info(info, scopes=SCOPES)
        if not result.valid:
            result.refresh(partial(GoogleRequest(), timeout=20))
            save_credentials(result)
        return result
    except TransportError:
        raise GoogleUnreachable() from None  # a network failure is not an expired session
    except RefreshError as exc:
        if "invalid_grant" in str(exc):
            # Revoked or expired for good: forget it so the status no longer says "connected", but remember that it
            # expired so the connections page keeps the row with «Kết nối lại».
            TOKEN_FILE.unlink(missing_ok=True)
            expired_marker().touch()
        raise HTTPException(401, "Chưa kết nối hoặc phiên Google đã hết hiệu lực. Hãy kết nối lại.") from None
    except Exception:
        raise HTTPException(401, "Chưa kết nối hoặc phiên Google đã hết hiệu lực. Hãy kết nối lại.")


def has_session() -> bool:
    """A readable token that can still be refreshed; a revoked one is removed on its first refresh (invalid_grant)."""
    info = local_secrets.load(TOKEN_FILE) if TOKEN_FILE.is_file() else None
    return isinstance(info, dict) and bool(info.get("refresh_token"))


def expired_marker() -> Path:
    """An empty file, no secret: the session died (invalid_grant) and the student has not reconnected or removed it."""
    return TOKEN_FILE.with_name(TOKEN_FILE.stem + ".expired")


@router.get("/status")
def status(check: bool = False):
    """``check=true`` (the connections page) refreshes the session if its access token is old, so a dead session
    shows as expired before a calendar task needs it. A network failure is not an expired session."""
    if check and has_session():
        try:
            credentials()
        except HTTPException:
            pass  # GoogleUnreachable keeps the session; a dead grant left the marker
    connected = has_session()
    return {"configured": client_file() is not None, "connected": connected,
            "expired": not connected and expired_marker().is_file(),
            "calendar": "primary", "direction": "local-to-google", "setup": "/connections/google"}


class ClientUpload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    config: dict


@router.post("/client", dependencies=[Depends(require_local_json)])
def save_client(payload: ClientUpload):
    """The setup page's "Chọn tệp JSON": check the downloaded client file, then store it encrypted."""
    try:
        client = oauth_clients.google_client(payload.config, redirect_uri())
    except oauth_clients.ClientConfigError as error:
        raise HTTPException(400, str(error)) from None
    with lock:
        oauth_clients.save(CLIENT_FILE, client)
    return {"configured": True, "message": "Đã lưu cấu hình Google trên máy (đã mã hóa). Giờ bấm Kết nối ở Trình kết nối."}


class ConnectOptions(BaseModel):
    return_to: Literal["/", "/connections", "/welcome"] = "/"


@router.post("/connect", dependencies=[Depends(require_local_json)])
def connect(request: Request, payload: ConnectOptions):
    require_local_json(request)
    require_oauth_start(request)
    with lock:
        # A single local user; bound pending authorization attempts and their TTL.
        for key in pending.ensure_room():
            destinations.pop(key, None)
        flow = new_flow(autogenerate_code_verifier=True)
        # No include_granted_scopes: Gmail may share this OAuth client, and Google would then return its scopes too,
        # which oauthlib rejects ("Scope has changed") so every connect failed.
        url, state = flow.authorization_url(access_type="offline", prompt="consent")
        pending.add(state, flow.code_verifier)
        destinations[state] = payload.return_to
    # The desktop window opens the provider in the system browser through this one-time link (app/core/oauth/handoff.py).
    handoff = oauth_handoff.offer(state, cookie="google_oauth_state", cookie_path="/v1/google", provider_url=url,
                                  query_key="google", return_to=payload.return_to,
                                  back_to=web_origin(request))
    if web_origin(request):  # this tab goes through 127.0.0.1, where the state cookie belongs, and comes back
        return JSONResponse({"url": oauth_handoff.browser_url(handoff), "handoff": handoff})
    response = JSONResponse({"url": url, "handoff": handoff})
    response.set_cookie("google_oauth_state", state, max_age=600, httponly=True, samesite="lax", path="/v1/google")
    return response


@router.get("/callback")
def callback(request: Request, state: str = "", code: str = "", error: str = ""):
    cookie = request.cookies.get("google_oauth_state", "")
    if not state or not cookie or not hmac.compare_digest(state, cookie):
        raise HTTPException(400, "Phiên OAuth không hợp lệ. Kết nối lại từ ứng dụng local.")
    with lock:
        entry = pending.take(state)
        destination = destinations.pop(state, "/")
    if entry is None:
        raise HTTPException(400, "Phiên kết nối đã hết hạn hoặc đã được sử dụng.")
    result = "denied"
    if not error and code:
        try:
            # The code exchange (up to 20 s) runs without the lock; only the token save takes it.
            flow = new_flow(state=state, code_verifier=entry[0])
            flow.fetch_token(code=code, timeout=20)
            if not flow.credentials.has_scopes(SCOPES):
                raise ValueError("Missing scope")
            with lock:
                save_credentials(flow.credentials)
                expired_marker().unlink(missing_ok=True)
            result = "connected"
        except Exception as exc:
            # Authorization codes, tokens and provider errors stay out of responses; the log gets the error type only.
            logger.warning("google_oauth_callback_failed %s", type(exc).__name__)
            result = "failed"
    response = oauth_handoff.finish(state, result) or RedirectResponse(f"{destination}?google={result}", status_code=303)
    response.delete_cookie("google_oauth_state", path="/v1/google")
    return response


@router.post("/disconnect")
def disconnect(request: Request):
    require_local_json(request)
    with lock:
        TOKEN_FILE.unlink(missing_ok=True)
        expired_marker().unlink(missing_ok=True)
        pending.clear()
        destinations.clear()
    return {"connected": False, "message": "Đã xóa phiên Google trên máy. Lịch đã gửi vẫn còn trên Google Calendar."}


def event_body(event: dict) -> dict:
    body = {
        "summary": event["title"], "location": event["room"], "status": event["status"],
        "description": f"BK-Agent · {event['category']} · {'Dự kiến' if event['status'] == 'tentative' else 'Đã xác nhận'}" + ("\n" + event["notes"] if event.get("notes") else ""),
        "start": {"dateTime": f"{event['day']}T{event['start']}{LOCAL_UTC_OFFSET}", "timeZone": LOCAL_TZ_NAME},
        "end": {"dateTime": f"{event.get('end_day', event['day'])}T{event['end']}{LOCAL_UTC_OFFSET}", "timeZone": LOCAL_TZ_NAME},
        "reminders": {"useDefault": False, "overrides": [{"method": method, "minutes": event["reminder_minutes"]} for method in dict.fromkeys(event.get("reminder_methods", ["popup"]))]},
        "extendedProperties": {"private": {"student_rag_id": event["id"]}},
    }
    if event.get("recurrence"):
        body["recurrence"] = list(event["recurrence"])
        # Single occurrences deleted from a saved series that is mirrored here (excluded_starts, local time).
        skipped = sorted({datetime.fromisoformat(value).astimezone(LOCAL_TZ).strftime("%Y%m%dT%H%M%S")
                          for value in event.get("excluded_starts", [])})
        if skipped:
            body["recurrence"].append(f"EXDATE;TZID={LOCAL_TZ_NAME}:" + ",".join(skipped))
    return body


@contextmanager
def google_session():
    """An authorized session for calendar calls (plan item L4).

    Only the token file is guarded by ``lock``: read and refreshed before the calls, saved after them (the session may
    refresh the token on the way). The calls themselves, 20 s each at most, run without it, so a slow Google no
    longer holds up every other calendar request. The save happens only while the token file is still the one read
    here: a disconnect, or a disconnect and a new sign-in (maybe another account), is never undone by this session.
    """
    from google.auth.transport.requests import AuthorizedSession
    with lock:
        creds = credentials()
        before = token_snapshot()
    with AuthorizedSession(creds) as session:
        yield session
    with lock:
        if before is not None and token_snapshot() == before:
            save_credentials(creds)


def token_snapshot() -> bytes | None:
    try:
        return TOKEN_FILE.read_bytes()
    except OSError:
        return None


def session_revoked(exc: Exception) -> bool:
    """Google refused the session itself (revoked access, 401): every later call in the batch would fail too."""
    from google.auth.exceptions import RefreshError
    response = getattr(exc, "response", None)
    return isinstance(exc, RefreshError) or getattr(response, "status_code", None) == 401


def publish_chat_events(events: list[dict], force: bool = False) -> list[dict]:
    """Per-event results. The first network failure, or the batch deadline, leaves the rest failed and untried.
    A revoked session stops the batch with "unauthorized" (and forgets a token revoked for good), so the chat asks
    to reconnect instead of "tiếp tục" on a session that cannot work (skills review #73).
    A written event's result carries Google's new ``etag``; a ``changed`` one carries ``remote``, the version on
    Google now ({title, start, end}). ``force`` writes over an edit made on Google (the student asked to)."""
    results = []
    deadline = time.monotonic() + BATCH_DEADLINE
    stopped = None
    with google_session() as session:
        for event in events:
            if stopped or time.monotonic() > deadline:
                results.append({"id": event["id"], "title": event["title"], "status": stopped or "failed"})
                continue
            try:
                out = {}
                status = publish_event(session, event, force=force, out=out)
                results.append({"id": event["id"], "title": event["title"], "status": status,
                                "etag": out.get("etag"), "remote": out.get("remote")})
            except Exception as exc:
                if session_revoked(exc):
                    if "invalid_grant" in str(exc):
                        TOKEN_FILE.unlink(missing_ok=True)
                        expired_marker().touch()
                    stopped = "unauthorized"
                elif network_failure(exc):
                    stopped = "failed"
                results.append({"id": event["id"], "title": event["title"], "status": stopped or "failed"})
    return results


def _etag_of(response) -> str | None:
    try:
        payload = response.json()
    except ValueError:
        return None
    etag = payload.get("etag") if isinstance(payload, dict) else None
    return etag if isinstance(etag, str) else None


def remote_summary(remote: dict) -> dict:
    """What the student sees of a Google event: its title and start/end times."""
    google_data.mark()
    return {"title": remote.get("summary", ""), "start": (remote.get("start") or {}).get("dateTime", ""),
            "end": (remote.get("end") or {}).get("dateTime", "")}


def publish_event(session, event: dict, force: bool = False, out: dict | None = None) -> str:
    """Create or update the app's copy of ``event``. ``event["google_etag"]`` is the etag of the app's last write:
    an event whose etag on Google differs was edited there since, and is left as it is ("changed", with the
    Google version in ``out["remote"]``) unless ``force``. The etag of a successful write goes to ``out["etag"]``."""
    out = {} if out is None else out
    # UUID hexadecimal plus the base32hex-safe prefix gives a stable Google ID.
    event_id = "sr" + event["id"].replace("-", "")
    url = f"{EVENTS_URL}/{event_id}"
    existing = session.get(url, timeout=20)
    body = event_body(event)
    if existing.status_code == 404:
        response = session.post(EVENTS_URL, json={"id": event_id, **body}, timeout=20)
        if response.status_code == 409:
            # A concurrent/previous timed-out insert may already have succeeded.
            existing = session.get(url, timeout=20)
        else:
            response.raise_for_status()
            out["etag"] = _etag_of(response)
            return "created"
    existing.raise_for_status()
    remote = existing.json()
    if remote.get("extendedProperties", {}).get("private", {}).get("student_rag_id") != event["id"]:
        raise ValueError("Sự kiện Google không thuộc ứng dụng này.")
    if remote.get("status") == "cancelled":
        raise ValueError("Sự kiện đã bị xóa trên Google; không tự khôi phục.")
    known = event.get("google_etag")
    if not force and known and remote.get("etag") and remote["etag"] != known:
        # Edited on Google since the app last wrote it: the student's change there is not overwritten.
        out["remote"] = remote_summary(remote)
        return "changed"
    headers = {"If-Match": remote["etag"]} if remote.get("etag") else {}
    response = session.patch(url, json=body, headers=headers, timeout=20)
    if response.status_code == 412:
        # Edited on Google between our read and write: never overwrite the student's change (skills review #74).
        out["remote"] = remote_summary(remote)
        return "changed"
    response.raise_for_status()
    out["etag"] = _etag_of(response)
    return "updated"


def read_calendar(start: datetime, end: datetime, query: str = "") -> list[dict]:
    """Read the actual primary calendar, including events created outside this app."""
    params = {"timeMin": start.isoformat(), "timeMax": end.isoformat(),
              "singleEvents": "true", "orderBy": "startTime", "maxResults": 250}
    if query:
        params["q"] = query
    items = []
    with google_session() as session:
        while True:
            response = guarded_get(session, EVENTS_URL, params=params, timeout=20)
            check_read(response)
            page = response.json()
            items.extend(page.get("items", []))
            if not page.get("nextPageToken"):
                break
            if len(items) >= 2000:
                raise HTTPException(422, "Khoảng lịch có quá nhiều sự kiện. Hãy chọn khoảng ngày ngắn hơn.")
            params["pageToken"] = page["nextPageToken"]
    if items:
        google_data.mark()
    return [{"id": event["id"], "title": event.get("summary", "Không có tiêu đề"),
             "start": event.get("start", {}), "end": event.get("end", {}),
             "etag": event.get("etag"), "local_id": event.get("extendedProperties", {}).get("private", {}).get("student_rag_id"),
             # One instance of a recurring series (singleEvents=true): its series and the occurrence it stands for.
             "recurring_event_id": event.get("recurringEventId"),
             "original_start": event.get("originalStartTime", {}).get("dateTime"),
             # An event marked free ("rảnh") or a working-location entry does not block time (conflict check).
             "transparency": event.get("transparency"), "eventType": event.get("eventType")}
            for event in items if event.get("status") != "cancelled"]


def _unchanged_instance(session, url: str, event: dict) -> str | None:
    """The current etag of a series occurrence whose title and times still match the snapshot, else None."""
    current = session.get(url, timeout=20)
    if current.status_code != 200:
        return None
    remote = current.json()
    if remote.get("status") == "cancelled":
        return None
    def when(value):
        return ((value or {}).get("dateTime"), (value or {}).get("date"))
    if (remote.get("summary", "Không có tiêu đề"), when(remote.get("start")), when(remote.get("end"))) != \
            (event.get("title"), when(event.get("start")), when(event.get("end"))):
        return None
    return remote.get("etag") or ""


def remove_calendar_events(events: list[dict]) -> list[dict]:
    """Delete only IDs resolved from the actual calendar by the conversation engine.

    Status per event: ``deleted``; ``changed`` (412: edited on Google since it was read, so retrying the same
    snapshot can never succeed); ``failed`` (worth retrying). The first network failure, or the batch deadline,
    leaves the rest failed and untried.
    """
    if any("start" in event for event in events):  # read from the calendar, maybe in an earlier turn; not a copy of the app's own
        google_data.mark()
    results = []
    deadline = time.monotonic() + BATCH_DEADLINE
    stopped = False
    with google_session() as session:
        for event in events:
            if stopped or time.monotonic() > deadline:
                results.append({"id": event["id"], "title": event["title"], "status": "failed"})
                continue
            try:
                headers = {"If-Match": event["etag"]} if event.get("etag") else {}
                url = f"{EVENTS_URL}/{quote(event['id'], safe='')}"
                response = session.delete(url, headers=headers, timeout=20)
                if response.status_code == 412 and event.get("recurring_event_id"):
                    # Deleting one occurrence adds an exception to its series, which gives every other occurrence
                    # a new etag. Retry once with the fresh etag only if what the student saw is unchanged.
                    fresh = _unchanged_instance(session, url, event)
                    if fresh is not None:
                        response = session.delete(url, headers={"If-Match": fresh} if fresh else {}, timeout=20)
                if response.status_code == 412:
                    results.append({"id": event["id"], "title": event["title"], "status": "changed"})
                    continue
                if response.status_code not in (404, 410):
                    response.raise_for_status()
                results.append({"id": event["id"], "title": event["title"], "status": "deleted"})
            except Exception as exc:
                stopped = network_failure(exc)
                results.append({"id": event["id"], "title": event["title"], "status": "failed"})
    return results


def resolve_private_events(events: list[dict]) -> list[dict]:
    """Resolve app-owned calendar records for verified class cancellations."""
    resolved = []
    with google_session() as session:
        for event in events:
            remote_id = "sr" + event["id"].replace("-", "")
            response = guarded_get(session, f"{EVENTS_URL}/{quote(remote_id, safe='')}", timeout=20)
            if response.status_code in (404, 410):
                resolved.append({"id": remote_id, "title": event["title"]})
                continue
            check_read(response)
            remote = response.json()
            if remote.get("extendedProperties", {}).get("private", {}).get("student_rag_id") != event["id"]:
                raise HTTPException(409, "Lịch tương ứng không có dấu xác nhận thuộc BK-Agent; chưa xóa.")
            resolved.append({"id": remote_id, "title": event["title"], "etag": remote.get("etag")})
    return resolved
