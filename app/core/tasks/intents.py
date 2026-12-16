"""LLM extracts a typed request; Python validates and executes the allowed actions.

The request's types are in intent_schema.py; calendar requests read without the model are in calendar_rules.py.
Code here calls those by their plain names, so a test patches them here (``task_intents.simple_calendar``) to change
what ``extract`` sees, and in calendar_rules.py to change what other callers see.
"""
from __future__ import annotations

from app.core import tracing
from app.core.models import llm
from app.core.skills import bridge as skill_bridge
from app.core.routing_text import fold, rule_text
from app.core.persona.student_wording import STUDENT_WORDING
import json
import logging
import re
import unicodedata
from pathlib import Path
from datetime import date, datetime, timedelta
from uuid import UUID

OpenAI = llm.OPENAI  # the SDK class, imported on first use (goal 18); tests patch this name
from pydantic import ValidationError

from app.core.pii import redact_user_data
from app.core.settings import settings
from app.core.tasks.calendar_rules import (
    SERIES_REPLY, calendar_command, calendar_followup, expand_half_hours, explicit_calendar_dates, fix_weekdays,
    mark_series, merge_event_change, next_occurrence, partial_calendar, reminder_as_command, simple_calendar)
from app.core.tasks.intent_schema import AcademicFact, EventDraft, Intent

logger = logging.getLogger(__name__)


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


_REGISTRATION_CODE = re.compile(r"\b(?:\d{6}|[A-Za-z]{2,4}\d{4}[A-Za-z]?)\b")
_RULE_READING = re.compile(r"\b(?:quy dinh|quy che|thu tuc)\b")


def clarify_offers_rule(question: str, clarification: str | None) -> bool:
    """The intent model asked back although one reading it offers is the rule itself ("hỏi quy định về hoãn thi,
    hay soạn đơn…?"): answer that rule instead. Its examples ("(ví dụ: quy định học vụ…)") do not count, and a
    message with a class or course code is a request to act. The 79 poor answers rerun of 2026-11-22: twelve
    regulation questions were still asked back although the prompt says to answer them."""
    offered = re.sub(r"\([^)]*\)", " ", fold(clarification or ""))
    offered = re.sub(r"\bvi du\b.*", " ", offered)
    return bool(_RULE_READING.search(offered)) and not _REGISTRATION_CODE.search(question)


# "Mình đủ điều kiện học MI1124 chưa?": the student's own prerequisites, read from the study profile (skill_specs
# 7.5 PRO-06). Without "mình/em/tôi" ("Điều kiện học MI1124 là gì?") it stays a question about the rules.
OWN_ELIGIBILITY = re.compile(r'\b(?:toi|minh|em)\b.*\b(?:du|co du) dieu kien (?:de )?(?:hoc|dang ky)(?: mon| hoc phan)?\s+'
                             r'([a-z]{2,4}\d{4}[a-z]?)\b')


# "MI1124 là tiên quyết của MI1114": a statement to save, on rule text. The model asked back which action was meant
# (T-PRO-10); the preview and the prerequisite-loop check still run. A question ("… có phải là tiên quyết của …
# không?", "…?") does not match.
PREREQ_STATEMENT = re.compile(r'^(?:(?:luu|ghi(?: lai| nhan)?|cap nhat)(?: giup| ho)?(?: (?:toi|minh|em))?\s*:?\s+)?'
                              r'([a-z]{2,4}\d{4}[a-z]?) la (?:mon |hoc phan )?(?:dieu kien )?tien quyet '
                              r'(?:cua|de hoc|cho) (?:mon |hoc phan )?([a-z]{2,4}\d{4}[a-z]?)(?: nhe| nha)?[.!]*$')


def prerequisite_statement(text: str) -> tuple[str, str] | None:
    """(prerequisite, course) of "X là tiên quyết của Y", upper-case; None for anything else, a question included."""
    if '?' in text:
        return None
    match = PREREQ_STATEMENT.match(rule_text(text))
    return (match[1].upper(), match[2].upper()) if match and match[1] != match[2] else None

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


# A message about an attached file's content (folded text), and the work that turns it into a draft instead.
ABOUT_FILE = re.compile(r'\b(?:tom tat|tom luoc|noi dung chinh|y chinh|doc giup|doc ho|giai thich)\b'
                        r'|\b(?:tep|file|thong bao|tai lieu|van ban|anh) (?:nay|do|tren|vua gui)\b')
# The intent prompt's template; scripts/evaluate_intent_quality.py --prompt measures a candidate by patching this name.
PROMPT_FILE = Path(__file__).with_name('intent_prompt.txt')

