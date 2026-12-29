"""Sending a student's email: off by default, two steps, confirm-only, allowlisted recipients, no network in tests."""

import ast
import base64
import email
import email.policy
import json
import os
import subprocess
import sys
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from fastapi.testclient import TestClient

from app.main import app
from app.core import local_secrets
from app.core.paths import PROGRAM as ROOT
from app.skill_runtime.student_requests import mail_providers, mail_send
from app.skill_runtime.student_requests.mail_providers import Attachment, Outgoing, ProviderError
from tests.student_requests.test_student_requests_api import CASES

ACCOUNT = "20211234@sis.hust.edu.vn"
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
PDF = b"%PDF-1.4\n" + b"0" * 100


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    # Off unless a test turns it on (``on``): the developer's .env may set STUDENT_MAIL_SEND_ENABLED, which
    # app.core.settings reads at import.
    monkeypatch.setattr(mail_send, "settings", SimpleNamespace(student_mail_send_enabled=False))
    for store in (mail_send.plans, mail_send.sent_digests, mail_send.oauth_pending):
        store.clear()
    mail_send.sent_times.clear()
    mail_send.sent_loaded_from = None
    yield
    for store in (mail_send.plans, mail_send.sent_digests, mail_send.oauth_pending):
        store.clear()
    mail_send.sent_times.clear()
    mail_send.sent_loaded_from = None


def restart():
    """What an app restart loses: plans, rate counters and the in-RAM digests. SENT_FILE stays."""
    for store in (mail_send.plans, mail_send.sent_digests):
        store.clear()
    mail_send.sent_times.clear()
    mail_send.sent_loaded_from = None


@pytest.fixture
def on(monkeypatch):
    """Feature enabled, Gmail connected as a school account, sends recorded instead of delivered."""
    monkeypatch.setattr(mail_send, "settings", SimpleNamespace(student_mail_send_enabled=True))
    account = {"value": ACCOUNT}
    monkeypatch.setattr(mail_providers, "status", lambda provider: {
        "id": provider.id, "label": provider.label, "configured": True,
        "connected": provider.id == "gmail", "account": account["value"] if provider.id == "gmail" else ""})
    sent = []

    def fake_send(provider, mail):
        sent.append((provider.id, mail))
    monkeypatch.setattr(mail_providers, "send", fake_send)
    return SimpleNamespace(sent=sent, account=account)


def client():
    return TestClient(app, base_url="http://127.0.0.1:8000")  # the fixed OAuth host


def prepare(template_id="course_withdrawal", fields=None, **extra):
    body = {"template_id": template_id, "fields": CASES[template_id][0] if fields is None else fields,
            "provider": "gmail", **extra}
    return client().post("/v1/student-requests/mail/prepare", json=body)


def confirm(plan):
    return client().post("/v1/student-requests/mail/confirm", json={"plan_id": plan["plan_id"], "nonce": plan["nonce"]})


def b64(data):
    return base64.b64encode(data).decode("ascii")


# Off by default, and nothing but the status works while off.

def test_switch_defaults_to_off_in_a_clean_environment():
    env = os.environ.copy()
    env.pop("STUDENT_MAIL_SEND_ENABLED", None)
    code = ("import dotenv; dotenv.load_dotenv = lambda *a, **k: False; "
            "from app.core.settings import AppSettings; config = AppSettings(); "
            "assert not config.student_mail_send_enabled; assert not hasattr(config, 'student_mail_allowed_domains')")
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", check=False)
    assert result.returncode == 0, result.stderr


def test_disabled_feature_only_reports_status_and_allows_disconnect():
    http = client()
    assert http.get("/v1/student-requests/mail/status").json() == {"enabled": False, "available": False, "providers": []}
    assert http.post("/v1/student-requests/mail/gmail/connect", json={}).status_code == 403
    assert prepare().status_code == 403
    assert http.post("/v1/student-requests/mail/confirm", json={"plan_id": "x", "nonce": "y"}).status_code == 403
    assert http.post("/v1/student-requests/mail/gmail/disconnect", json={}).status_code == 200


