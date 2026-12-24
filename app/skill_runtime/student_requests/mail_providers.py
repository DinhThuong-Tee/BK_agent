"""The student's own mailbox: OAuth (authorization code + PKCE) and sending, for Gmail only (owner, 2026-12-07:
Outlook removed).

Only the send permission is requested (Gmail `gmail.send`), plus `openid email` to show which account is connected. Nothing here reads a mailbox. Endpoint URLs are fixed in code and never taken
from the client files; tokens are stored encrypted (app/core/local_secrets.py) and never returned to callers
outside this module. The confirmation step lives in mail_send.py; this module only does what it is told.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import threading
import time
import unicodedata
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path
from urllib.parse import urlencode

from app.core import local_secrets
from app.core.oauth import clients as oauth_clients
from app.core.settings import ROOT

REDIRECT_BASE = "http://127.0.0.1:8000/v1/student-requests/mail"
TIMEOUT = 30


def _requests():
    """The ``requests`` module, imported on first use: ~0.07 s (with urllib3) off the desktop app's start (goal 18)."""
    import requests
    return requests


class _LazyRequests:
    """Stands for the ``requests`` module until a request is made."""

    def __getattr__(self, name: str):
        return getattr(_requests(), name)


http = _LazyRequests()  # replaced by a fake in tests; nothing in the test suite reaches the network
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
token_lock = threading.Lock()  # a disconnect and a token refresh never interleave (review F051)
generation: dict[str, int] = {}  # provider id -> number of disconnects; a refresh that lost the race is not saved


class ProviderError(Exception):
    """A message that is safe to show: no token, code or provider response body inside."""

    def __init__(self, message: str, *, reconnect: bool = False, uncertain: bool = False):
        super().__init__(message)
        self.reconnect = reconnect
        self.uncertain = uncertain  # the request may have reached the provider: the mail may have been sent


@dataclass(frozen=True)
class Attachment:
    name: str
    content_type: str
    data: bytes


@dataclass(frozen=True)
class Outgoing:
    sender: str
    to: str
    subject: str
    body: str
    attachments: tuple[Attachment, ...] = ()


def one_line(value: str) -> str:
    """A header value on one line: line/paragraph separators and control characters become spaces (review F049)."""
    return " ".join("".join(" " if unicodedata.category(char) in ("Zl", "Zp", "Cc") else char for char in value).split())


def mime_message(mail: Outgoing) -> EmailMessage:
    message = EmailMessage()
    message["From"] = one_line(mail.sender)
    message["To"] = one_line(mail.to)
    message["Subject"] = one_line(mail.subject)
    message["Date"] = formatdate(localtime=True)
    message.set_content(mail.body, charset="utf-8")
    for item in mail.attachments:
        main, sub = item.content_type.split("/", 1)
        message.add_attachment(item.data, maintype=main, subtype=sub, filename=item.name)
    return message


def gmail_payload(mail: Outgoing) -> dict:
    return {"raw": base64.urlsafe_b64encode(mime_message(mail).as_bytes()).decode("ascii")}


def _claims(id_token: str) -> dict:
    # The id_token comes straight from the provider's token endpoint over TLS (OpenID Connect Core 3.1.3.7
    # allows skipping the signature check then); it is only used to display the connected address.
    try:
        payload = id_token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError, AttributeError):
        return {}


class Provider:
    id = ""
    label = ""
    send_scope = ""

    @property
    def client_file(self) -> Path:
        return ROOT / "data" / f"student-mail-{self.id}-client.json"

    @property
    def token_file(self) -> Path:
        return ROOT / "data" / f"student-mail-{self.id}-token.bin"

    @property
    def expired_marker(self) -> Path:
        """An empty file, no secret: the session died and the student has not reconnected or removed it."""
        return self.token_file.with_name(self.token_file.stem + ".expired")

    @property
    def redirect_uri(self) -> str:
        return f"{REDIRECT_BASE}/{self.id}/callback"

    def configured(self) -> bool:
        try:
            self.client()
            return True
        except ProviderError:
            return False

    def client(self) -> dict:
        raise NotImplementedError

    def checked_client(self, config: object) -> dict:
        """An upload from the connections page, checked and reduced to what ``client`` reads (app/core/oauth/clients.py)."""
        raise NotImplementedError

    def _saved(self) -> dict:
        config = oauth_clients.load(self.client_file)
        if config is None:
            raise ValueError("missing")
        return config

    def scopes(self) -> list[str]:
        raise NotImplementedError

    def authorize_endpoint(self, client: dict) -> str:
        raise NotImplementedError

    def token_endpoint(self, client: dict) -> str:
        raise NotImplementedError

    def extra_authorize(self) -> dict:
        return {}

    def account(self, token: dict) -> str:
        claims = _claims(token.get("id_token", ""))
        for key in ("email", "preferred_username", "upn"):
            value = str(claims.get(key) or "").strip().lower()
            if _EMAIL.match(value):
                return value
        return ""

    def send_request(self, mail: Outgoing) -> tuple[str, dict, int]:
        raise NotImplementedError


