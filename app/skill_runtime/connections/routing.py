"""Keyword route: managing the app's own connections (Google Calendar, Telegram) from the chat.

Moved from builtin_skills.management_skill (first rule); measured by evals/routing/*.jsonl.
"""
from __future__ import annotations

import re

from app.core.chat.dispatcher import manager_reply
from app.core.routing_text import command_text, looks_like_question
from app.core.skills.api import Match, Turn

GENERIC_TAIL = (r"(?:\s*(?:hien tai|hien co|dang co|cua (?:toi|minh|em|tai khoan|app|ung dung)|"
                r"dich vu|nao|chua|khong|the nao|roi))*\s*")
STATUS = (r"\b(?:ngat|huy|kiem tra|trang thai|quan ly|danh sach|liet ke|da ket noi|dang ket noi|"
          r"con ket noi|ket noi chua|co ket noi|xem)\b")
OTHER_OBJECT = r"\b(?:wifi|internet|mang|may in|doanh nghiep|ho so|cuu sinh vien)\b"
# The message must be about the link itself: "Xem lịch Google ngày mai" or "Hủy sự kiện trên Google Calendar"
# name a service and a status verb but ask for calendar work, which the TaskAgent does.
CONNECTION_WORD = r"\b(?:ket noi|lien ket|dang nhap|dang xuat|tai khoan|trang thai)\b"


# "Kết nối Gmail": the mailbox that sends student requests, not Google Calendar (T-REQ-N4 got the Calendar sentence).
MAILBOX = r"^(?:(?:giup|hay|cho)\s+(?:toi|minh|em)?\s*)?(?:ket noi|dang nhap)\s+(?:hop thu|gmail|outlook|email|e-mail|mail)\b"


def match(turn: Turn) -> Match | None:
    value = command_text(turn.question)
    if re.search(MAILBOX, value) and not looks_like_question(turn.question) and not re.search(r"\btruong\b", value):
        return Match("connections", "mailbox")
    # The app's own services. A status question ("Telegram đã kết nối chưa") still counts.
    service = (re.search(r"\b(?:google|telegram|calendar)\b", value)
               or re.search(r"\b(?:app|ung dung)\b.*\bket noi\b|\bket noi\b.*\b(?:app|ung dung)\b", value))
    # "kết nối" with nothing else after it, or only "của tài khoản / hiện tại / dịch vụ…": the app's connections.
    tail = re.search(r"\bket noi\b(.*)$", value)
    generic = tail and re.fullmatch(GENERIC_TAIL, tail.group(1))
    # "Kết nối tài khoản Google Calendar vào app": linking Google is done on the connections card. Telegram is
    # paired by ID through the TaskAgent ("Kết nối Telegram cho mình với" stays a task).
    if (re.search(r"^(?:(?:hay|giup (?:toi|minh|em)|cho (?:toi|minh|em))\s+)*ket noi (?:tai khoan )?google\b", value)
            and not looks_like_question(turn.question)):
        return Match("connections", "connections")
    if ((re.search(r"\bket noi\b", value) or service) and (service or generic)
            and re.search(STATUS, value) and re.search(CONNECTION_WORD, value) and not re.search(OTHER_OBJECT, value)):
        return Match("connections", "connections")
    return None


def respond(turn: Turn, found: Match):
    result = manager_reply("connections", "connections")
    if found.label == "mailbox":
        from app.core.settings import settings
        text = ("Hộp thư Gmail dùng để gửi đơn/email bạn soạn trong app. Kết nối ở trang Kết nối, mục Hộp thư; "
                "app chỉ xin quyền gửi thư, không đọc hộp thư. Không nhập mật khẩu vào chat."
                if settings.student_mail_send_enabled else
                "Ứng dụng đang tắt chức năng gửi thư, nên chưa kết nối hộp thư Gmail được. Đơn và email bạn soạn "
                "vẫn có nút «Mở ứng dụng email» để tự gửi từ hộp thư của bạn.")
        result = result.model_copy(update={"answer": text})
    return result
