"""Remove personal data from user supplied text before external model calls.

The student's own name is not hidden (owner, 2026-12-03, so the agent's memory can keep a full name): a name the
student gives about themselves ("tôi là Đỗ Văn Thượng", "tên mình là …") stays, and so do the names in
``own_names`` (set for a chat turn from «Cá nhân hóa» and the memory's USER.md, ``memory.store.own_names``). Other
people's names (a lecturer, "họ tên: …" in a form, a contact) are still hidden.
"""
from __future__ import annotations

import re
from contextvars import ContextVar


_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<!\w)(?:\+?84(?:[\s().-]*0)?|0)(?:[\s().-]*\d){9,10}(?!\w)")
_LONG_ID = re.compile(r"(?<!\w)\d{8,12}(?!\w)")
_CREDENTIAL = re.compile(
    r"(?i)\b(token|api[_ -]?key|secret|otp)"
    r"(\s*(?::|=|là|la|is)\s*)(\S+)"
)
# A password may contain spaces ("mật khẩu là hoa hong 99"): hide it up to the end of the line or a ";".
# Up to three words may name the account between the keyword and "là"/":" ("Mật khẩu Gmail là abc123",
# "mật khẩu tài khoản QLĐT: x"); before, those words let the password through both this rule and the chat refusal.
# A question about passwords ("mật khẩu mặc định là gì") is not a password.
_QUESTION_WORD = r"(?:gì|gi|bao nhiêu|bao nhieu|sao|thế nào|the nao|như thế nào|nhu the nao|ai|đâu|dau|mấy|may|gồm|gom)\b"
_PASSWORD = re.compile(
    r"(?i)\b((?:mật khẩu|mat khau|password|passwd)(?:\s+[^\s:=,;.?!]+){0,3}?)"
    r"(\s*[:=]\s*|\s+(?:là|la|is)\s+)"
    rf"(?!{_QUESTION_WORD})([^\n;]*[^\s;])")


def mentions_password(text: str) -> bool:
    """True when the text gives a password ("Mật khẩu Gmail là abc123"), not when it asks about one
    ("mật khẩu QLĐT là mã sinh viên đúng không?")."""
    return any(not match.group(3).rstrip().endswith("?") for match in _PASSWORD.finditer(text or ""))
def contains_secret(text: str) -> bool:
    """True when the text gives a password, an OTP, a token or an API key: never kept in the agent's memory."""
    text = text or ""
    return (mentions_password(text) or bool(_CREDENTIAL.search(text)) or bool(_BARE_TOKEN.search(text)))


_BARE_TOKEN = re.compile(r"(?<!\w)(?:\d{5,20}:[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9_]{12,})(?!\w)")
_NAMED_CONTACT = re.compile(r"(?i)(chuyên viên|người liên hệ)\s+[^,.;|\n)]+")
_SURNAMES = (
    "Nguyễn|Trần|Lê|Phạm|Hoàng|Huỳnh|Phan|Vũ|Võ|Đặng|Bùi|Đỗ|Hồ|Ngô|Dương|Trịnh|Đinh|Lương|Đoàn|Trương|Vương|"
    "Tạ|Tô|Kiều|Quách|Lưu|Tăng|Triệu|Phùng|Khổng|Hứa|Mạc|Nông|Chu|Lại|Lục|Nghiêm|Thân|Diệp|Đàm|Doãn|Khúc"
)  # place-name look-alikes (Hà, Giang, Cao, Thái, Lâm, Mai, Kim) stay out; the cued rule below covers them
_NAME_WORD = r"[A-ZÀ-ỴĐ][a-zà-ỹđ]+"
_PERSON_NAME = re.compile(rf"\b(?:{_SURNAMES})(?:\s+{_NAME_WORD}){{1,4}}\b")
# "em là Hà Thu Trang", "tên mình là trịnh văn hùng", "họ tên: Mai Anh": the cue marks a name of any surname,
# or a known surname in lower case. The cue itself stays so the model still reads the sentence.
_CUED_NAME = re.compile(
    r"(?i:(\b(?:(?:em|tôi|mình|tớ|con|cháu)\s+(?:tên\s+)?là|tên\s+(?:của\s+)?(?:em|tôi|mình|tớ)?\s*(?:là|:)"
    r"|họ\s+(?:và\s+)?tên\s*(?:là|:)?)\s+))"
    rf"(?:{_NAME_WORD}(?:\s+{_NAME_WORD}){{1,4}}|(?i:{_SURNAMES})(?:\s+[a-zà-ỹđ]+){{1,3}})\b"
)
# Printed documents (a transcript, a form) write names in capitals: "Sinh viên NGUYỄN VĂN AN".
_UPPER_NAME_WORD = r"[A-ZÀ-ỴĐ]{1,7}"
_PERSON_NAME_UPPER = re.compile(rf"\b(?:{_SURNAMES.upper()})(?:\s+{_UPPER_NAME_WORD}){{1,4}}\b")
# "chị Mai Anh", "thầy Hà Văn Long": a form of address before two to four capitalised words names a person whatever
# the surname. "bạn"/"em" stay out ("các bạn Bách Khoa"), and one word is not enough ("học Anh văn" has no cue anyway).
_ADDRESSED_NAME = re.compile(rf"\b(thầy|cô|chị|anh|ông|bà)\s+{_NAME_WORD}(?:\s+{_NAME_WORD}){{1,3}}\b")
# A date of birth after its cue: "ngày sinh 27/04/2004", "sinh ngày: 27-4-2004", "DOB 2004-04-27".
_BIRTH_DATE = re.compile(r"(?i)\b(ngày\s+sinh|ngay\s+sinh|sinh\s+ngày|sinh\s+ngay|dob|date\s+of\s+birth)(\s*[:\-]?\s*)"
                         r"(\d{1,4}[/.\-]\d{1,2}[/.\-]\d{1,4})")