FILE_TASK = re.compile(r'\b(?:them|tao|nhac|dat lich|luu|ghi|dang ky|huy|xoa|soan|dien|chon lop)\b')


# A letter grade off the 9-step scale ("điểm E+", "điểm A-") on folded text; "điểm 8,5" or "điểm B+" do not match.
BAD_GRADE = re.compile(r'\bdiem\s+((?![abcd]\+|[abcdf](?![+\-\w]))[a-z][+\-]?)(?![\w+\-])')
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


class IntentUnderstandingUnavailable(Exception):
    pass


def calendar_read(text: str, now: datetime) -> Intent | None:
    """"Hiện tại lịch cá nhân có gì", "hôm nay mình có lịch gì": a plain read of the personal calendar.

    Used only when the intent model fails (the provider refused the key with 401 on 2026-11-22): reading changes
    nothing, so it needs no model. Anything that adds, changes or deletes, or names an event to filter by, is left to
    the model."""
    value = rule_text(text)
    if not is_task(text) or re.search(r"\b(?:them|tao|dat|len|xoa|huy|doi|chuyen|sua|nhac|bao|dang ky|ket noi|"
                                      r"google|telegram|dong bo|mon|hoc phan|lop)\b", value):
        return None
    if not (calendar_command(text) == 'calendar_list'
            or re.search(r"\b(?:toi|minh|em) co lich\b|\blich (?:ca nhan|rieng)\b|\blich\b.*\bcua (?:toi|minh|em)\b", value)):
        return None
    today = now.date()
    monday = today - timedelta(days=today.weekday())
    if re.search(r"\bhom nay\b", value):
        return Intent(action='calendar_list', from_day=today, to_day=today)
    if re.search(r"\b(?:ngay )?mai\b", value):
        return Intent(action='calendar_list', from_day=today + timedelta(days=1), to_day=today + timedelta(days=1))
    if re.search(r"\btuan (?:sau|toi)\b", value):
        return Intent(action='calendar_list', from_day=monday + timedelta(days=7), to_day=monday + timedelta(days=13))
    if re.search(r"\btuan nay\b", value):
        return Intent(action='calendar_list', from_day=monday, to_day=monday + timedelta(days=6))
    return Intent(action='calendar_list')  # "hiện tại", no day: the upcoming items, as "xem lịch" lists them


def local_extract(text, state, now, image_text=''):
    if image_text:
        return None
    reminder = reminder_as_command(text)
    text = reminder or text
    value = fold(text.strip())
    if re.fullmatch(
        r'(?:doc|xem)\s+lich\s+(?:ca nhan|telegram)(?:\s+cua\s+(?:toi|minh))?(?:\s+trong)?\s+tuan\s+nay[.!?]*',
        value,
    ):
        monday = now.date() - timedelta(days=now.weekday())
        return Intent(action='calendar_list', from_day=monday, to_day=monday + timedelta(days=6))
    local = calendar_followup(text, state, now) or explicit_calendar_dates(text, now) or simple_calendar(text, now) or partial_calendar(text, now)
    if local is not None:
        if reminder and local.action == 'calendar_add':
            next_occurrence(local, now)
        elif reminder and local._ambiguous_time is not None:
            local._next_occurrence = True  # the day is set once "sáng/chiều/tối" fixes the hour
        return local
    # A clear academic question can be answered without discarding the pending task.
    if state.get('pending') and not is_task(text, pending=False) and re.search(
        r'\b(dieu kien|quy dinh|quy che|hoc phi|tot nghiep|tin chi|hoc phan|mon hoc)\b', value,
    ):
        return Intent(action='advisory', query=text)
    return None


# "Tiếp tục" and its kin, folded: the held work goes on (also read by the main path, app/core/chat/main_path.py).
RESUME_WORDS = frozenset({"tiep tuc", "tiep tuc cong viec dang cho", "toi da dang nhap", "da dang nhap", "thu lai"})
# A Telegram user ID typed while the chat waits for one. A bare number is an ID only from five digits: "2" picks an
# item of a list just shown (skills review #75).
TELEGRAM_ID = re.compile(r'(?:(?:telegram\s*)?(?:user\s*)?id\s*(?:cua toi)?\s*(?:la|:|=)?\s*([1-9][0-9]{0,15})'
                         r'|([1-9][0-9]{4,15}))')


