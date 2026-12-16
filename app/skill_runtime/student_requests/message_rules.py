"""Rules of a free message (docs/agent_main_path_plan.md 5h): an email the student writes with the assistant.

Used by two sides that never meet: the agent tool `compose_message` (agent_tools.py) uses them to decide what it may
fill in on the card, and mail_send.py checks the reviewed message again before binding it. The recipient is one
plain address, of the school or not (owner, 2026-12-04: any address, from Outlook or Gmail); an address outside
hust.edu.vn is flagged on the card and in the plan. No CC, no attachments. This module sends nothing and imports no
mail module.
"""
from __future__ import annotations

import re

SCHOOL_DOMAIN = "hust.edu.vn"
MAX_ADDRESS = 254
MAX_SUBJECT = 200
MAX_BODY = 8000
# One plain address: no display name, no list, no spaces; the domain is checked separately.
ADDRESS = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def valid_recipient(address: str) -> bool:
    """One plain address: no display name, no list, no spaces or line breaks."""
    address = str(address or "")
    return len(address) <= MAX_ADDRESS and bool(ADDRESS.fullmatch(address))


def school_recipient(address: str) -> bool:
    """One plain address whose domain is hust.edu.vn or one of its subdomains (shown as «nội bộ HUST»)."""
    address = str(address or "").strip()
    if not valid_recipient(address):
        return False
    domain = address.rsplit("@", 1)[1].lower()
    return domain == SCHOOL_DOMAIN or domain.endswith("." + SCHOOL_DOMAIN)


def addresses_in(text: str) -> set[str]:
    """The addresses written in a text, lower-cased (to compare with what the model proposes)."""
    return {match.group(0).rstrip(".").lower() for match in ADDRESS.finditer(str(text or ""))}


def clean_subject(subject: str) -> str:
    """One line: control characters and line breaks become spaces (a header cannot be split)."""
    return " ".join(CONTROL.sub(" ", str(subject or "")).replace("\r", " ").replace("\n", " ").split())


def clean_body(body: str) -> str:
    """Line breaks kept (as \\n), other control characters removed, trailing spaces trimmed."""
    text = CONTROL.sub("", str(body or "").replace("\r\n", "\n").replace("\r", "\n"))
    return "\n".join(line.rstrip() for line in text.split("\n")).strip()


def checked(to: str, subject: str, body: str) -> tuple[str, str, str]:
    """The message as it may be sent, or ValueError with the reason in Vietnamese."""
    to = str(to or "").strip()
    if not valid_recipient(to):
        raise ValueError("Người nhận phải là đúng một địa chỉ email, ví dụ ten@gmail.com hoặc ten.ho@hust.edu.vn.")
    subject, body = clean_subject(subject), clean_body(body)
    if not subject:
        raise ValueError("Thư cần có tiêu đề.")
    if len(subject) > MAX_SUBJECT:
        raise ValueError(f"Tiêu đề dài quá {MAX_SUBJECT} ký tự.")
    if not body:
        raise ValueError("Thư cần có nội dung.")
    if len(body) > MAX_BODY:
        raise ValueError(f"Nội dung dài quá {MAX_BODY:,} ký tự.".replace(",", "."))
    return to, subject, body
