"""Whether a message reads as a standalone knowledge question, in code (chat/route_hint.py: the skill hint for one)."""
from __future__ import annotations

import re
import unicodedata

from app.core.chat import follow_up
from app.core.tasks import intents as task_intents
from app.core.routing_text import fold, looks_like_question, rule_text


# A request worded as a question ("Bạn có thể tạo lịch … không?", "Mình muốn đăng ký lớp … được không?",
# "Tối nay mình rảnh lúc nào?"): is_task calls it a question, so the gate must look for the action itself.
# The words are matched with their diacritics: folded, "đổi" is also "đối" ("đối với"), "hủy" is "huy", "bạn" is
# "bản"/"bàn", which sent regulation questions ("quy định đối với sinh viên…") to the intent model. Folded forms
# are used only for a message typed without diacritics.
_TASK_VERB = (r"\b(?:thêm|tạo|xóa|xoá|nhắc|báo|đặt lịch|đăng ký|đăng kí|hủy|huỷ|đổi|chuyển|cập nhật|ghi|rút|"
              r"lưu (?:lại|vào|điểm|tín chỉ))\b")
_ASKED_OF_APP = r"\b(?:bạn|có thể|giúp|nhờ|làm ơn|được không|được ko|nhé)\b"
_SPEAKER = r"\b(?:tôi|mình|em|tui|tớ)\b"
_OWN_TIME = r"\b(?:rảnh|có hẹn|bận gì|lịch của)\b"


def asks_for_action(text: str) -> bool:
    unaccented = fold(text) == text.lower()
    value = rule_text(text) if unaccented else " ".join(unicodedata.normalize("NFC", text.lower()).split())
    verb, asked, speaker, own_time = ((fold(pattern) for pattern in (_TASK_VERB, _ASKED_OF_APP, _SPEAKER, _OWN_TIME))
                                      if unaccented else (_TASK_VERB, _ASKED_OF_APP, _SPEAKER, _OWN_TIME))
    if re.search(verb, value) and (re.search(asked, value) or re.search(speaker, value)):
        return True
    return bool(re.search(speaker, value) and re.search(own_time, value))


def plain_question(text: str) -> bool:
    """A standalone knowledge question: what the intent model would call advisory with no rewrite."""
    return (looks_like_question(text) and not task_intents.is_task(text) and not asks_for_action(text)
            and not follow_up.is_follow_up(text))