class Gmail(Provider):
    id, label, send_scope = "gmail", "Gmail", "https://www.googleapis.com/auth/gmail.send"

    def client(self) -> dict:
        try:
            config = self._saved()
            client = config.get("web") or config["installed"]
            return {"client_id": str(client["client_id"]), "client_secret": str(client["client_secret"])}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise ProviderError("Chưa thiết lập Gmail. Mở Trình kết nối, bấm Kết nối ở Gmail để thêm tệp OAuth client.")

    def checked_client(self, config: object) -> dict:
        return oauth_clients.google_client(config, self.redirect_uri, allow_installed=True)

    def scopes(self) -> list[str]:
        return ["openid", "email", self.send_scope]

    def authorize_endpoint(self, client: dict) -> str:
        return "https://accounts.google.com/o/oauth2/v2/auth"

    def token_endpoint(self, client: dict) -> str:
        return "https://oauth2.googleapis.com/token"

    def extra_authorize(self) -> dict:
        return {"access_type": "offline", "prompt": "consent"}

    def send_request(self, mail: Outgoing) -> tuple[str, dict, int]:
        return "https://gmail.googleapis.com/gmail/v1/users/me/messages/send", gmail_payload(mail), 200


PROVIDERS: dict[str, Provider] = {provider.id: provider for provider in (Gmail(),)}


def get(provider_id: str) -> Provider:
    provider = PROVIDERS.get(provider_id)
    if provider is None:
        raise ProviderError("Không hỗ trợ dịch vụ email này.")
    return provider


def begin(provider: Provider) -> tuple[str, str, str]:
    """(authorization URL, state, PKCE verifier). The caller keeps state and verifier server side."""
    client = provider.client()
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")
    query = {"client_id": client["client_id"], "response_type": "code", "redirect_uri": provider.redirect_uri,
             "scope": " ".join(provider.scopes()), "state": state, "code_challenge": challenge,
             "code_challenge_method": "S256", **provider.extra_authorize()}
    return f"{provider.authorize_endpoint(client)}?{urlencode(query)}", state, verifier


def _token(provider: Provider, client: dict, form: dict) -> dict:
    try:
        response = http.post(provider.token_endpoint(client), data={"client_id": client["client_id"],
                             "client_secret": client["client_secret"], **form}, timeout=TIMEOUT)
    except _requests().RequestException:
        raise ProviderError(f"Không kết nối được tới {provider.label}.")
    if response.status_code == 429 or response.status_code >= 500:
        # A passing outage at the token endpoint: the stored session is still good (review F014).
        raise ProviderError(f"{provider.label} đang tạm thời không cấp phiên đăng nhập (mã {response.status_code}); "
                            "thư chưa được gửi. Hãy thử lại sau ít phút.")
    if response.status_code != 200:
        try:
            reason = str((response.json() or {}).get("error", ""))
        except (ValueError, AttributeError):
            reason = ""
        # Only a dead grant (revoked, expired, already used) means the student has to connect again.
        raise ProviderError(f"{provider.label} từ chối cấp quyền.", reconnect=reason == "invalid_grant")
    try:
        return response.json()
    except ValueError:
        raise ProviderError(f"{provider.label} trả về dữ liệu không hợp lệ.")


def finish(provider: Provider, code: str, verifier: str) -> str:
    """Exchange the code, require the send permission, store the token; returns the connected address."""
    client = provider.client()
    token = _token(provider, client, {"grant_type": "authorization_code", "code": code,
                                      "redirect_uri": provider.redirect_uri, "code_verifier": verifier,
                                      "scope": " ".join(provider.scopes())})
    granted = str(token.get("scope", "")).lower().split()
    if provider.send_scope.lower() not in granted and provider.send_scope.rsplit("/", 1)[-1].lower() not in granted:
        raise ProviderError(f"Chưa được cấp quyền gửi thư qua {provider.label}.")
    if not token.get("refresh_token") or not token.get("access_token"):
        raise ProviderError(f"{provider.label} không cấp phiên dùng lâu dài.")
    account = provider.account(token)
    local_secrets.save(provider.token_file, {
        "refresh_token": token["refresh_token"], "access_token": token["access_token"],
        "expires_at": time.time() + int(token.get("expires_in", 0)) - 60, "account": account})
    provider.expired_marker.unlink(missing_ok=True)
    return account


def status(provider: Provider) -> dict:
    stored = local_secrets.load(provider.token_file) if provider.token_file.is_file() else None
    connected = bool(stored and stored.get("refresh_token"))
    return {"id": provider.id, "label": provider.label, "configured": provider.configured(),
            "connected": connected, "expired": not connected and provider.expired_marker.is_file(),
            "account": (stored or {}).get("account", "") if connected else ""}


def check_session(provider: Provider) -> None:
    """The connections page's check: refresh an old access token now, so a dead session shows as expired.
    Sends nothing; an outage (ProviderError without reconnect) keeps the session."""
    try:
        _access_token(provider)
    except ProviderError:
        pass


def disconnect(provider: Provider) -> None:
    with token_lock:
        generation[provider.id] = generation.get(provider.id, 0) + 1
        provider.token_file.unlink(missing_ok=True)
        provider.expired_marker.unlink(missing_ok=True)