# A name typed without diacritics after a clear cue: "thầy nguyen van an", "họ tên: tran thi binh". The cue must be
# written with its diacritics (or be "ho ten:" / "gv:" with a colon): unaccented "thay" / "co" are ordinary words
# ("thay do an" is "thay đồ án", "co le" is "có lẽ"), so they are not cues.
_FOLDED_SURNAMES = ("nguyen|tran|le|pham|hoang|huynh|phan|vu|vo|dang|bui|do|ho|ngo|duong|trinh|dinh|luong|doan|truong|"
                    "vuong|ta|to|kieu|quach|luu|tang|trieu|phung|khong|hua|mac|nong|chu|lai|luc|nghiem|than|diep|dam|khuc")
_UNACCENTED_NAME = re.compile(
    r"(?i)\b(thầy|cô|giảng\s+viên|họ\s+(?:và\s+)?tên\s*:?|ho\s+(?:va\s+)?ten\s*:|gv\s*:)\s+"
    rf"(?:{_FOLDED_SURNAMES})(?:\s+[a-z]+){{1,3}}\b(?![À-ỹđĐ])")
# A home address after its cue and a ":" or "là": "Địa chỉ: số 12 ngõ 5 Tạ Quang Bửu", "quê quán là Nam Định". A
# question ("địa chỉ phòng Đào tạo ở đâu?", "địa chỉ là gì") and an e-mail or web address are not one.
_ADDRESS = re.compile(
    r"(?i)\b(địa\s+chỉ(?:\s+(?:nhà|thường\s+trú|tạm\s+trú|liên\s+hệ))?(?:\s+(?:của\s+)?(?:em|mình|tôi|tớ))?|dia\s+chi(?:\s+(?:nha|"
    r"thuong\s+tru|tam\s+tru|lien\s+he))?|nơi\s+ở(?:\s+hiện\s+(?:tại|nay))?|noi\s+o|chỗ\s+ở|quê\s+quán|que\s+quan|"
    r"hộ\s+khẩu|ho\s+khau)(\s*:\s*|\s+(?:là|la)\s+)"
    r"(?!(?:email|e-mail|mail|web|website|gì|gi|đâu|dau|ở\s+đâu|o\s+dau)\b)([^\n;|?]*[^\s\n;|?])(?=\s*(?:$|[\n;|]))")
# The student introducing themselves, first person only: the name after the cue is their own and is not hidden. The
# cue starts the message or a clause ("Chào bạn, tôi là …"), so "bạn em là Nguyễn Văn An" (someone else) is hidden.
_SELF_NAME = re.compile(
    r"(?i:(?:^|[,.;:!?\n(]|\b(?:chào|dạ|vâng|ừ|à|hi|hello)\b)[\s,]*"
    r"(?:(?:em|tôi|mình|tớ|con|cháu)\s+(?:tên\s+)?là|tên\s+(?:của\s+)?(?:em|tôi|mình|tớ)\s*(?:là|:))\s+)"
    rf"(?P<name>{_NAME_WORD}(?:\s+{_NAME_WORD}){{1,4}}|(?i:{_SURNAMES})(?:\s+[a-zà-ỹđ]+){{1,3}})\b"
)
# The student's own names for this turn (chat_api.begin_memory): kept as written wherever they appear.
own_names: ContextVar[tuple[str, ...]] = ContextVar("pii_own_names", default=())