# Two steps; what was reviewed is exactly what is sent, once.

def test_prepare_rebuilds_the_preview_and_confirm_sends_exactly_that(on):
    preview = client().post("/v1/student-requests/draft", json={"template_id": "course_withdrawal",
                                                                "fields": CASES["course_withdrawal"][0]}).json()
    plan = prepare().json()
    assert (plan["to"], plan["subject"], plan["body"]) == (preview["to"], preview["subject"], preview["body"])
    assert plan["from"] == ACCOUNT and "warning" not in plan
    assert on.sent == []  # preparing never sends
    receipt = confirm(plan)
    assert receipt.status_code == 200 and receipt.json()["to"] == "dat.nguyenquoc@hust.edu.vn"
    [(provider, mail)] = on.sent
    assert provider == "gmail"
    assert (mail.sender, mail.to, mail.subject, mail.body) == (ACCOUNT, plan["to"], plan["subject"], plan["body"])
    from app.core.memory import store as memory_store
    [note] = memory_store.entries("memory")  # the agent knows it was sent (2026-12-14): subject only, no address
    assert note.startswith("[Đơn và mail] ") and f"«{plan['subject']}»" in note and "@" not in note


def test_client_cannot_choose_recipient_subject_or_body(on):
    for key in ("to", "subject", "body"):
        assert prepare(**{key: "nguoi.la@example.com"}).status_code == 422
    plan = prepare().json()
    extra = client().post("/v1/student-requests/mail/confirm",
                          json={"plan_id": plan["plan_id"], "nonce": plan["nonce"], "to": "nguoi.la@example.com"})
    assert extra.status_code == 422 and on.sent == []


def test_a_plan_is_used_once_and_needs_its_nonce(on):
    plan = prepare().json()
    wrong = client().post("/v1/student-requests/mail/confirm", json={"plan_id": plan["plan_id"], "nonce": "sai"})
    assert wrong.status_code == 403 and on.sent == []
    assert confirm(plan).status_code == 200
    assert confirm(plan).status_code == 404
    assert len(on.sent) == 1


def test_expired_plan_is_refused(on, monkeypatch):
    monkeypatch.setattr(mail_send, "PLAN_TTL", -1)
    assert confirm(prepare().json()).status_code == 404 and on.sent == []


def test_account_change_after_prepare_is_refused(on):
    plan = prepare().json()
    on.account["value"] = "someone.else@sis.hust.edu.vn"
    assert confirm(plan).status_code == 409 and on.sent == []


def test_procedures_that_are_not_submitted_by_email_cannot_be_sent(on):
    for template_id in ("exam_deferral", "dropout", "grade_review"):
        assert prepare(template_id).status_code == 422
    assert prepare("scholarship", {}).status_code == 422
    assert on.sent == []


def test_non_school_sender_gets_a_warning(on):
    on.account["value"] = "sinhvien@gmail.com"
    assert "email trường" in prepare().json()["warning"]


# Recipients: only addresses from the verified procedures table (plus exact domains the operator allowed).

@pytest.mark.parametrize("address, entries, expected", [
    ("dat.nguyenquoc@hust.edu.vn", ["dat.nguyenquoc@hust.edu.vn"], True),
    ("Dat.NguyenQuoc@HUST.edu.vn", ["dat.nguyenquoc@hust.edu.vn"], True),
    ("ai.do@hust.edu.vn", ["@hust.edu.vn"], True),
    ("sv@sis.hust.edu.vn", ["@hust.edu.vn"], False),  # exact domain only: other students are not recipients
    ("dat.nguyenquoc@hust.edu.vn.evil.com", ["dat.nguyenquoc@hust.edu.vn"], False),
    ("a@b@hust.edu.vn", ["@hust.edu.vn"], False),
    ("@hust.edu.vn", ["@hust.edu.vn"], False),
    ("x@hust.edu.vn", [], False),
])
def test_recipient_matching(address, entries, expected):
    assert mail_send.matches_recipient(address, entries) is expected