def telegram_id(text: str) -> int | None:
    """The ID in "ID: 1234", "telegram id là 1234" or a bare "123456789" (the whole message), else None."""
    match = TELEGRAM_ID.fullmatch(fold(expand_half_hours(text).strip()))
    return int(match[1] or match[2]) if match else None


def extract(text: str, state: dict, now: datetime, image_text="") -> Intent:
    text = expand_half_hours(text)
    value = fold(text.strip())
    if state.get('awaiting_telegram_id') and telegram_id(text) is not None:
        return Intent(action='telegram_pair', telegram_user_id=telegram_id(text))
    if value in RESUME_WORDS:
        return Intent(action="resume")
    control = explicit_control(text)
    agent_asking = not state.get('pending') and (state.get('agent_run') or {}).get('status') == 'needs_information'
    if agent_asking and (control == 'confirm' or value == 'khong'):
        # "ok"/"không" answers the agent's open question; there is no draft to confirm or cancel.
        return Intent(action='agent_run', continuation=True, query=text)
    if control in {'confirm', 'cancel'}:
        return Intent(action=control)
    if control == 'ambiguous':
        return Intent(action='clarify', clarification='Bạn muốn xác nhận hay dừng tác vụ?')
    if value in {"ket noi google", "ket noi google calendar"}:
        return Intent(action="google_connect")
    offered = state.get('draft_options') or {}
    pending = state.get('pending') or {}
    if offered and (pending.get('intent') or {}).get('action') == offered.get('action') and option_choice(text):
        # The student picks one of the numbered options of the open draft: the same request again; the owning
        # skill reads the number from the message (skill_specs 7.2 step 6, option_choice).
        return Intent.model_validate(pending['intent'])
    eligibility = None if image_text or state.get('pending') else OWN_ELIGIBILITY.search(rule_text(text))
    if eligibility:
        return Intent(action='graph_query', query=eligibility[1].upper())
    statement = None if image_text or state.get('pending') else prerequisite_statement(text)
    if statement:
        return Intent(action='index_document', facts=[AcademicFact(code=statement[1], prerequisites=[statement[0]])])
    if image_text and not state.get('pending') and ABOUT_FILE.search(value) and not FILE_TASK.search(value):
        # "Tóm tắt giúp mình" with a file: read it to the student (student-qa answers from the file, 7.8 A2);
        # the model asked back which notice to summarise (T-DOC-01).
        return Intent(action='advisory', query=text)
    own = None if image_text or state.get('pending') else own_results_query(rule_text(text))
    if own is not None:
        return Intent(action='graph_query', query=own)
    bad_grade = None if image_text else BAD_GRADE.search(value)
    if bad_grade and COURSE_IN_TEXT.search(value):
        # skill_specs 7.5 E1: the model would drop the grade or fail validation; say what is wrong instead.
        return Intent(action='clarify', clarification=f"Điểm “{bad_grade[1].upper()}” không có trong thang điểm của trường "
                      "(A+, A, B+, B, C+, C, D+, D, F). Mình chưa ghi gì; bạn gửi lại điểm đúng nhé.")
    if value in {'ket noi telegram', 'thiet lap telegram'}:
        return Intent(action='clarify', clarification='Kết nối Telegram')
    pending_intent = (state.get('pending') or {}).get('intent') or {}
    if pending_intent.get('action') == 'calendar_delete' and SERIES_REPLY.fullmatch(value):
        # "Xóa cả chuỗi" right after a single-occurrence delete preview widens that same request.
        return Intent.model_validate({**pending_intent, 'delete_series': True})
    if not image_text and (state.get('pending') or {}).get('ambiguous_time'):
        followup = calendar_followup(text, state, now)
        if followup is not None:
            return followup
    if settings.intent_local_fast_path or not settings.intent_api_key:
        local = local_extract(text, state, now, image_text)
        if local is not None:
            return mark_series(local, value)
    if not settings.intent_api_key:
        return fallback(text, state)
    try:
        intent = semantic_extract(text, state, now, image_text)
        if intent.action == 'calendar_list' and re.fullmatch(
            r'(?:doc|xem)\s+lich\s+(?:ca nhan|telegram)(?:\s+cua\s+(?:toi|minh))?(?:\s+trong)?\s+tuan\s+nay[.!?]*',
            value,
        ):
            # A request for the whole personal calendar has no event-name filter.
            intent.query = ''
        return fix_weekdays(mark_series(intent, value), value, state)
    except Exception as exc:
        # The cause (401 key refused, timeout, 5xx) is what tells an outage from a bad key; no message text,
        # which may echo the request.
        logger.warning("intent model call failed: %s status=%s", type(exc).__name__, getattr(exc, "status_code", None))
        local = local_extract(text, state, now, image_text) or (None if state.get('pending') or image_text
                                                                else calendar_read(text, now))
        if local is not None:
            return mark_series(local, value)
        raise IntentUnderstandingUnavailable('AI hiểu yêu cầu đang không phản hồi; chưa thực hiện thao tác và giữ nguyên công việc đang chờ.') from None


