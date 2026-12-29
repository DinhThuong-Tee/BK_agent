"""Two-step sending of a student's email: prepare a plan, the student confirms it on the card, then it is sent.

Design (ideas taken from OpenClaw, MIT; no code copied except where a comment says so):
- the capability exists only when it is fully configured: flag on, provider client file, connected account
  (like skill `requires` in src/skills/loading/config.ts);
- what the student approves is bound: the plan (recipient, subject, body, attachments) is fixed at prepare time,
  confirmed by id + nonce only, used once, and expires (docs/tools/exec-approvals.md: the stored systemRunPlan,
  "Allow Once"); later edits cannot change what is sent;
- recipients must match an allowlist built from the verified procedures table, with exact "@domain" entries
  (extensions/imap/src/sender-gate.ts `matchesImapSender`, here applied to recipients);
- a free message (the student's own email, drafted with the assistant on the card of `compose_message`, plan 5h)
  is the one exception: its recipient, subject and body are what the card shows when the student presses «Xem
  trước», one address of any domain (`message_rules.py`; owner, 2026-12-04), with no attachments; it is bound,
  confirmed and rate-limited exactly like a template mail;
- outside content (corpus text, chat messages, model output) never chooses a recipient or triggers a send
  (docs/automation/cron-jobs/gmail.md: treat external content as untrusted data, separate permissions).

There is deliberately no other entry point: no agent tool, chat command or model call imports this module
(tests/student_requests/test_student_mail_send.py checks that). Plans, rate counters and attachments live only in RAM. The only thing
written to disk is the duplicate guard: (sha256 digest, UTC send time) of mails that were sent or may have been sent,
kept 24 hours in SENT_FILE, so a restart does not let the same mail go out twice (review F096). It never holds the
recipient, subject, body or attachments.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import logging
import math
import os
import re
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Literal
from pathlib import Path, PurePath
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from app.core.clock import now_local
from app.core.files import put_in_place
from app.core.oauth import clients as oauth_clients
from app.core.oauth import handoff as oauth_handoff
from app.core.oauth.state import PendingStates
from app.core.http_guard import require_local_json, require_oauth_start, web_origin
from app.core.paths import HOME
from app.core.settings import settings
from app.skill_runtime.student_requests import mail_providers, message_rules, procedures
from app.skill_runtime.student_requests.mail_providers import Attachment, Outgoing, ProviderError

router = APIRouter(prefix="/mail", tags=["student mail"])

PLAN_TTL = 600
MAX_PLANS = 10
MAX_FILES = 3
MAX_TOTAL_BYTES = 2_500_000  # kept small: the whole message is sent base64 encoded in one request
TYPES = {"image/jpeg": (".jpg", ".jpeg"), "image/png": (".png",), "application/pdf": (".pdf",)}
MAGIC = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG\r\n\x1a\n", "application/pdf": b"%PDF-"}
RATE_LIMITS = ((600, 3), (86_400, 10))  # (window seconds, max sends)
DUPLICATE_WINDOW = 86_400
SCHOOL_DOMAIN = "hust.edu.vn"
STATE_COOKIE = "student_mail_state"
COOKIE_PATH = "/v1/student-requests/mail"
# Duplicate guard on disk: {"version": 1, "sent": {sha256 hex digest: UTC unix time}}. Nothing else is stored.
SENT_FILE = HOME / "data" / "student-mail-sent.json"
DIGEST_PATTERN = re.compile(r"[0-9a-f]{64}")

lock = threading.Lock()
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Plan:
    id: str
    nonce: str
    provider: str
    mail: Outgoing
    digest: str
    expires: float
    free: bool = False  # a free message (plan 5h): its recipient is checked against the school, not the table


plans: dict[str, Plan] = {}
sent_times: deque[float] = deque()
sent_digests: dict[str, float] = {}  # digest -> wall-clock UTC time (time.time()), mirrored in SENT_FILE
sent_loaded_from: Path | None = None  # which SENT_FILE sent_digests was loaded from; None means not loaded yet
oauth_pending = PendingStates(ttl=600, limit=20)  # state -> (expires, provider id, PKCE verifier, return page)


def enabled() -> bool:
    return bool(getattr(settings, "student_mail_send_enabled", False))


def require_enabled() -> None:
    if not enabled():
        raise HTTPException(403, "Tính năng gửi email đang tắt. Hãy dùng nút mở ứng dụng email.")


def school_account(address: str) -> bool:
    domain = address.rsplit("@", 1)[-1].lower() if "@" in address else ""
    return domain == SCHOOL_DOMAIN or domain.endswith("." + SCHOOL_DOMAIN)


def matches_recipient(address: str, entries: list[str]) -> bool:
    # Adapted from OpenClaw extensions/imap/src/sender-gate.ts `matchesImapSender` (MIT License): "@domain" entries
    # match that exact domain (not its subdomains), other entries match the whole address. Differences: applied to
    # recipients, one "@" required, and the local part is compared case-insensitively like Exchange and Gmail do.
    if address.count("@") != 1:
        return False
    at = address.rfind("@")
    if at < 1:
        return False
    local, domain = address[:at].lower(), address[at + 1:].lower()
    for entry in entries:
        entry = entry.strip().lower()
        if entry.startswith("@"):
            if entry[1:] == domain:
                return True
            continue
        entry_at = entry.rfind("@")
        if entry_at > 0 and entry[:entry_at] == local and entry[entry_at + 1:] == domain:
            return True
    return False


def recipient_allowlist() -> list[str]:
    """Every address in the verified procedures table, and nothing else.

    The recipient always comes from the template's row of that table, so extra domains (the former
    STUDENT_MAIL_ALLOWED_DOMAINS) could never add a recipient, only widen the check (review F114); it is ignored.
    """
    try:
        table = procedures.load_table()
    except procedures.ProcedureDataError:
        return []
    return [address for row in table.procedures for address in row.emails]


def _provider(provider_id: str) -> mail_providers.Provider:
    try:
        return mail_providers.get(provider_id)
    except ProviderError as error:
        raise HTTPException(404, str(error))


@router.get("/status")
def mail_status(check: bool = False) -> dict:
    """``check=true`` (the connections page) refreshes an old session first, so a dead one shows as expired."""
    if not enabled():
        return {"enabled": False, "available": False, "providers": []}
    providers = []
    for provider in mail_providers.PROVIDERS.values():
        if check:
            mail_providers.check_session(provider)
        state = mail_providers.status(provider)
        providers.append({**state, "school_account": school_account(state["account"])})
    return {"enabled": True, "available": any(item["connected"] for item in providers), "providers": providers,
            "limits": {"max_files": MAX_FILES, "max_total_bytes": MAX_TOTAL_BYTES, "types": sorted(TYPES)}}


class ClientUpload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    config: dict


@router.post("/{provider_id}/client", dependencies=[Depends(require_local_json)])
def save_client(provider_id: str, payload: ClientUpload) -> dict:
    """Set up Gmail (the client JSON file) from the connections page, encrypted.
    Allowed while sending is off, like disconnect: it only stores the student's own OAuth app settings."""
    provider = _provider(provider_id)
    try:
        client = provider.checked_client(payload.config)
    except oauth_clients.ClientConfigError as error:
        raise HTTPException(400, str(error)) from None
    with lock:
        oauth_clients.save(provider.client_file, client)
    return {"configured": True, "message": f"Đã lưu cấu hình {provider.label} trên máy (đã mã hóa). Giờ bấm Kết nối."}


class ConnectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # The page that started the flow gets the result back (review F078); a fixed list, never an open redirect.
    return_to: Literal["/", "/connections"] = "/"


@router.post("/{provider_id}/connect", dependencies=[Depends(require_local_json)])
def connect(provider_id: str, request: Request, payload: ConnectRequest | None = None) -> JSONResponse:
    require_enabled()
    require_oauth_start(request)
    provider = _provider(provider_id)
    try:
        url, state, verifier = mail_providers.begin(provider)
    except ProviderError as error:
        raise HTTPException(503, str(error))
    return_to = (payload or ConnectRequest()).return_to
    with lock:
        oauth_pending.add(state, provider.id, verifier, return_to)
    # The desktop window opens the provider in the system browser through this one-time link (app/core/oauth/handoff.py).
    handoff = oauth_handoff.offer(state, cookie=STATE_COOKIE, cookie_path=COOKIE_PATH, provider_url=url,
                                  query_key="mail", return_to=return_to,
                                  back_to=web_origin(request))
    if web_origin(request):  # this tab goes through 127.0.0.1, where the state cookie belongs, and comes back
        return JSONResponse({"url": oauth_handoff.browser_url(handoff), "handoff": handoff})
    response = JSONResponse({"url": url, "handoff": handoff})
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax", path=COOKIE_PATH)
    return response


