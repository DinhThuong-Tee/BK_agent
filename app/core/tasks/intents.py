"""What code still reads from a typed message: a control word ("chốt", "hủy", "tiếp tục"), the dates and the numbered
option in it, and ``is_task`` (whether it asks for a task; tasks/gate.py::plain_question). No model is called here: the
agent loop (app/core/agent/) reads the request. ``OpenAI`` is the SDK factory of the agent's model calls
(``task_intents.OpenAI``, which tests replace).
"""
from __future__ import annotations

from app.core.models import llm
from app.core.routing_text import fold, rule_text
import re
import unicodedata
from datetime import date

OpenAI = llm.OPENAI  # the SDK class, imported on first use (goal 18); tests patch this name

from app.core.tasks.calendar_rules import calendar_command


# Trailing politeness words dropped before matching a control: "chốt nhé", "hủy đi", "ok ạ".
CONTROL_FILLERS = {'nhe', 'nha', 'nhen', 'a', 'di', 'luon', 'ban', 'nhe ban', 'nha ban'}
CONTROL_PUNCTUATION = re.compile(r'[\s.!?,;:~…]+$')
# Whole-message cancels with no other request in them. Hesitation ("chưa đâu", "để sau") is not here: it keeps the draft.
CLEAR_CANCEL_PHRASES = {'thoi khong lam nua', 'khong lam nua', 'thoi khong can nua', 'khong can nua', 'thoi khoi', 'thoi bo'}


def control_core(text: str) -> str:
    """The message without trailing punctuation and filler words, diacritics kept."""
    words = CONTROL_PUNCTUATION.sub('', unicodedata.normalize('NFC', text.strip()).casefold()).split()
    while len(words) > 1:
        tail = next((size for size in (2, 1) if len(words) > size and fold(' '.join(words[-size:])) in CONTROL_FILLERS), 0)
        if not tail:
            break
        words = words[:-tail]
        words[-1] = CONTROL_PUNCTUATION.sub('', words[-1]) or words[-1]
    return ' '.join(words)


DATE_IN_TEXT = re.compile(r"(?<!\d)(?<!\d[/.-])(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?!\d)(?![/.-]\d)"
                          r"|\bngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})\b", re.I)


def mentioned_dates(text: str, limit: int = 10) -> list[dict]:
    """Full dates (dd/mm/yyyy, "ngày d tháng m năm y") in an answer, each with the line it stands in.

    Kept after a regulations or attached-file answer so "nhắc mình trước hạn 2 ngày" can use the date just given
    (handoff student-qa / document-reader → personal-calendar, T-X-02, T-X-08). Only written dates; none inferred."""
    found = []
    for line in str(text or "").splitlines():
        for match in DATE_IN_TEXT.finditer(line):
            day, month, year = (int(value) for value in (match.group(1, 2, 3) if match[1] else match.group(4, 5, 6)))
            try:
                value = date(year, month, day).isoformat()
            except ValueError:
                continue
            snippet = " ".join(line.split()).strip("-*• ")[:160]
            if not any(item["day"] == value and item["text"] == snippet for item in found):
                found.append({"day": value, "text": snippet})
            if len(found) >= limit:
                return found
    return found


def explicit_control(text: str) -> str | None:
    """Recognize controls without confusing Vietnamese 'đúng' and 'dừng'."""
    original = control_core(text)
    value = fold(original)
    if value == 'dung':
        if original == 'đúng':
            return 'confirm'
        if original == 'dừng':
            return 'cancel'
        return 'ambiguous'
    # "ok làm đi" arrives here as "ok lam" ("đi" is a filler); it is the spec's own example of a confirm (7.6).
    if value in {'chot', 'chot lich', 'chot thay the', 'xac nhan', 'xac nhan dong bo', 'dong y', 'dong bo lich', 'ok', 'vang',
                 'ok lam', 'lam', 'ok lam ngay', 'lam ngay', 'ok chot', 'ok xac nhan', 'thuc hien', 'ok thuc hien'}:
        return 'confirm'
    if value in {'huy', 'huy tac vu', 'dung lai', 'thoi', 'khong', 'thoi huy'}:
        return 'cancel'
    # A clear "drop it" in a few words ("Thôi, không làm nữa"); the inner comma is only a pause.
    if ' '.join(value.replace(',', ' ').split()) in CLEAR_CANCEL_PHRASES:
        return 'cancel'
    return None


# "Mình đủ điều kiện học MI1124 chưa?": the student's own prerequisites, read from the study profile (skill_specs
# 7.5 PRO-06). Without "mình/em/tôi" ("Điều kiện học MI1124 là gì?") it stays a question about the rules.
OWN_ELIGIBILITY = re.compile(r'\b(?:toi|minh|em)\b.*\b(?:du|co du) dieu kien (?:de )?(?:hoc|dang ky)(?: mon| hoc phan)?\s+'
                             r'([a-z]{2,4}\d{4}[a-z]?)\b')