def semantic_extract(text, state, now, image_text='', response_observer=None):
    schema = {
        # A plain "a|b|…" string like the other fields: written as {"type": "string", "enum": […]} the model copied
        # the shape and answered {"action": {"type": "calendar_delete"}} (eval 2026-12-02).
        'action': '|'.join(skill_bridge.intent_actions()),
        'continuation': 'bool', 'calendar_provider': 'telegram|google',
        'events': [{'title': 'string|null', 'day': 'YYYY-MM-DD|null', 'start': 'HH:MM|null', 'end': 'HH:MM|null',
                    'duration_minutes': 'int|null', 'reminder_minutes': 'int 0..1440', 'room': 'string',
                    'weekdays': 'list[int 0..6]', 'repeat_until': 'YYYY-MM-DD|null',
                    'event_kind': 'appointment|class|deadline|extra_study', 'notes': 'string',
                    'course_code': 'string|null', 'class_code': 'string|null', 'periods': '1-3|4-6|7-9|10-12|null',
                    'category': 'personal|study|work|registration', 'status': 'tentative|confirmed', 'reminder_methods': 'list[popup|email]'}],
        'registrations': [{'course_code': 'string|null', 'class_code': 'string|null', 'title': 'string|null'}],
        'semester': 'string|null', 'registration_operation': 'register|cancel',
        'query': 'string', 'from_day': 'YYYY-MM-DD|null', 'to_day': 'YYYY-MM-DD|null',
        'target_index': '"index" of the chosen listed_events item, counted from 1 as the student sees it|null', 'target_event_id': 'UUID known in context|null', 'all_matches': 'bool',
        'delete_series': 'bool: true only when deleting a whole recurring series',
        'target_task_id': 'UUID from tasks context|null',
        'clarification': 'question in Vietnamese|null', 'telegram_user_id': 'int|null',
        'facts': [{'code': 'string', 'credits': 'number|null', 'prerequisites': 'AND list[string]|null',
                   'prerequisite_groups': 'AND list of OR alternatives list[list[string]]|null',
                   'equivalents': 'equivalent course codes list[string]|null',
                   'minimum_grade': 'A+|A|B+|B|C+|C|D+|D|F|null', 'grade': 'A+|A|B+|B|C+|C|D+|D|F|null',
                   'minimum_score': 'decimal 0..10|null', 'score': 'decimal 0..10|null', 'passed': 'bool|null'}],
        'credit_limit': 'int|null', 'used_credits': 'int|null'
    }
    template = PROMPT_FILE.read_text(encoding='utf-8')
    prompt = (template.replace('{wording}', STUDENT_WORDING).replace('{skills}', skill_bridge.intent_skill_text()).replace('{actions}', skill_bridge.intent_action_text()).replace('{now}', now.isoformat())
              .replace('{schema}', json.dumps(schema, ensure_ascii=False, separators=(',', ':'))))
    from app.core.tasks import memory as task_memory
    context = {"pending": state.get("pending", {}).get("intent") if state.get("pending") else None,
               'tasks': task_memory.context(state),
               'agent_work': {key: (state.get('agent_run') or {}).get(key) for key in ('id', 'goal', 'status')},
               'pending_saved': bool(state.get('pending', {}).get('saved')) if state.get('pending') else False,
               'awaiting_confirmation': bool(state.get('pending', {}).get('awaiting_confirmation')) if state.get('pending') else False,
               'last_calendar_intent': state.get('last_calendar_intent'), 'last_calendar_event_id': state.get('last_calendar_event_id'),
               # The student sees the list numbered from 1 and the code resolves target_index as listed[n - 1];
               # without the number a model may count the JSON array from 0 and pick the item above.
               'listed_events': [{'index': number, **item} for number, item in enumerate(state.get('listed', [])[:20], 1)],
               'class_options': state.get('class_options', [])[:20],
               # Handoffs (skill_specs 7.0 step 10): dates the last regulations/file answer gave, and the classes the
               # portal just registered, so the student need not repeat them (T-X-02, T-X-05, T-X-08).
               'recent_dates': state.get('advisory_dates', [])[:10],
               'last_registration': state.get('last_registration', [])[:20],
               "recent": state.get("history", [])[-12:], "user_message": text, "ocr_data_only": image_text[:20000]}
    client = llm.make_client('intent', config=settings, factory=OpenAI)
    models = llm.intent_models(settings)
    if len(models) == 1:
        models.append(models[0])  # One bounded retry for a transient read-only model request.
    messages = [{"role": "system", "content": prompt}, {"role": "user", "content": json.dumps(redact_user_data(context), ensure_ascii=False)}]
    repair = []  # after a JSON the schema rejects: that answer and what was wrong, so the next try can fix it (#66)
    for index, model in enumerate(models):
        try:
            provider_options = llm.thinking_options(model, settings)
            with tracing.naming("intent"):
                response = client.chat.completions.create(model=model, temperature=0, max_tokens=1600 if image_text or len(text) > 1000 else 700,
                    timeout=settings.intent_timeout_seconds if index == 0 else min(12, settings.intent_timeout_seconds),
                    response_format={"type": "json_object"}, messages=messages + repair, **provider_options)
            if response.choices[0].finish_reason == 'length':
                raise IntentUnderstandingUnavailable('AI returned an incomplete extraction')
            content = (response.choices[0].message.content or '{}').strip()
            if content.startswith('```'):
                content = re.sub(r'^```(?:json)?\s*|\s*```$', '', content)
            if response_observer is not None:
                response_observer(content)
            try:
                intent = Intent.model_validate_json(content)
            except ValidationError as exc:
                problems = "; ".join(f"{'.'.join(str(part) for part in error['loc']) or 'json'}: {error['msg']}" for error in exc.errors()[:5])
                repair = [{"role": "assistant", "content": content[:4000]},
                          {"role": "user", "content": f"JSON trên không hợp lệ ({problems}). Trả lại đúng một JSON theo schema, không thêm chữ."}]
                raise
            return complete_context(intent, state)
        except Exception:
            if index == len(models) - 1:
                raise