def test_allowlist_is_only_the_table(monkeypatch):
    # Review F114: a configured domain can never add a recipient (they come from the table), so it is ignored.
    monkeypatch.setattr(mail_send, "settings", SimpleNamespace(student_mail_send_enabled=True))
    entries = mail_send.recipient_allowlist()
    assert "dat.nguyenquoc@hust.edu.vn" in entries and "hung.tranle@hust.edu.vn" in entries
    assert not any(entry.startswith("@") for entry in entries)


def test_recipient_outside_the_allowlist_is_refused_at_prepare_and_confirm(on, monkeypatch):
    plan = prepare().json()
    monkeypatch.setattr(mail_send, "recipient_allowlist", lambda: [])
    assert prepare().status_code == 403
    assert confirm(plan).status_code == 403 and on.sent == []


# Rate limits, duplicates and provider failures.

def test_rate_limit_and_duplicates(on):
    fields = CASES["course_withdrawal"][0]
    for number in range(3):
        assert confirm(prepare(fields={**fields, "details": f"Lý do {number}"}).json()).status_code == 200
    assert confirm(prepare(fields={**fields, "details": "Lý do 9"}).json()).status_code == 429
    mail_send.sent_times.clear()
    assert confirm(prepare(fields={**fields, "details": "Lý do 0"}).json()).status_code == 409  # same mail as before
    assert len(on.sent) == 3


def test_uncertain_failure_blocks_a_second_copy_but_a_clear_failure_can_be_retried(on, monkeypatch):
    def failing(uncertain):
        def send(provider, mail):
            raise ProviderError("lỗi", uncertain=uncertain)
        return send
    monkeypatch.setattr(mail_providers, "send", failing(False))
    assert confirm(prepare().json()).status_code == 502
    monkeypatch.setattr(mail_providers, "send", failing(True))
    assert confirm(prepare().json()).status_code == 502
    monkeypatch.setattr(mail_providers, "send", lambda provider, mail: None)
    assert confirm(prepare().json()).status_code == 409  # may already have been delivered


# Attachments: RAM only, checked type and size.

def test_attachments_are_checked_and_kept_in_the_plan(on, tmp_path):
    good = [{"name": "../../don.jpg", "content_type": "image/jpeg", "data": b64(JPEG)},
            {"name": "the-sv", "content_type": "application/pdf", "data": b64(PDF)}]
    plan = prepare(attachments=good).json()
    assert [item["name"] for item in plan["attachments"]] == ["don.jpg", "the-sv.pdf"]
    assert confirm(plan).status_code == 200
    mail = on.sent[0][1]
    assert [(item.name, item.content_type, item.data) for item in mail.attachments] == [
        ("don.jpg", "image/jpeg", JPEG), ("the-sv.pdf", "application/pdf", PDF)]
    bad = [
        [{"name": "a.exe", "content_type": "application/x-msdownload", "data": b64(b"MZ")}],
        [{"name": "a.jpg", "content_type": "image/jpeg", "data": b64(PDF)}],  # content does not match the type
        [{"name": "a.jpg", "content_type": "image/jpeg", "data": "%%%"}],
        [{"name": "a.pdf", "content_type": "application/pdf", "data": b64(b"%PDF-" + b"0" * mail_send.MAX_TOTAL_BYTES)}],
        [{"name": f"{n}.jpg", "content_type": "image/jpeg", "data": b64(JPEG)} for n in range(4)],
    ]
    for attachments in bad:
        assert prepare(attachments=attachments).status_code == 422


# Only the app's own page can call the endpoints.

