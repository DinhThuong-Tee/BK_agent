"""Shared text rules for the keyword routing layers (they give the agent loop its skill hint).

Messages are folded (lower case, no diacritics, đ -> d) so typed and accented Vietnamese match. Folding makes
unrelated words collide, so the rules match whole words and handle the known collisions:
"đào tạo" (training) is not the verb "tạo", "thứ 2" (weekday) is not "thư" (letter), "điện thoại" is not
"điền" (fill in). Measured by evals/routing/keyword_cases.jsonl via scripts/eval_routing_keywords.py.
"""
from __future__ import annotations

import re
import unicodedata


def fold(text: str) -> str:
    """Lower case without diacritics; 'đ' becomes 'd'."""
    value = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(char for char in value if unicodedata.category(char) != "Mn")


# Verbs that fold to "don" like "đơn" (an application form): đón (pick up), dọn (tidy up). Read before folding.
_DON_VERBS = re.compile(r"\b(đón|dọn)\b")
# The same verbs and noun phrases typed without accents, recognised by the word that follows.
_DON_FOLDED = (
    (r"\bdon gian\b", "dongian"),                            # đơn giản (simple)
    (r"\bdon vi\b", "donvi"),                                # đơn vị (unit)
    (r"\bdon (?=(?:em|con|ban|me|bo|ba|chi|anh|ong|be|khach|nguoi)\b)", "donpickup "),   # đón em gái…
    (r"\bdon (?=(?:phong|nha|dep|do|ve sinh|ktx|ky tuc xa)\b)", "donclean "),              # dọn phòng…
)


def rule_text(text: str) -> str:
    """Folded text with collisions removed, ready for whole-word rules."""
    accented = _DON_VERBS.sub(lambda match: "donpickup" if match[1] == "đón" else "donclean",
                              unicodedata.normalize("NFC", text.lower()))
    value = re.sub(r"\s+", " ", fold(accented)).strip()
    for pattern, replacement in _DON_FOLDED:
        value = re.sub(pattern, replacement, value)
    # Chat abbreviations students type.
    for short, full in (("mk", "minh"), ("ko", "khong"), ("k", "khong"), ("dc", "duoc"), ("lm", "lam"), ("gg", "google")):
        value = re.sub(rf"\b{short}\b", full, value)
    # "đk" is both "đăng ký" and "điều kiện"; it is "đăng ký" only before a helper word or a class/course.
    value = re.sub(r"\bdk\b(?= (?:giup|ho|cho|lop|mon|hoc phan|hp|them|lai|\d))", "dang ky", value)
    value = re.sub(r"\blien ket\b", "ket noi", value)        # liên kết = kết nối
    value = re.sub(r"\btinh trang\b", "trang thai", value)
    value = re.sub(r"\s+(?:vay|va|a|nhi|ha|the|ta)\s*([.!?…]*)$", r"\1", value)  # chat particles at the end
    # Noun phrases whose folded words look like command verbs.
    value = re.sub(r"\bdao tao\b", "daotao", value)          # đào tạo (training), not tạo (create)
    value = re.sub(r"\bdien thoai\b", "dienthoai", value)    # điện thoại, not điền (fill in)
    value = re.sub(r"\bthu (?=(?:[2-7]|hai|ba|tu|nam|sau|bay)\b)", "thu_weekday ", value)  # thứ 2.., not thư
    return value


def command_text(text: str) -> str:
    """``rule_text`` without trailing punctuation: what the keyword routes match on."""
    return re.sub(r"[\s.!?…]+$", "", rule_text(text))


_POLITE_END = (r"\s*\b(?:duoc khong|duoc chu|nhe ban|nhe|nha|(?:giup|ho) (?:toi|minh|em)|"
               r"(?:viet |soan )?ho (?:nhe|nha))\s*$")
_IMPERATIVE_START = (r"^(?:(?:hay|vui long|lam on|giup (?:toi|minh|em)|cho (?:toi|minh|em)|nho(?: (?:ban|anh|chi))?|ban oi)\s+)*"
                     r"(?:nhac|tao|lap|them|dat|len|xoa|doi|chuyen|huy|dang ky|soan|viet|draft|dien|ghi nhan|ghi lai|luu|"
                     r"cap nhat|ket noi|ngat|mo|bat|tat|go|upload|tai len|"
                     r"liet ke|quan ly|doc lich|xem lich)\b")
_QUESTION_START = (r"^(?:cho (?:toi|minh|em) hoi|xin hoi|cach|lam sao|lam the nao|huong dan|tai sao|vi sao|"
                   r"khi nao|bao gio|o dau|co phai|co duoc|co can|co bi|co the|ai|bao nhieu|nhu the nao|the nao)\b")
_QUESTION_ANYWHERE = (r"\b(?:la gi|nhu the nao|the nao|o dau|bao nhieu|bao lau|khi nao|bao gio|tai sao|vi sao|"
                      r"nhung gi|co phai|gi(?! do\b))\b")
_QUESTION_END = r"\b(?:khong|chua|nao|sao|khong a|chua a)$"
STRONG_QUESTION = r"\b(?:o dau|the nao|nhu the nao|la gi|tai sao|vi sao|bao nhieu|bao lau|khi nao|bao gio)\b|^(?:cach|lam sao|huong dan)\b"


def starts_with_command(text: str) -> bool:
    """The message opens with an instruction verb ('Nhắc mình…', 'Hãy tạo…', 'Nhờ bạn viết…')."""
    return bool(re.search(_IMPERATIVE_START, rule_text(text)))


def is_polite_request(text: str) -> bool:
    """'Đặt lịch họp 9h được không', 'Nhắc mình nộp học phí nhé': requests worded softly, not questions."""
    value = re.sub(r"[\s.!?…]+$", "", rule_text(text))
    return bool(re.search(_IMPERATIVE_START, value) and re.search(_POLITE_END, value))


def looks_like_question(text: str) -> bool:
    """True when the message asks for knowledge rather than telling the app to do something."""
    value = re.sub(r"[\s.!?…]+$", "", rule_text(text))
    if is_polite_request(text):
        value = re.sub(_POLITE_END, "", value)
        return bool(re.search(STRONG_QUESTION, value))
    if "?" in text:
        return True
    return bool(re.search(_QUESTION_START, value) or re.search(_QUESTION_ANYWHERE, value)
                or re.search(_QUESTION_END, value))


def has_strong_question(text: str) -> bool:
    """Question words that override even an explicit command shape ('Xem lịch học ở đâu')."""
    return bool(re.search(STRONG_QUESTION, rule_text(text)))