@router.get("/{provider_id}/callback")
def callback(request: Request, provider_id: str, state: str = "", code: str = "", error: str = "") -> RedirectResponse:
    cookie = request.cookies.get(STATE_COOKIE, "")
    if not state or not cookie or not hmac.compare_digest(state, cookie):
        raise HTTPException(400, "Phiên kết nối không hợp lệ. Kết nối lại từ ứng dụng.")
    with lock:
        entry = oauth_pending.take(state)
    if entry is None or entry[0] != provider_id:
        raise HTTPException(400, "Phiên kết nối đã hết hạn hoặc đã được sử dụng.")
    result = "denied"
    if not error and code:
        try:
            if not enabled():
                raise ProviderError("disabled")
            mail_providers.finish(_provider(provider_id), code, entry[1])
            result = "connected"
        except (ProviderError, HTTPException):
            result = "failed"  # codes, tokens and provider errors stay out of the redirect
        except Exception as unexpected:  # noqa: BLE001 - a bad token reply or a failed save: "failed", not a 500
            # (skills review 2026-12-08): the desktop handoff still finishes. Only the type is logged, never the text.
            logger.warning("student_mail_oauth_finish_failed provider=%s error=%s", provider_id, type(unexpected).__name__)
            result = "failed"
    destination = entry[2] if len(entry) > 2 else "/"
    response = oauth_handoff.finish(state, result) or RedirectResponse(f"{destination}?mail={result}", status_code=303)
    response.delete_cookie(STATE_COOKIE, path=COOKIE_PATH)
    return response


@router.post("/{provider_id}/disconnect", dependencies=[Depends(require_local_json)])
def disconnect(provider_id: str) -> dict:
    # Allowed even when the feature is off, so a student can always remove the stored session.
    provider = _provider(provider_id)
    mail_providers.disconnect(provider)
    return {"connected": False, "message": f"Đã xóa phiên {provider.label} trên máy này. Thư đã gửi không bị ảnh hưởng."}


class AttachmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    content_type: str = Field(min_length=1, max_length=40)
    data: str = Field(min_length=1, max_length=(MAX_TOTAL_BYTES * 4) // 3 + 8)


class PrepareRequest(BaseModel):
    # No "to", "subject" or "body": the server rebuilds them from the template and the procedures table.
    model_config = ConfigDict(extra="forbid")
    template_id: str = Field(min_length=1, max_length=40)
    fields: dict[str, str] = Field(default_factory=dict)
    provider: str = Field(min_length=1, max_length=20)
    attachments: list[AttachmentIn] = Field(default_factory=list, max_length=MAX_FILES)


class PrepareMessageRequest(BaseModel):
    # A free message (plan 5h): the card sends what the student reviewed; message_rules checks it. No attachments.
    model_config = ConfigDict(extra="forbid")
    to: str = Field(min_length=3, max_length=message_rules.MAX_ADDRESS)
    subject: str = Field(min_length=1, max_length=message_rules.MAX_SUBJECT)
    body: str = Field(min_length=1, max_length=message_rules.MAX_BODY)
    provider: str = Field(min_length=1, max_length=20)


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: str = Field(min_length=1, max_length=64)
    nonce: str = Field(min_length=1, max_length=64)
    # The chat the card is in: the sent mail is noted in its history (plan item D4). Optional; never affects sending.
    session_id: UUID | None = None


def note_in_chat(session_id: UUID | None, plan_id: str, receipt: dict) -> None:
    """Add "Xác nhận gửi email …" and its receipt to the chat history, so a reload still shows what was sent."""
    if session_id is None:
        return
    try:
        from app import chat_store
        answer = (f"Đã gửi lúc {receipt['sent_at']} từ {receipt['from']} tới {receipt['to']}, tiêu đề «{receipt['subject']}». "
                  "Thư nằm trong mục Thư đã gửi của bạn.")
        chat_store.record_exchange(str(session_id), f"mail-{plan_id}", f"Xác nhận gửi email tới {receipt['to']}",
                                   {"answer": answer, "citations": [], "actions": [], "generated_by": "student-mail"})
    except Exception:  # noqa: BLE001 - the mail is sent; a history note must not turn that into an error
        logger.warning("student_mail_history_note_failed", exc_info=True)


def _file_name(name: str, content_type: str) -> str:
    base = PurePath(name.replace("\\", "/")).name
    base = re.sub(r"[\x00-\x1f\x7f\"<>:|?*]", "", base).strip(" .") or "tep-dinh-kem"
    if not base.lower().endswith(TYPES[content_type]):
        base += TYPES[content_type][0]
    return base[:120]


def _attachments(items: list[AttachmentIn]) -> tuple[Attachment, ...]:
    result, total = [], 0
    for item in items:
        content_type = item.content_type.lower()
        if content_type not in TYPES:
            raise HTTPException(422, f"Tệp «{item.name}»: chỉ nhận JPG, PNG hoặc PDF.")
        try:
            data = base64.b64decode(item.data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, f"Tệp «{item.name}» bị lỗi khi tải lên.")
        if not data.startswith(MAGIC[content_type]):
            raise HTTPException(422, f"Tệp «{item.name}» không đúng định dạng đã khai báo.")
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise HTTPException(422, f"Tổng dung lượng tệp đính kèm vượt {MAX_TOTAL_BYTES // 1_000_000}.{MAX_TOTAL_BYTES // 100_000 % 10} MB.")
        result.append(Attachment(_file_name(item.name, content_type), content_type, data))
    return tuple(result)


def _digest(mail: Outgoing) -> str:
    # The sender is part of it: the same mail from another connected account is not a duplicate (review F096).
    content = hashlib.sha256(json.dumps([mail.sender.lower(), mail.to.lower(), mail.subject, mail.body],
                                        ensure_ascii=False).encode("utf-8"))
    for item in mail.attachments:
        content.update(item.name.encode("utf-8") + b"\0" + hashlib.sha256(item.data).digest())
    return content.hexdigest()


def _connected(provider: mail_providers.Provider) -> dict:
    state = mail_providers.status(provider)
    if not state["connected"]:
        raise HTTPException(409, f"Chưa kết nối {provider.label}. Hãy kết nối trước khi gửi.")
    return state


@router.post("/prepare", dependencies=[Depends(require_local_json)])
def prepare(request: PrepareRequest) -> dict:
    require_enabled()
    provider = _provider(request.provider)
    state = _connected(provider)
    from app.skill_runtime.student_requests.student_requests import build_draft  # same text as the preview
    draft = build_draft(request.template_id, request.fields)
    if draft["kind"] != "email" or not draft["to"]:
        raise HTTPException(422, "Thủ tục này không nộp qua email; hãy làm theo hướng dẫn trên thẻ.")
    if not matches_recipient(draft["to"], recipient_allowlist()):
        raise HTTPException(403, "Người nhận không có trong bảng thủ tục của Ban Đào tạo; BK-Agent không gửi thư này.")
    mail = Outgoing(sender=state["account"], to=draft["to"], subject=draft["subject"], body=draft["body"],
                    attachments=_attachments(request.attachments))
    return _store_plan(provider, mail, f"Gửi 1 thư tới 1 người nhận (nội bộ HUST): {mail.to}")


@router.post("/prepare-message", dependencies=[Depends(require_local_json)])
def prepare_message(request: PrepareMessageRequest) -> dict:
    """Bind a free message (plan 5h) the student reviewed on the card; nothing is sent until confirm."""
    require_enabled()
    provider = _provider(request.provider)
    state = _connected(provider)
    try:
        to, subject, body = message_rules.checked(request.to, request.subject, request.body)
    except ValueError as error:
        raise HTTPException(422, str(error))
    mail = Outgoing(sender=state["account"], to=to, subject=subject, body=body, attachments=())
    inside = message_rules.school_recipient(to)
    result = _store_plan(provider, mail, "Gửi 1 thư do bạn soạn cùng trợ lý tới 1 người nhận "
                         f"({'nội bộ HUST' if inside else 'ngoài HUST'}): {to}", free=True)
    result.pop("warning", None)  # the Ban Đào tạo rule on the sender is about applications, not a free message
    if not inside:
        result["warning"] = f"Người nhận {to} không thuộc email của Trường: kiểm tra kỹ địa chỉ trước khi gửi."
    return result


def _store_plan(provider: mail_providers.Provider, mail: Outgoing, summary: str, free: bool = False) -> dict:
    plan = Plan(id=secrets.token_urlsafe(16), nonce=secrets.token_urlsafe(24), provider=provider.id, mail=mail,
                digest=_digest(mail), expires=time.monotonic() + PLAN_TTL, free=free)
    with lock:
        now = time.monotonic()
        for key in [key for key, value in plans.items() if value.expires <= now]:
            plans.pop(key, None)
        while len(plans) >= MAX_PLANS:
            plans.pop(min(plans.values(), key=lambda value: value.expires).id, None)
        plans[plan.id] = plan
    result = {
        "plan_id": plan.id, "nonce": plan.nonce, "provider": provider.label, "from": mail.sender,
        "to": mail.to, "subject": mail.subject, "body": mail.body,
        "attachments": [{"name": item.name, "size": len(item.data)} for item in mail.attachments],
        "summary": summary, "digest": plan.digest[:12],
        "expires_in": PLAN_TTL,
    }
    if not school_account(mail.sender):
        result["warning"] = (f"Ban Đào tạo yêu cầu dùng email trường; thư gửi từ {mail.sender or 'tài khoản này'} "
                             "có thể không được xử lý.")
    return result


def _load_sent() -> None:
    """Merge SENT_FILE into sent_digests once per file path. The caller holds `lock`.

    A missing file is an empty guard. A corrupt or unreadable file must not block sending forever: it is logged
    and the guard starts empty; the next reservation rewrites the file. Entries that are not a sha256 hex digest
    with a finite number are skipped.
    """
    global sent_loaded_from
    if sent_loaded_from == SENT_FILE:
        return
    sent_loaded_from = SENT_FILE
    try:
        data = json.loads(SENT_FILE.read_text(encoding="utf-8"))
        entries = data["sent"]
        if not isinstance(entries, dict):
            raise TypeError("sent is not an object")
    except FileNotFoundError:
        return
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.warning("student_mail_sent_file_unusable path=%s error=%s; duplicate guard starts empty",
                       SENT_FILE.name, type(error).__name__)
        return
    skipped = 0
    for key, value in entries.items():
        if (isinstance(key, str) and DIGEST_PATTERN.fullmatch(key) and isinstance(value, (int, float))
                and not isinstance(value, bool) and math.isfinite(value)):
            sent_digests[key] = max(float(value), sent_digests.get(key, float(value)))
        else:
            skipped += 1
    if skipped:
        logger.warning("student_mail_sent_file_skipped_entries count=%d", skipped)


def _save_sent() -> None:
    """Write sent_digests to SENT_FILE atomically (temp file + os.replace). The caller holds `lock`.

    A failed write is logged and sending goes on: the in-RAM guard still holds until the app restarts.
    """
    payload = json.dumps({"version": 1, "sent": dict(sorted(sent_digests.items()))})
    temp = SENT_FILE.with_name(SENT_FILE.name + ".tmp")
    try:
        SENT_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(temp, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        put_in_place(temp, SENT_FILE)
    except OSError as error:
        logger.warning("student_mail_sent_file_write_failed path=%s error=%s", SENT_FILE.name, type(error).__name__)
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def _prune_sent(wall: float) -> None:
    # Older than 24 hours, or absurdly far in the future (a clock that was wrong when it was written).
    for key in [key for key, moment in sent_digests.items()
                if wall - moment >= DUPLICATE_WINDOW or moment - wall > DUPLICATE_WINDOW]:
        sent_digests.pop(key, None)


def _release(digest: str, moment: float, wall: float) -> None:
    with lock:
        try:
            sent_times.remove(moment)
        except ValueError:
            pass
        if sent_digests.get(digest) == wall:
            sent_digests.pop(digest, None)
            _save_sent()


def _check_limits(digest: str, now: float, wall: float) -> None:
    longest = max(window for window, _ in RATE_LIMITS)
    while sent_times and now - sent_times[0] >= longest:
        sent_times.popleft()
    for window, limit in RATE_LIMITS:
        if sum(1 for moment in sent_times if now - moment < window) >= limit:
            span = f"{window // 60} phút" if window < 3600 else f"{window // 3600} giờ"
            raise HTTPException(429, f"Đã gửi {limit} thư trong {span} qua; hãy thử lại sau.")
    _load_sent()
    _prune_sent(wall)
    if digest in sent_digests:
        raise HTTPException(409, "Thư giống hệt đã được gửi trong 24 giờ qua; BK-Agent không gửi lại.")


@router.post("/confirm", dependencies=[Depends(require_local_json)])
def confirm(request: ConfirmRequest) -> dict:
    require_enabled()
    with lock:
        plan = plans.get(request.plan_id)
        if plan is None or plan.expires <= time.monotonic():
            plans.pop(request.plan_id, None)
            raise HTTPException(404, "Bản xác nhận đã hết hạn hoặc đã được dùng. Hãy bấm chuẩn bị gửi lại.")
        if not hmac.compare_digest(plan.nonce, request.nonce):
            raise HTTPException(403, "Xác nhận không hợp lệ.")
        plans.pop(plan.id)  # one confirmation sends at most once, whatever happens next
    provider = mail_providers.get(plan.provider)
    if _connected(provider)["account"] != plan.mail.sender:
        raise HTTPException(409, "Tài khoản email đã thay đổi sau khi chuẩn bị; hãy chuẩn bị gửi lại.")
    allowlist = [] if plan.free else recipient_allowlist()
    with lock:
        if plan.free:
            if not message_rules.valid_recipient(plan.mail.to):
                raise HTTPException(403, "Địa chỉ người nhận không hợp lệ; thư chưa được gửi.")
        elif not matches_recipient(plan.mail.to, allowlist):
            raise HTTPException(403, "Người nhận không còn trong bảng thủ tục; thư chưa được gửi.")
        now, wall = time.monotonic(), time.time()
        _check_limits(plan.digest, now, wall)
        # Reserve the rate-limit slot and the duplicate digest before the network call, so a second plan with
        # the same content confirmed meanwhile is refused instead of sending a second copy. The digest is written
        # to SENT_FILE now, so a crash or restart during the send still counts it as possibly sent.
        sent_times.append(now)
        sent_digests[plan.digest] = wall
        _save_sent()
    try:
        mail_providers.send(provider, plan.mail)
    except ProviderError as error:
        if not error.uncertain:
            _release(plan.digest, now, wall)  # certainly not sent: the slot and the same content are free again
        raise HTTPException(401 if error.reconnect else 502, str(error))
    except Exception:
        # Unexpected failure: it may or may not have gone out, so keep the reservation (no second copy).
        logger.exception("student_mail_send_unexpected_error provider=%s", provider.id)
        raise HTTPException(502, "Lỗi không xác định khi gửi. Thư có thể đã được gửi: kiểm tra mục Thư đã gửi "
                                 "trước khi gửi lại.") from None
    with lock:
        sent_digests[plan.digest] = time.time()
        _save_sent()
    receipt = {"status": "sent", "sent_at": now_local().strftime("%H:%M %d/%m/%Y"), "provider": provider.label,
               "from": plan.mail.sender, "to": plan.mail.to, "subject": plan.mail.subject,
               "attachments": [item.name for item in plan.mail.attachments]}
    note_in_chat(request.session_id, plan.id, receipt)
    try:  # a dated note in the agent's memory, subject only (no address reaches the prompt); never fails the send
        from app.core.memory import store as memory_store
        memory_store.note_done("Đơn và mail", f"Đã gửi email «{plan.mail.subject}»")
    except Exception:  # noqa: BLE001
        logger.warning("student_mail_memory_note_failed", exc_info=True)
    return receipt
