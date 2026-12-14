"""A password typed into the chat is refused and hidden, also when words name the account (CON-08).

"Mật khẩu Gmail là abc123" slipped past both rules, which required ":"/"="/"là" right after the keyword.
A question about passwords must still reach the regulations answer.
"""
import pytest

from app.core import pii
from app.core.tasks.task_agent import credential_refusal

GIVEN = [
    "mật khẩu: abc12345",
    "password=Secret123",
    "Mật khẩu Gmail là abc123, kết nối đi",
    "mật khẩu tài khoản QLĐT: hoa hong 99",
    "mat khau email truong la Abc@2026",
    "Password of my account is hunter22",
]
ASKED = [
    "Mật khẩu mặc định của tài khoản QLĐT là gì?",
    "mat khau email truong la gi",
    "Quên mật khẩu tài khoản Office 365 thì làm sao?",
    "Mật khẩu QLĐT là mã sinh viên đúng không?",
    "mật khẩu phải có ít nhất mấy ký tự",
    "Mật khẩu wifi của thư viện là bao nhiêu?",
]


@pytest.mark.parametrize("text", GIVEN)
def test_a_given_password_is_refused_and_hidden(text):
    refused = credential_refusal(text)
    assert refused is not None and refused.task_status == "authentication_required"
    secret = text.split()[-1] if "kết nối" not in text else "abc123"
    redacted = pii.redact_user_text(text)
    assert "[bí mật đã che]" in redacted
    assert secret.strip(",") not in redacted


@pytest.mark.parametrize("text", ASKED)
def test_a_question_about_passwords_is_not_refused(text):
    assert credential_refusal(text) is None


def test_the_account_words_stay_visible():
    assert pii.redact_user_text("Mật khẩu Gmail là abc123") == "Mật khẩu Gmail là [bí mật đã che]"