def test_cross_origin_and_non_json_calls_are_refused(on):
    body = {"template_id": "course_withdrawal", "fields": CASES["course_withdrawal"][0], "provider": "gmail"}
    http = client()
    assert http.post("/v1/student-requests/mail/prepare", json=body, headers={"Origin": "http://evil.example"}).status_code == 403
    assert http.post("/v1/student-requests/mail/prepare", json=body, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert http.post("/v1/student-requests/mail/prepare", content=json.dumps(body),
                     headers={"Content-Type": "text/plain"}).status_code == 415


# No path to sending except the confirm endpoint.

def test_nothing_but_the_student_requests_router_imports_the_mail_modules():
    # Review F054: besides import statements, attribute access (`student_requests.mail_send`) and module names in
    # strings (importlib, __import__) count, and scripts/ and user_skills/ are scanned as well as app/.
    allowed = {"app/skill_runtime/student_requests/student_requests.py", "app/skill_runtime/student_requests/mail_send.py"}
    modules = ("mail_send", "mail_providers")
    paths = [path for folder in ("app", "scripts", "user_skills") if (ROOT / folder).is_dir()
             for path in (ROOT / folder).rglob("*.py")]
    assert paths
    for path in paths:
        relative = path.relative_to(ROOT).as_posix()
        try:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        except SyntaxError:
            continue
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    names.add(node.module)
                names.update(f"{node.module or ''}.{alias.name}" for alias in node.names)
            elif isinstance(node, ast.Attribute):
                names.add(node.attr)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) < 200:
                names.add(node.value.strip())
        if any(name.endswith(modules) for name in names):
            assert relative in allowed, relative


def test_agent_tools_cannot_send_mail():
    from app.core.agent import tools as agent_tools
    from skills import registry
    names = " ".join([*agent_tools.TOOLS, *(tool.name for tool in registry.agent_tools())]).lower()
    assert "mail" not in names and "send" not in names


# Status and providers never expose secrets; endpoints are fixed.

def test_status_never_contains_tokens(monkeypatch, tmp_path):
    monkeypatch.setattr(mail_send, "settings", SimpleNamespace(student_mail_send_enabled=True))
    monkeypatch.setattr(mail_providers, "HOME", tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "student-mail-gmail-client.json").write_text(
        json.dumps({"web": {"client_id": "id", "client_secret": "CLIENT-SECRET"}}), encoding="utf-8")
    local_secrets.save(tmp_path / "data" / "student-mail-gmail-token.bin",
                      {"refresh_token": "REFRESH-SECRET", "access_token": "ACCESS-SECRET", "expires_at": 0, "account": ACCOUNT})
    text = client().get("/v1/student-requests/mail/status").text
    assert ACCOUNT in text and '"available":true' in text
    assert not any(secret in text for secret in ("SECRET", "token"))


def test_authorization_url_is_fixed_and_carries_pkce_not_the_secret(monkeypatch, tmp_path):
    monkeypatch.setattr(mail_providers, "HOME", tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "student-mail-gmail-client.json").write_text(
        json.dumps({"web": {"client_id": "id", "client_secret": "CLIENT-SECRET"}}), encoding="utf-8")
    url, state, verifier = mail_providers.begin(mail_providers.get("gmail"))
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    assert parts.netloc == "accounts.google.com" and parts.path == "/o/oauth2/v2/auth"
    assert query["code_challenge_method"] == ["S256"] and query["state"] == [state] and verifier not in url
    assert "https://www.googleapis.com/auth/gmail.send" in query["scope"][0].split()
    assert "CLIENT-SECRET" not in url and "gmail.readonly" not in url and "mail.google.com" not in url


class FakeResponse:
    def __init__(self, status_code, body=None):
        self.status_code, self._body = status_code, body or {}

    def json(self):
        return self._body


def id_token(claims):
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"h.{payload}.s"


