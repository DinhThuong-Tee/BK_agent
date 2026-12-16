"""Review 2026-11-18 fixes in student mail sending and the procedures table. No network: providers are faked."""

import base64
import email
import email.policy
from datetime import timedelta
from types import SimpleNamespace

import pytest
import requests
from urllib3.exceptions import MaxRetryError, NameResolutionError, NewConnectionError, ProtocolError

from app.core import local_secrets
from app.skill_runtime.student_requests import mail_providers, mail_send, procedures, student_requests
from app.skill_runtime.student_requests.mail_providers import Outgoing, ProviderError
from tests.student_requests.test_student_mail_send import ACCOUNT, FakeResponse, clean_state, confirm, on, prepare  # noqa: F401

MAIL = Outgoing(ACCOUNT, "dat.nguyenquoc@hust.edu.vn", "[Rút học phần] 1 – A", "Nội dung")


@pytest.fixture
def gmail(monkeypatch, tmp_path):
    monkeypatch.setattr(mail_providers, "ROOT", tmp_path)
    monkeypatch.setattr(mail_providers.Gmail, "client", lambda self: {"client_id": "c", "client_secret": "s"})
    provider = mail_providers.get("gmail")
    local_secrets.save(provider.token_file, {"refresh_token": "R", "access_token": "A", "expires_at": 9e12, "account": ACCOUNT})
    return provider


def fake_http(monkeypatch, outcome):
    calls = []

    def post(url, **kwargs):
        calls.append(url)
        result = outcome(url) if callable(outcome) else outcome
        if isinstance(result, BaseException):
            raise result
        return result
    monkeypatch.setattr(mail_providers, "http", SimpleNamespace(post=post))
    return calls


def send_error(provider):
    with pytest.raises(ProviderError) as error:
        mail_providers.send(provider, MAIL)
    return error.value


# F094: failures before the network call are certain "not sent".

def test_failure_before_the_request_is_not_uncertain(monkeypatch, gmail):
    calls = fake_http(monkeypatch, FakeResponse(202))
    monkeypatch.setattr(mail_providers.local_secrets, "load", lambda path: (_ for _ in ()).throw(OSError("DPAPI")))
    error = send_error(gmail)
    assert not error.uncertain and "chưa được gửi" in str(error) and calls == []


def test_odd_expires_in_on_refresh_is_not_uncertain(monkeypatch, gmail):
    local_secrets.save(gmail.token_file, {"refresh_token": "R", "account": ACCOUNT})
    fake_http(monkeypatch, FakeResponse(200, {"access_token": "B", "expires_in": "soon"}))
    assert not send_error(gmail).uncertain


# F015: no connection opened means the mail certainly did not go; a broken connection may have sent it.

def dns_failure():
    reason = NameResolutionError("gmail.googleapis.com", None, OSError("getaddrinfo failed"))
    return requests.ConnectionError(MaxRetryError(None, "/gmail/v1/users/me/messages/send", reason))


@pytest.mark.parametrize("outcome, uncertain", [
    (dns_failure(), False),
    (requests.ConnectionError(MaxRetryError(None, "/", NewConnectionError(None, "refused"))), False),
    (requests.ConnectionError(ProtocolError("Connection aborted.", ConnectionResetError())), True),
])
def test_offline_is_certain_but_a_reset_is_not(monkeypatch, gmail, outcome, uncertain):
    fake_http(monkeypatch, outcome)
    assert send_error(gmail).uncertain is uncertain


# F113 / F052: only 4xx is "certainly not sent"; 401 alone asks to reconnect (Gmail answers 200 on success).

@pytest.mark.parametrize("status, reconnect, uncertain", [
    (202, False, True), (201, False, True), (302, False, True), (500, False, True),
    (401, True, False), (403, False, False), (429, False, False), (400, False, False),
])
def test_send_status_codes(monkeypatch, gmail, status, reconnect, uncertain):
    fake_http(monkeypatch, FakeResponse(status))
    error = send_error(gmail)
    assert (error.reconnect, error.uncertain) == (reconnect, uncertain)