def _access_token(provider: Provider) -> tuple[str, str]:
    started = generation.get(provider.id, 0)
    stored = local_secrets.load(provider.token_file) if provider.token_file.is_file() else None
    if not stored or not stored.get("refresh_token"):
        raise ProviderError(f"Chưa kết nối {provider.label}.", reconnect=True)
    if stored.get("access_token") and stored.get("expires_at", 0) > time.time():
        return stored["access_token"], stored.get("account", "")
    try:
        token = _token(provider, provider.client(), {"grant_type": "refresh_token", "refresh_token": stored["refresh_token"]})
    except ProviderError as error:
        if error.reconnect:
            with token_lock:  # revoked or expired: forget it rather than retry with a dead token
                if generation.get(provider.id, 0) == started:
                    generation[provider.id] = started + 1
                    provider.token_file.unlink(missing_ok=True)
                    provider.expired_marker.touch()
            raise ProviderError(f"Phiên {provider.label} đã hết hiệu lực. Hãy kết nối lại.", reconnect=True)
        raise
    if not isinstance(token, dict) or not token.get("access_token"):
        raise ProviderError(f"{provider.label} trả về phản hồi đăng nhập không hợp lệ; thư chưa được gửi. Hãy thử lại.")
    stored.update(access_token=token["access_token"], expires_at=time.time() + int(token.get("expires_in", 0)) - 60)
    if token.get("refresh_token"):
        stored["refresh_token"] = token["refresh_token"]  # a provider may rotate refresh tokens
    with token_lock:
        if generation.get(provider.id, 0) != started:  # disconnected while refreshing: do not bring the file back
            raise ProviderError(f"Đã ngắt kết nối {provider.label}; thư chưa được gửi.", reconnect=True)
        local_secrets.save(provider.token_file, stored)
    return stored["access_token"], stored.get("account", "")


def _never_connected(error: BaseException) -> bool:
    """True when no connection was opened (DNS failure, refused, unreachable): nothing reached the provider."""
    from urllib3.exceptions import NewConnectionError

    seen: list[BaseException] = []
    pending: list[object] = [error]
    while pending and len(seen) < 20:
        item = pending.pop()
        if not isinstance(item, BaseException) or any(item is known for known in seen):
            continue
        if isinstance(item, NewConnectionError):  # includes urllib3's NameResolutionError
            return True
        seen.append(item)
        pending += [*item.args, getattr(item, "reason", None), item.__cause__, item.__context__]
    return False


def send(provider: Provider, mail: Outgoing) -> None:
    """Send exactly `mail`. Raises ProviderError; `uncertain` means it may have been sent anyway."""
    # Phase 1, before anything goes on the wire: every failure here means the mail certainly was not sent (F094).
    try:
        access_token, _ = _access_token(provider)
        url, payload, expected = provider.send_request(mail)
    except ProviderError as error:
        if error.uncertain:
            raise ProviderError(str(error), reconnect=error.reconnect) from None
        raise
    except Exception:  # noqa: BLE001 - token store, DPAPI, odd expires_in, building the message
        raise ProviderError(f"Không chuẩn bị được thư để gửi qua {provider.label}; thư chưa được gửi. "
                            "Hãy thử lại.") from None
    # Phase 2: the request itself.
    try:
        response = http.post(url, json=payload, headers={"Authorization": f"Bearer {access_token}"}, timeout=TIMEOUT)
    except _requests().ConnectTimeout:
        raise ProviderError(f"Không kết nối được tới {provider.label}; thư chưa được gửi.")
    except _requests().RequestException as error:
        if _never_connected(error):  # offline, DNS failure, connection refused (F015)
            raise ProviderError(f"Không kết nối được tới {provider.label}; thư chưa được gửi. Kiểm tra mạng rồi thử lại.")
        raise ProviderError(f"Mất kết nối khi đang gửi qua {provider.label}. Thư có thể đã được gửi: kiểm tra "
                            "mục Thư đã gửi trước khi gửi lại.", uncertain=True)
    status_code = response.status_code
    if status_code == expected:
        return
    if status_code == 401:
        raise ProviderError(f"{provider.label} không nhận phiên đăng nhập hiện tại; thư chưa được gửi. "
                            "Hãy ngắt kết nối rồi kết nối lại.", reconnect=True)
    if status_code == 429:
        raise ProviderError(f"{provider.label} đang giới hạn số thư gửi (mã 429); thư chưa được gửi. Hãy thử lại sau.")
    if status_code == 403:
        raise ProviderError(f"{provider.label} không cho phép tài khoản này gửi thư lúc này (mã 403), có thể do quyền "
                            "hoặc hạn mức của tài khoản; thư chưa được gửi.")
    if 400 <= status_code < 500:
        raise ProviderError(f"{provider.label} từ chối gửi thư (mã {status_code}); thư chưa được gửi.")
    # 5xx, or an unexpected 2xx/3xx: the provider may have accepted it (F113).
    raise ProviderError(f"{provider.label} trả về mã {status_code}. Thư có thể đã được gửi: kiểm tra "
                        "mục Thư đã gửi trước khi gửi lại.", uncertain=True)