def test_finish_requires_the_send_permission_and_stores_the_token_encrypted(monkeypatch, tmp_path):
    monkeypatch.setattr(mail_providers, "HOME", tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "student-mail-gmail-client.json").write_text(
        json.dumps({"web": {"client_id": "id", "client_secret": "s"}}), encoding="utf-8")
    gmail = mail_providers.get("gmail")
    base = {"access_token": "A", "refresh_token": "R", "expires_in": 3600, "id_token": id_token({"email": "SV@gmail.com"})}
    monkeypatch.setattr(mail_providers, "http", SimpleNamespace(post=lambda *a, **k: FakeResponse(200, {**base, "scope": "openid email"})))
    with pytest.raises(ProviderError):
        mail_providers.finish(gmail, "code", "verifier")
    assert not gmail.token_file.exists()
    monkeypatch.setattr(mail_providers, "http", SimpleNamespace(post=lambda *a, **k: FakeResponse(
        200, {**base, "scope": "openid https://www.googleapis.com/auth/gmail.send email"})))
    assert mail_providers.finish(gmail, "code", "verifier") == "sv@gmail.com"
    assert b"refresh_token" not in gmail.token_file.read_bytes() or os.name != "nt"  # DPAPI on Windows
    assert mail_providers.status(gmail)["connected"] is True


@pytest.mark.parametrize("outcome, reconnect, uncertain", [
    (FakeResponse(200), None, None),
    (FakeResponse(401), True, False),
    (FakeResponse(400), False, False),
    (FakeResponse(503), False, True),
    (requests.ConnectTimeout(), False, False),
    (requests.ReadTimeout(), False, True),
])
def test_send_reports_whether_the_mail_may_have_gone(monkeypatch, tmp_path, outcome, reconnect, uncertain):
    monkeypatch.setattr(mail_providers, "HOME", tmp_path)
    gmail = mail_providers.get("gmail")
    local_secrets.save(gmail.token_file, {"refresh_token": "R", "access_token": "A", "expires_at": 9e12, "account": ACCOUNT})
    calls = []

    def post(url, **kwargs):
        calls.append((url, kwargs))
        if isinstance(outcome, Exception):
            raise outcome
        return outcome
    monkeypatch.setattr(mail_providers, "http", SimpleNamespace(post=post))
    mail = Outgoing(ACCOUNT, "dat.nguyenquoc@hust.edu.vn", "[Rút học phần] 1 – A", "Nội dung")
    if reconnect is None:
        mail_providers.send(gmail, mail)
    else:
        with pytest.raises(ProviderError) as error:
            mail_providers.send(gmail, mail)
        assert (error.value.reconnect, error.value.uncertain) == (reconnect, uncertain)
    assert calls[0][0] == "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
    assert calls[0][1]["headers"] == {"Authorization": "Bearer A"}


def test_message_payloads_carry_exactly_the_plan():
    mail = Outgoing(ACCOUNT, "dat.nguyenquoc@hust.edu.vn", "[Rút học phần] 20211234 – Nguyễn Văn A", "Kính gửi…\nEm xin cảm ơn.",
                    (Attachment("don.jpg", "image/jpeg", JPEG),))
    raw = base64.urlsafe_b64decode(mail_providers.gmail_payload(mail)["raw"])
    parsed = email.message_from_bytes(raw, policy=email.policy.default)
    assert parsed["To"] == mail.to and parsed["From"] == ACCOUNT and parsed["Subject"] == mail.subject
    assert parsed.get_body().get_content().strip() == mail.body
    [attachment] = list(parsed.iter_attachments())
    assert attachment.get_filename() == "don.jpg" and attachment.get_content() == JPEG


