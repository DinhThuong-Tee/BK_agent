"""A free message (docs/agent_main_path_plan.md 5h): the student's own email, drafted with the assistant on a card.

prepare-message binds what the card shows (one address of any domain, no attachments); confirm sends exactly that, once,
with the same rate limits and duplicate guard as a template mail. The agent tool only opens the card.
"""
from __future__ import annotations

import pytest

from app.skill_runtime.student_requests import mail_send, message_rules
from tests.student_requests.test_student_mail_send import ACCOUNT, clean_state, client, confirm, on, prepare  # noqa: F401 - fixtures

MESSAGE = {"to": "an.nguyenvan@hust.edu.vn", "subject": "Xin hẹn gặp trao đổi đồ án",
           "body": "Kính gửi thầy,\n\nEm xin phép hẹn gặp thầy chiều thứ 5.\n\nEm cảm ơn thầy."}


def prepare_message(**changes):
    return client().post("/v1/student-requests/mail/prepare-message",
                         json={**MESSAGE, "provider": "gmail", **changes})


def test_off_by_default():
    assert prepare_message().status_code == 403


def test_prepare_binds_the_message_and_confirm_sends_exactly_that(on):
    plan = prepare_message().json()
    assert (plan["to"], plan["subject"], plan["body"]) == (MESSAGE["to"], MESSAGE["subject"], MESSAGE["body"])
    assert plan["from"] == ACCOUNT and plan["attachments"] == [] and "do bạn soạn" in plan["summary"]
    assert "nội bộ HUST" in plan["summary"] and "warning" not in plan
    assert on.sent == []  # preparing never sends
    receipt = confirm(plan)
    assert receipt.status_code == 200
    [(provider, mail)] = on.sent
    assert (provider, mail.sender, mail.to, mail.subject, mail.body, mail.attachments) == (
        "gmail", ACCOUNT, MESSAGE["to"], MESSAGE["subject"], MESSAGE["body"], ())
    assert confirm(plan).status_code == 404  # used once


def test_a_subdomain_of_the_school_is_a_recipient(on):
    assert prepare_message(to="phongdaotao@sis.hust.edu.vn").status_code == 200


def test_any_address_is_a_recipient_and_one_outside_the_school_is_flagged(on, monkeypatch):
    # Owner, 2026-12-04: a free message may go to anyone (sent from Gmail).
    monkeypatch.setattr(mail_send, "recipient_allowlist", lambda: [])
    plan = prepare_message(to="ban.than@gmail.com").json()
    assert "ngoài HUST" in plan["summary"] and "không thuộc email của Trường" in plan["warning"]
    assert confirm(plan).status_code == 200 and on.sent[0][1].to == "ban.than@gmail.com"


def test_a_personal_sender_gets_no_school_warning_on_a_free_message(on):
    on.account["value"] = "sv@gmail.com"
    assert "warning" not in prepare_message().json()


@pytest.mark.parametrize("to", ["khong-phai-dia-chi", "a@b", "a@hust.edu.vn, b@hust.edu.vn", "a@hust.edu.vn;b@x.com",
                                "Thầy An <an@hust.edu.vn>", "an@hust.edu.vn\nBcc: x@y.z", "a b@hust.edu.vn"])
def test_only_one_plain_address_is_a_recipient(on, to):
    response = prepare_message(to=to)
    assert response.status_code == 422 and mail_send.plans == {}


@pytest.mark.parametrize("extra", [{"cc": "b@hust.edu.vn"}, {"attachments": []}, {"template_id": "leave"}])
def test_unknown_keys_are_refused(on, extra):
    assert prepare_message(**extra).status_code == 422


def test_the_subject_is_one_line_and_empty_parts_are_refused(on):
    plan = prepare_message(subject="Xin hẹn\r\nBcc: x@evil.com").json()
    assert plan["subject"] == "Xin hẹn Bcc: x@evil.com"
    assert prepare_message(subject="   ").status_code == 422
    assert prepare_message(body="\n \n").status_code == 422
    assert prepare_message(body="x" * (message_rules.MAX_BODY + 1)).status_code == 422


def test_a_wrong_nonce_is_refused_and_nothing_is_sent(on):
    plan = prepare_message().json()
    response = client().post("/v1/student-requests/mail/confirm", json={"plan_id": plan["plan_id"], "nonce": "x"})
    assert response.status_code == 403 and on.sent == []


def test_the_same_message_is_not_sent_twice(on):
    assert confirm(prepare_message().json()).status_code == 200
    assert confirm(prepare_message().json()).status_code == 409
    assert len(on.sent) == 1


def test_free_messages_share_the_rate_limit_with_template_mails(on):
    for index in range(3):
        assert confirm(prepare_message(body=f"Nội dung {index}").json()).status_code == 200
    assert confirm(prepare().json()).status_code == 429


def test_a_free_message_is_not_held_to_the_procedures_table(on, monkeypatch):
    monkeypatch.setattr(mail_send, "recipient_allowlist", lambda: [])
    assert confirm(prepare_message().json()).status_code == 200


def test_rules():
    assert message_rules.school_recipient("x@hust.edu.vn") and message_rules.school_recipient("x@sis.hust.edu.vn")
    assert not message_rules.school_recipient("x@hust.edu.vn.") and not message_rules.school_recipient("x@edu.vn")
    assert message_rules.valid_recipient("x@gmail.com") and not message_rules.school_recipient("x@gmail.com")
    assert not message_rules.valid_recipient("x@gmail.com\n")
    assert message_rules.addresses_in("gửi thầy An.Nguyen@hust.edu.vn.") == {"an.nguyen@hust.edu.vn"}
    assert message_rules.clean_body("a  \r\nb\x07\r\n\r\n") == "a\nb"