# F014: a passing outage at the token endpoint keeps the stored session.

@pytest.mark.parametrize("reply, kept", [
    (FakeResponse(503), True), (FakeResponse(429), True), (FakeResponse(400, {"error": "invalid_client"}), True),
    (FakeResponse(400, {"error": "invalid_grant"}), False),
])
def test_only_a_dead_grant_forgets_the_session(monkeypatch, gmail, reply, kept):
    local_secrets.save(gmail.token_file, {"refresh_token": "R", "account": ACCOUNT})
    calls = fake_http(monkeypatch, reply)
    error = send_error(gmail)
    assert gmail.token_file.exists() is kept and error.reconnect is (not kept) and not error.uncertain
    assert calls == ["https://oauth2.googleapis.com/token"]  # nothing sent


# F051: a disconnect during a token refresh is not undone by the refresh.

def test_disconnect_during_refresh_does_not_bring_the_token_back(monkeypatch, gmail):
    local_secrets.save(gmail.token_file, {"refresh_token": "R", "account": ACCOUNT})

    def reply(url):
        if "oauth2.googleapis.com" in url:
            mail_providers.disconnect(gmail)  # the student presses «Ngắt kết nối» meanwhile
            return FakeResponse(200, {"access_token": "B", "expires_in": 3600})
        return FakeResponse(200)
    calls = fake_http(monkeypatch, reply)
    error = send_error(gmail)
    assert not gmail.token_file.exists() and error.reconnect and not error.uncertain
    assert len(calls) == 1  # the mail was not sent


# F049: a line separator in a header field neither breaks the message nor counts as "maybe sent".

def test_unicode_line_breaks_in_the_subject_are_flattened():
    mail = Outgoing(ACCOUNT, "dat.nguyenquoc@hust.edu.vn", "[Rút học phần] 1 Bcc: x@evil.com  – A\x0b", "Nội dung")
    parsed = email.message_from_bytes(base64.urlsafe_b64decode(mail_providers.gmail_payload(mail)["raw"]),
                                      policy=email.policy.default)
    assert parsed["Subject"] == "[Rút học phần] 1 Bcc: x@evil.com – A" and parsed["Bcc"] is None


def test_the_draft_subject_has_no_line_separators():
    from tests.student_requests.test_student_requests_api import CASES
    fields = {**CASES["course_withdrawal"][0], "full_name": "Nguyễn Văn A"}
    draft = student_requests.build_draft("course_withdrawal", fields)
    assert " " not in draft["subject"] and " " not in draft["subject"] and "Nguyễn Văn A" in draft["subject"]


# F096: the sender is part of the duplicate check.

def test_same_mail_from_another_account_is_not_a_duplicate(on):
    assert confirm(prepare().json()).status_code == 200
    on.account["value"] = "other.student@sis.hust.edu.vn"
    assert confirm(prepare().json()).status_code == 200
    assert [mail.sender for _, mail in on.sent] == [ACCOUNT, "other.student@sis.hust.edu.vn"]


# F115: the receipt time is the app's local time (UTC+7), not the machine's.

def test_receipt_uses_local_time(on, monkeypatch):
    from datetime import datetime, timezone
    moment = datetime(2026, 11, 18, 23, 30, tzinfo=timezone.utc)
    monkeypatch.setattr(mail_send, "now_local", lambda: moment.astimezone(timezone(timedelta(hours=7))))
    assert confirm(prepare().json()).json()["sent_at"] == "06:30 19/11/2026"


# F053: a broken front matter is a data error, not a crash.

@pytest.mark.parametrize("text", [
    "---\ntitle: [unclosed\n---\n| 1 | a | b | c | d |\n",
    "---\n- just\n- a list\n---\n| 1 | a | b | c | d |\n",
    "---\ntitle: no closing marker\n",
])
def test_broken_front_matter_is_a_procedure_data_error(text):
    with pytest.raises(procedures.ProcedureDataError):
        procedures.parse_table(text)