def test_oauth_callback_checks_state_and_never_echoes_codes(on, monkeypatch):
    monkeypatch.setattr(mail_providers, "begin", lambda provider: ("https://accounts.google.com/x", "STATE", "VERIFIER"))
    finished = []
    monkeypatch.setattr(mail_providers, "finish", lambda provider, code, verifier: finished.append((provider.id, code, verifier)))
    http = client()
    started = http.post("/v1/student-requests/mail/gmail/connect", json={}).json()
    # "handoff" is the one-time link the BK-Agent desktop window opens in the system browser (app/core/oauth/handoff.py)
    assert started.pop("handoff").startswith("/v1/desktop/oauth/")
    assert started == {"url": "https://accounts.google.com/x"}
    assert http.get("/v1/student-requests/mail/gmail/callback?state=OTHER&code=C").status_code == 400
    response = http.get("/v1/student-requests/mail/gmail/callback?state=STATE&code=SECRET-CODE", follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/?mail=connected"
    assert finished == [("gmail", "SECRET-CODE", "VERIFIER")]
    assert http.get("/v1/student-requests/mail/gmail/callback?state=STATE&code=C").status_code == 400  # used once


@pytest.mark.parametrize("failure", [ValueError("expires_in"), OSError("dpapi"), AttributeError("reply")])
def test_an_unexpected_error_while_finishing_oauth_is_failed_not_500(on, monkeypatch, failure):
    """Skills review 2026-12-08: only ProviderError/HTTPException were caught; a bad token reply or a failed save
    gave a 500 and the desktop handoff never finished."""
    monkeypatch.setattr(mail_providers, "begin", lambda provider: ("https://accounts.google.com/x", "STATE", "VERIFIER"))

    def finish(provider, code, verifier):
        raise failure

    monkeypatch.setattr(mail_providers, "finish", finish)
    http = client()
    http.post("/v1/student-requests/mail/gmail/connect", json={})
    response = http.get("/v1/student-requests/mail/gmail/callback?state=STATE&code=SECRET-CODE", follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/?mail=failed"
    assert "SECRET-CODE" not in response.text


def test_oauth_returns_to_the_page_that_started_it(on, monkeypatch):
    monkeypatch.setattr(mail_providers, "begin", lambda provider: ("https://accounts.google.com/x", "STATE", "VERIFIER"))
    monkeypatch.setattr(mail_providers, "finish", lambda provider, code, verifier: None)
    http = client()
    assert http.post("/v1/student-requests/mail/gmail/connect", json={"return_to": "https://evil.example"}).status_code == 422
    http.post("/v1/student-requests/mail/gmail/connect", json={"return_to": "/connections"})
    response = http.get("/v1/student-requests/mail/gmail/callback?state=STATE&code=C", follow_redirects=False)
    assert response.headers["location"] == "/connections?mail=connected"


# Plan item D2: reservations before the network call, released only when the mail certainly did not go.

def test_same_content_confirmed_during_a_send_is_refused(on, monkeypatch):
    first, second = prepare().json(), prepare().json()  # two plans with identical content
    during = []

    def send(provider, mail):
        during.append(confirm(second).status_code)  # the second click arrives while the first is sending
        on.sent.append((provider.id, mail))
    monkeypatch.setattr(mail_providers, "send", send)
    assert confirm(first).status_code == 200
    assert during == [409]
    assert len(on.sent) == 1


def test_clear_failures_give_back_the_rate_limit_slot(on, monkeypatch):
    def refused(provider, mail):
        raise ProviderError("từ chối")  # certainly not sent
    monkeypatch.setattr(mail_providers, "send", refused)
    for _ in range(4):  # more than the 3 per 10 minutes allowed
        assert confirm(prepare().json()).status_code == 502
    assert not mail_send.sent_times and not mail_send.sent_digests
    monkeypatch.setattr(mail_providers, "send", lambda provider, mail: on.sent.append((provider.id, mail)))
    assert confirm(prepare().json()).status_code == 200


def test_unexpected_error_keeps_the_reservation(on, monkeypatch):
    monkeypatch.setattr(mail_providers, "send", lambda provider, mail: (_ for _ in ()).throw(KeyError("x")))
    response = confirm(prepare().json())
    assert response.status_code == 502 and "Thư đã gửi" in response.json()["detail"]
    monkeypatch.setattr(mail_providers, "send", lambda provider, mail: on.sent.append((provider.id, mail)))
    assert confirm(prepare().json()).status_code == 409  # it may have gone out; no second copy


@pytest.mark.parametrize("reply", [{}, {"expires_in": 3600}, {"access_token": ""}])
def test_refresh_without_access_token_is_a_clear_provider_error(monkeypatch, tmp_path, reply):
    monkeypatch.setattr(mail_providers, "HOME", tmp_path)
    gmail = mail_providers.get("gmail")
    local_secrets.save(gmail.token_file, {"refresh_token": "R", "account": ACCOUNT})  # access token expired
    monkeypatch.setattr(gmail.__class__, "client", lambda self: {"client_id": "c", "client_secret": "s"})
    monkeypatch.setattr(mail_providers, "http", SimpleNamespace(post=lambda url, **kwargs: FakeResponse(200, reply)))
    with pytest.raises(ProviderError) as error:
        mail_providers.send(gmail, Outgoing(ACCOUNT, "dat.nguyenquoc@hust.edu.vn", "Tiêu đề", "Nội dung"))
    assert not error.value.uncertain and not error.value.reconnect


# The sent mail is noted in the chat it was sent from (plan item D4).

def test_a_sent_mail_is_noted_in_its_chat_and_a_failing_note_does_not_matter(on, monkeypatch, tmp_path):
    from uuid import uuid4

    from app import chat_store
    monkeypatch.setattr(chat_store, "DB_PATH", tmp_path / "chat.sqlite3")
    monkeypatch.setenv("CHAT_DATABASE_URL", "")
    session = str(uuid4())
    plan = prepare().json()
    sent = client().post("/v1/student-requests/mail/confirm",
                         json={"plan_id": plan["plan_id"], "nonce": plan["nonce"], "session_id": session})
    assert sent.status_code == 200
    question, answer = chat_store.transcript(session)
    assert question == {"role": "user", "text": "Xác nhận gửi email tới dat.nguyenquoc@hust.edu.vn"}
    assert answer["text"].startswith("Đã gửi lúc ") and plan["subject"] in answer["text"]
    mail_send.sent_digests.clear()
    mail_send.sent_times.clear()
    monkeypatch.setattr(chat_store, "record_exchange", lambda *args: (_ for _ in ()).throw(OSError("disk full")))
    again = prepare().json()
    receipt = client().post("/v1/student-requests/mail/confirm",
                            json={"plan_id": again["plan_id"], "nonce": again["nonce"], "session_id": session})
    assert receipt.status_code == 200 and len(on.sent) == 2  # sent; only the note was lost


# Review F096: the duplicate guard is kept on disk (digest + UTC time only) for 24 hours, so a restart keeps it.

def sent_file():
    return json.loads(mail_send.SENT_FILE.read_text(encoding="utf-8"))


def test_the_redirected_guard_file_is_not_under_data():
    assert mail_send.HOME / "data" not in mail_send.SENT_FILE.parents


def test_duplicate_guard_survives_a_restart(on):
    assert confirm(prepare().json()).status_code == 200
    [digest] = sent_file()["sent"]
    restart()
    assert confirm(prepare().json()).status_code == 409  # same mail, new process: still refused
    assert len(on.sent) == 1 and list(sent_file()["sent"]) == [digest]


def test_reservation_is_on_disk_during_the_send_and_an_uncertain_outcome_stays_after_a_restart(on, monkeypatch):
    seen = []

    def send(provider, mail):
        seen.append(sent_file()["sent"])  # written before the network call: a crash here still blocks a copy
        raise ProviderError("mất kết nối", uncertain=True)
    monkeypatch.setattr(mail_providers, "send", send)
    assert confirm(prepare().json()).status_code == 502
    assert len(seen[0]) == 1
    restart()
    monkeypatch.setattr(mail_providers, "send", lambda provider, mail: on.sent.append((provider.id, mail)))
    assert confirm(prepare().json()).status_code == 409 and on.sent == []


def test_a_certain_failure_leaves_nothing_on_disk(on, monkeypatch):
    monkeypatch.setattr(mail_providers, "send", lambda provider, mail: (_ for _ in ()).throw(ProviderError("từ chối")))
    assert confirm(prepare().json()).status_code == 502
    assert sent_file()["sent"] == {}
    restart()
    monkeypatch.setattr(mail_providers, "send", lambda provider, mail: on.sent.append((provider.id, mail)))
    assert confirm(prepare().json()).status_code == 200


def test_guard_entries_older_than_24_hours_are_pruned(on):
    assert confirm(prepare().json()).status_code == 200
    [digest] = sent_file()["sent"]
    old = mail_send.time.time() - mail_send.DUPLICATE_WINDOW - 1
    other = "a" * 64
    mail_send.SENT_FILE.write_text(json.dumps({"version": 1, "sent": {digest: old, other: old}}), encoding="utf-8")
    restart()
    assert confirm(prepare().json()).status_code == 200  # 24 hours later the same mail may go again
    entries = sent_file()["sent"]
    assert list(entries) == [digest] and entries[digest] > old and len(on.sent) == 2


@pytest.mark.parametrize("content", [
    "{không phải json", "", "[]", '{"sent": []}', '{"version": 1}',
    '{"sent": {"xyz": 1, "' + "b" * 64 + '": "abc", "' + "c" * 64 + '": true, "' + "d" * 64 + '": NaN}}',
])
def test_corrupt_guard_file_is_logged_and_does_not_block_sending(on, caplog, content):
    mail_send.SENT_FILE.write_text(content, encoding="utf-8")
    with caplog.at_level("WARNING", logger=mail_send.__name__):
        assert confirm(prepare().json()).status_code == 200
    assert "student_mail_sent_file" in caplog.text
    assert len(sent_file()["sent"]) == 1  # rewritten as a valid file with only the new entry


def test_unreadable_and_unwritable_guard_file_does_not_block_sending(on, caplog):
    mail_send.SENT_FILE.mkdir()  # a directory: reading and replacing both fail
    with caplog.at_level("WARNING", logger=mail_send.__name__):
        assert confirm(prepare().json()).status_code == 200
        assert confirm(prepare().json()).status_code == 409  # the in-RAM guard still works in this run
    assert "student_mail_sent_file_unusable" in caplog.text and "student_mail_sent_file_write_failed" in caplog.text
    assert len(on.sent) == 1


def test_guard_file_holds_no_mail_content(on):
    plan = prepare(attachments=[{"name": "don-xin.jpg", "content_type": "image/jpeg", "data": b64(JPEG)}]).json()
    assert confirm(plan).status_code == 200
    text = mail_send.SENT_FILE.read_text(encoding="utf-8")
    data = json.loads(text)
    assert set(data) == {"version", "sent"} and len(data["sent"]) == 1
    [(digest, moment)] = data["sent"].items()
    assert len(digest) == 64 and int(digest, 16) >= 0 and isinstance(moment, float)
    assert abs(moment - mail_send.time.time()) < 60  # wall-clock UTC seconds, not a monotonic reading
    for secret in (ACCOUNT, plan["to"], "hust", plan["subject"], "don-xin", plan["body"][:20]):
        assert secret not in text
    assert [path.name for path in mail_send.SENT_FILE.parent.iterdir() if path.name.startswith("student-mail")] == [
        "student-mail-sent.json"]  # no temp file left behind


@pytest.mark.parametrize("reply, expired", [(FakeResponse(400, {"error": "invalid_grant"}), True),
                                            (FakeResponse(503), False)])
def test_a_dead_session_is_remembered_as_expired_until_reconnect_or_remove(monkeypatch, tmp_path, reply, expired):
    """The connections page keeps an expired mailbox under «Của bạn» with «Kết nối lại»; an outage is not expired."""
    monkeypatch.setattr(mail_providers, "HOME", tmp_path)
    gmail = mail_providers.get("gmail")
    monkeypatch.setattr(type(gmail), "client", lambda self: {"client_id": "id", "client_secret": "secret"})
    local_secrets.save(gmail.token_file, {"refresh_token": "R", "access_token": "A", "expires_at": 0, "account": ACCOUNT})
    monkeypatch.setattr(mail_providers, "http", SimpleNamespace(post=lambda *a, **k: reply))
    mail_providers.check_session(gmail)
    state = mail_providers.status(gmail)
    assert (state["connected"], state["expired"]) == (not expired, expired)
    mail_providers.disconnect(gmail)
    assert mail_providers.status(gmail)["expired"] is False