# "Phương án 2", "chọn pa 1 nhé", "2": the answer to a draft that offered numbered options (state "draft_options").
OPTION_CHOICE = re.compile(r'^(?:(?:minh\s+|em\s+|toi\s+)?(?:chon|lay|dung)\s+)?(?:(?:phuong an|pa|option|cach)\s*(?:so\s*)?)?'
                           r'([1-9])(?:\s+(?:nhe|nha|di|a|nhe ban))?[.!]*$')


def option_choice(text: str) -> int | None:
    match = OPTION_CHOICE.match(' '.join(fold(text or '').split()))
    return int(match[1]) if match else None


# Questions about the student's own saved results ("Mình đã qua những môn nào?", "IT1110 mình được mấy điểm?",
# "bảng điểm của mình"): the study profile, not the regulations (T-PRO-01/03). Folded rule text.
_SPEAKER_WORD = r'\b(?:toi|minh|em)\b'
OWN_RESULTS = re.compile(
    rf'{_SPEAKER_WORD}.*\b(?:da|duoc) (?:qua|dat|hoc)\b.*\b(?:nhung|cac)? ?mon nao\b'
    rf'|\bbang diem (?:cua )?(?:toi|minh|em)\b'
    rf'|{_SPEAKER_WORD}.*\bduoc (?:may|bao nhieu) diem\b|\bduoc (?:may|bao nhieu) diem\b.*{_SPEAKER_WORD}'
    rf'|\bdiem (?:mon |hoc phan )?[a-z]{{2,4}}\d{{4}}[a-z]? (?:cua )?(?:toi|minh|em)\b')


def own_results_query(value: str) -> str | None:
    """The graph query for a question about the student's own results ('' lists everything), or None.

    A grade question must name the course ("được mấy điểm" alone may ask what score passes)."""
    if not OWN_RESULTS.search(value):
        return None
    code = COURSE_IN_TEXT.search(value)
    if re.search(r'\bduoc (?:may|bao nhieu) diem\b', value) and not code:
        return None
    return code[0].upper() if code and not re.search(r'\bmon nao\b', value) else ''


COURSE_IN_TEXT = re.compile(r'\b[a-z]{2,4}\d{4}[a-z]?\b')


def is_task(text: str, pending=False, image=False) -> bool:
    # Whole-word rules on folded text (see app/core/routing_text.py); measured by evals/routing/keyword_cases.jsonl.
    from app.core.routing_text import has_strong_question, looks_like_question, rule_text, starts_with_command
    if pending or image:
        return True
    if calendar_command(text):
        return not has_strong_question(text)  # "Xem lịch học ở đâu" asks where, it is not a calendar read
    value = rule_text(text)
    personal_calendar = (re.search(r"\b(?:toi|minh|em) co lich\b", value)
                         or re.search(r"\b(?:lich|thoi khoa bieu)\b.*\bcua (?:toi|minh|em)\b", value)
                         # "Hiện tại lịch cá nhân đang có gì" was answered from the regulations (2026-11-20).
                         or re.search(r"\blich (?:ca nhan|rieng)\b", value)
                         # "Lịch tuần này có gì?": "lịch" right before a near time span is the student's own
                         # calendar; "lịch thi tuần sau" has a word between and stays a regulation question.
                         or re.search(r"\blich (?:tuan (?:nay|sau|toi)|hom nay|ngay mai|mai|toi nay|chieu nay|"
                                      r"sang (?:nay|mai)|cuoi tuan(?: nay)?)\b", value))
    if personal_calendar and not has_strong_question(text):
        return True  # "Hôm nay mình có lịch gì không", "Lịch tuần sau của mình có gì" read the personal calendar
    if OWN_ELIGIBILITY.search(value) or own_results_query(value) is not None:
        return True
    if re.fullmatch(r"(?:(?:ok|oke|okay|vang|uh|u|da|dong y)\s+)?chot(?: (?:luon|di|nhe|nha|lich|don))?[\s.!…]*", value):
        return True  # "ok chốt": the student confirms a draft
    if looks_like_question(text):
        return False
    if re.search(r"\b(?:quy trinh|dieu kien|huong dan|quy dinh)\b", value) and not starts_with_command(text):
        return False  # topic words in a statement; "Nhắc mình gửi email cho thầy hướng dẫn" is still a command
    return bool(re.search(r"\b(?:them|tao|xoa|nhac|lich(?! su)|dang ky|tiep tuc|huy|rut mon|google calendar|telegram|"
                          r"do thi|bang diem|tien quyet|da qua|da dat|ghi nhan|(?:luu|cap nhat|ghi lai|ghi) (?:so )?(?:diem|tin chi))\b"
                          r"|\b(?:doc|xem) (?:lich|anh|tep|file|tai lieu|bang)\b|\b(?:doi|chuyen) (?:lich|gio|ngay|sang|phong)\b",
                          value))


# "Tiếp tục" and its kin, folded: the held work goes on (also read by the main path, app/core/chat/main_path.py).
RESUME_WORDS = frozenset({"tiep tuc", "tiep tuc cong viec dang cho", "toi da dang nhap", "da dang nhap", "thu lai"})