def complete_context(intent, state):
    """Resolve IDs from trusted local state and merge partial single-event follow-ups."""
    pending = state.get('pending') or {}
    if intent.action == 'calendar_delete' and intent.clarification and not intent.query and not intent.target_index and not intent.all_matches:
        intent.action = 'clarify'
        return intent
    if intent.clarification and (intent.action == 'calendar_update' or intent.continuation):
        intent.action = 'clarify'
        return intent
    base = pending.get('intent') if intent.continuation and pending.get('intent') else None
    # A numbered pick from listed_events is resolved against the stored event by the calendar task.
    if intent.action == 'calendar_update' and not (intent.target_index and state.get('listed')):
        base = base or state.get('last_calendar_intent')
        if not intent.target_event_id and state.get('last_calendar_event_id'):
            intent.target_event_id = UUID(state['last_calendar_event_id'])
    if base and base.get('calendar_provider') == 'google' and 'calendar_provider' not in intent.model_fields_set:
        intent.calendar_provider = 'google'
    if base and intent.continuation:
        previous_intent = Intent.model_validate(base)
        for field in ('semester', 'registrations', 'facts', 'credit_limit', 'used_credits', 'from_day', 'to_day', 'query', 'registration_operation'):
            if field not in intent.model_fields_set:
                setattr(intent, field, getattr(previous_intent, field))
        if 'events' not in intent.model_fields_set:
            intent.events = previous_intent.events
    if base and len(base.get('events', [])) == 1 and len(intent.events) == 1:
        intent.events = [merge_event_change(EventDraft.model_validate(base['events'][0]), intent.events[0])]
    return intent


def fallback(text: str, state: dict) -> Intent:
    """Small offline grammar; never pretend to understand arbitrary natural language."""
    from mcp_servers.services.personal_calendar.models import parse_text
    value = fold(text)
    if re.search(r"(doc|xem) lich", value):
        return Intent(action="calendar_list")
    if "|" in text and re.search(r"(them|tao|nhac)", value):
        rows = "\n".join(line for line in text.splitlines() if "|" in line)
        parsed = parse_text(rows)
        if not parsed["errors"] and parsed["events"]:
            return Intent(action="calendar_add", events=[EventDraft.model_validate(row) for row in parsed["events"]])
    return Intent(action="clarify", clarification="Mình chưa phân tích được yêu cầu này. Kiểm tra cấu hình AI hoặc mô tả rõ việc cần làm, ngày, giờ và nội dung; đăng ký cần mã học phần hoặc mã lớp.")