# Event, draft and task IDs the app generates. A segment of only digits ("…-8000-315713341214", about 1 UUID in
# 40) would match _LONG_ID; the model then copied the masked ID back and a "move that event" request failed.
_UUID = re.compile(r"(?<![0-9A-Fa-f-])([0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12})(?![0-9A-Fa-f-])")


def person_names(text: str) -> list[str]:
    """Phrases the name rule would hide ("Trần Đại Nghĩa"), so a caller can keep the public ones."""
    return [match.group(0) for match in _PERSON_NAME.finditer(text or "")]


def self_names(text: str) -> list[str]:
    """The names the student gives about themselves in ``text`` ("tôi là Đỗ Văn Thượng" → "Đỗ Văn Thượng")."""
    return [match.group("name") for match in _SELF_NAME.finditer(text or "")]


def cued_names(text: str) -> list[str]:
    """Every name after a cue ("họ tên: Hà Thu Trang"), for text known to be about the student (their USER.md)."""
    return [match.group(0)[len(match.group(1)):] for match in _CUED_NAME.finditer(text or "")]


def redact_user_text(text: str, keep=()) -> str:
    """Redact user text, including extracted attachments; corpus passages stay intact.

    ``keep``: phrases left as written, such as names the school's own documents use ("học bổng Trần Đại Nghĩa",
    "Thư viện Tạ Quang Bửu"), which are public and needed to find the answer (skills review #7). The student's own
    names (``own_names``, ``self_names``) are kept too."""
    text = text or ""
    names = {*own_names.get(), *self_names(text)}
    # In capitals too: "ĐỖ VĂN THƯỢNG" on the student's own transcript, "TƯ TƯỞNG HỒ CHÍ MINH" as a printed course name.
    wanted = {phrase for item in (*keep, *names) for phrase in (item, item.upper())}
    # Only phrases in this text: a part split off below holds none of them, so its own call goes straight on.
    phrases = sorted({phrase for phrase in wanted if phrase and phrase in text}, key=len, reverse=True)
    if phrases:
        pattern = re.compile("(" + "|".join(re.escape(phrase) for phrase in phrases) + ")")
        return "".join(part if index % 2 else redact_user_text(part) for index, part in enumerate(pattern.split(text)))
    # split() with a group keeps the UUIDs at the odd positions; they pass through unchanged.
    return "".join(part if index % 2 else _redact_free_text(part) for index, part in enumerate(_UUID.split(text)))


def _redact_free_text(text: str) -> str:
    text = _PASSWORD.sub(lambda match: match.group(1) + match.group(2) + "[bí mật đã che]", text)
    text = _CREDENTIAL.sub(lambda match: match.group(1) + match.group(2) + "[bí mật đã che]", text)
    text = _BARE_TOKEN.sub("[token đã che]", text)
    text = _EMAIL.sub("[email đã che]", text)
    text = _PHONE.sub("[số điện thoại đã che]", text)
    text = _LONG_ID.sub("[mã định danh đã che]", text)
    text = _BIRTH_DATE.sub(lambda match: match.group(1) + match.group(2) + "[ngày sinh đã che]", text)
    text = _NAMED_CONTACT.sub(lambda match: match.group(1) + " [tên đã che]", text)
    text = _CUED_NAME.sub(lambda match: match.group(1) + "[tên đã che]", text)
    text = _ADDRESS.sub(lambda match: match.group(1) + match.group(2) + "[địa chỉ đã che]", text)
    text = _UNACCENTED_NAME.sub(lambda match: match.group(1) + " [tên đã che]", text)
    text = _ADDRESSED_NAME.sub(lambda match: match.group(1) + " [tên đã che]", text)
    text = _PERSON_NAME_UPPER.sub("[tên đã che]", text)
    return _PERSON_NAME.sub("[tên đã che]", text)


def redact_user_data(value):
    """Apply the same text rule to nested user supplied model payloads."""
    if isinstance(value, str):
        return redact_user_text(value)
    if isinstance(value, dict):
        return {key: redact_user_data(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_user_data(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_user_data(item) for item in value)
    return value
