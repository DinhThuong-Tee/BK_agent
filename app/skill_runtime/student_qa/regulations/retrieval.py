from __future__ import annotations

import math
import re
import threading
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from app.core.persona.personalization import search_profile
from app.core.routing_text import fold


TOKEN = re.compile(r"[\wÀ-ỹ]{2,}", re.UNICODE)
HEADING = re.compile(r"^#{1,6}\s+(.+)$", re.MULTILINE)
# Lower-cased cohort term, e.g. "k68": a whole word from K40 on, not after "phòng" ("phòng k12", "sk100" are not cohorts).
COHORT = re.compile(r"(?<![\w.])(?<!phòng )(?<!phong )k[4-9]\d(?![\w])")
SEMESTER = re.compile(r"(?<![\d.])(20\d{2})\.?([123])(?![\d]|\.\d)")  # "2026.2", "20262"; not "2023.1.0"
ENTITY = re.compile(r"\b(?:[A-ZÀ-Ỵ][\wÀ-ỹ-]+(?:\s+[A-ZÀ-Ỵ][\wÀ-ỹ-]+){0,3})\b")
# Postgraduate-only chunks (topic 33) share article titles with the undergraduate rules ("bảo lưu kết
# quả học tập" is only in the master's Điều 35); unless the question names a postgraduate level they
# keep half their lexical score, so an undergraduate question gets the undergraduate article.
POSTGRAD_SOURCE = "kb_33_"
POSTGRAD_MARKERS = ("thạc sĩ", "thạc sỹ", "tiến sĩ", "tiến sỹ", "cao học", "sau đại học", "nghiên cứu sinh",
                    "học viên", "ncs")
POSTGRAD_WEIGHT = 0.5
# Owner-approved outside references (news, government texts; files "kb_<topic>__tk-<slug>_NN.md", 2026-11-25) rank
# below the University's own text on the same subject: "giấy xác nhận sinh viên để vay vốn" must give the CTSV
# procedure before a news report of the loan decision. They still answer what no official page covers.
OUTSIDE_MARKER = "__tk-"
# Question words carry no subject ("bao nhiêu", "thế nào", "ở đâu"): in a long question they let any heading
# phrased as a question ("… bao nhiêu một tháng") outrank the article that answers. Their query weight is scaled.
QUESTION_WORDS = frozenset("bao nhiêu mấy thế nào sao gì ai đâu không vậy ạ nhé hả em mình".split())
QUESTION_WEIGHT = 0.5
OUTSIDE_WEIGHT = 0.8
# Passages whose scope line names only the kỹ sư chuyên sâu programme (QĐ 5445 Chương III, Điều 25…): an
# undergraduate question got their rules (evaluation of 300 vague questions, 2026-11-20). Same half weight,
# unless the question names that programme.
ENGINEER_ONLY = re.compile(r"^> Áp dụng: kỹ sư chuyên sâu;", re.MULTILINE)
# Appendix tables of rules for past cohorts only (validity "khóa cũ", e.g. the K65–K67 language tables of QĐ 119/2021)
# are left out of the results unless the question names one of those cohorts: they share captions with the current
# rules and pushed the current cohort's answer out of the top results (notes/can-quyet-dinh.md item 13, option b).
# Articles of those texts stay as before: QĐ 5743/2022 (K65–K67) is still the answer on APTIS certificates.
OLD_COHORT = re.compile(r"^> Văn bản: .*; khóa cũ\.$", re.MULTILINE)
SCOPE_COHORTS = re.compile(r"^> Áp dụng: [^\n]*?khóa: ([^;\n]+)", re.MULTILINE)


def covered_cohorts(text: str) -> frozenset[str]:
    """Cohorts ("k65", "k66", "k67") a passage's scope line names, ranges included ("K65–K67")."""
    scope = SCOPE_COHORTS.search(text)
    if not scope:
        return frozenset()
    found, named = set(), re.sub(r"\([^)]*\)", " ", scope.group(1))  # "(từ K68 áp dụng quy định 2024)" is not covered
    for low, high in re.findall(r"K(\d{2})\s*[–-]\s*K(\d{2})", named):
        found.update(f"k{number}" for number in range(int(low), int(high) + 1))
    found.update(f"k{number}" for number in re.findall(r"(?<![–-])(?<![–-]\s)K(\d{2})(?!\s*[–-]\s*K)", named))
    return frozenset(found)


# The student's own cohort from «Cá nhân hóa» (app/core/persona/personalization.py), used only in a chat turn and only when the
# question names no cohort: a passage whose scope line names only other cohorts gets COHORT_MISS; a passage that covers
# the student's cohort, or whose scope line names no cohort (most of the corpus), is unchanged. A boost for the matching
# cohort was tried first (×1.25): it pulled cohort-tagged passages on other subjects (the K68 language tables, the K71
# Trần Đại Nghĩa scholarship) into unrelated questions, and evals/regulations/vague.jsonl fell from 57/69 to 44/69.
COHORT_MISS = 0.6
# Cosine similarities sit close together (see OUTSIDE_VECTOR_WEIGHT in hybrid_retrieval.py): a lighter factor there.
COHORT_VECTOR_MISS = 0.9


def scope_cohort_ranges(text: str) -> tuple[tuple[int, int], ...]:
    """The cohort numbers a passage's scope line covers, as (low, high) ranges; () when it names none.

    "K65–K67", "K71 trở đi", "từ K62", "K70 trở về trước", "K71, K70, K69 và K68 trở về trước"; a note in brackets
    ("(từ K68 áp dụng quy định 2024)") is about another text and is skipped."""
    scope = SCOPE_COHORTS.search(text)
    if not scope:
        return ()
    named = re.sub(r"\([^)]*\)", " ", scope.group(1))
    ranges = [(int(low), int(high)) for low, high in re.findall(r"K(\d{2})\s*[–-]\s*K(\d{2})", named)]
    named = re.sub(r"K\d{2}\s*[–-]\s*K\d{2}", " ", named)
    ranges += [(int(number), 99) for number in re.findall(r"K(\d{2})\s+trở đi", named)]
    ranges += [(int(number), 99) for number in re.findall(r"\btừ\s+K(\d{2})", named)]
    ranges += [(0, int(number)) for number in re.findall(r"K(\d{2})\s+trở về trước", named)]
    named = re.sub(r"K\d{2}\s+trở (?:đi|về trước)|\btừ\s+K\d{2}", " ", named)
    ranges += [(int(number), int(number)) for number in re.findall(r"K(\d{2})", named)]
    return tuple(ranges)


def own_cohort(question: str) -> int | None:
    """The cohort set in «Cá nhân hóa» for this chat turn, when the question names none of its own."""
    profile = search_profile.get()
    if profile is None or profile.cohort is None or COHORT.search(question.lower()):
        return None
    return profile.cohort


def asked_cohorts(question: str) -> set[str]:
    """Cohorts the question names ("k68"), or else the student's own cohort from «Cá nhân hóa»."""
    named = set(COHORT.findall(question.lower()))
    own = own_cohort(question)
    return named or ({f"k{own}"} if own is not None else set())


def cohort_factor(ranges: tuple[tuple[int, int], ...], cohort: int | None, *, vector: bool = False) -> float:
    """COHORT_MISS for a passage scoped only to cohorts other than ``cohort``; 1.0 otherwise."""
    if cohort is None or not ranges or any(low <= cohort <= high for low, high in ranges):
        return 1.0
    return COHORT_VECTOR_MISS if vector else COHORT_MISS


def misses_old_cohort(cohorts: frozenset[str] | None, question: str) -> bool:
    """A past-cohort passage (``cohorts`` not None) for a question that names none of its cohorts (in a chat turn, the
    student's own cohort counts as named when the question names none)."""
    return cohorts is not None and not (cohorts & asked_cohorts(question))
ENGINEER_MARKERS = ("kỹ sư chuyên sâu", "kscs", "kỹ sư", "chương trình tích hợp")
# Students' words that the regulations write differently: the alias is searched too, at half weight
# for its words, and its word pairs count for the heading bonus (QĐ 5445 Điều 16 never says "bảo lưu").
# A key is one to three words in a row. The alias words are those of the article titles that answer it, so the
# heading bonus finds the article (evaluation of 300 vague questions, 2026-11-20).
QUERY_ALIASES = {("bảo", "lưu"): "nghỉ học tạm thời nghỉ học dài hạn",
                 # "loại bằng": the rules say "hạng tốt nghiệp". Not "bằng gì", which also asks "by what means".
                 ("loại", "bằng"): "hạng tốt nghiệp",
                 # Điều 12 khoản 6 holds the CPA bands; its title is "… đánh giá kết quả học tập" (2026-11-22).
                 ("loại", "giỏi"): "hạng tốt nghiệp xếp loại học lực đánh giá kết quả học tập",
                 ("hạ", "bằng"): "hạng tốt nghiệp giảm một mức",
                 ("loại", "gì"): "xếp loại học lực",
                 ("rớt",): "không đạt điểm F cảnh báo học tập và buộc thôi học",
                 ("nguy", "cơ"): "cảnh báo học tập và buộc thôi học",
                 ("đuổi",):"buộc thôi học chuyển chương trình đào tạo hình thức đào tạo",
                 ("ra", "trường"): "tốt nghiệp",
                 ("lố",): "đăng ký học tập tối đa tín chỉ",
                 ("đăng", "ký", "nhiều"): "đăng ký học tập tối đa tín chỉ",
                 # Digits are not words here (TOKEN), so "1 môn" or "6 năm" can never be a key.
                 ("chỉ", "học"): "đăng ký học tập tối thiểu tín chỉ",
                 ("một", "môn"): "đăng ký học tập tối thiểu tín chỉ",
                 ("ngành", "khác"): "học cùng lúc hai chương trình",
                 ("quá", "hạn"): "thời gian và kế hoạch học tập thời gian tối đa",
                 ("chưa", "ra", "trường"): "thời gian và kế hoạch học tập thời gian tối đa",
                 ("thể", "dục"): "giáo dục thể chất",
                 ("nhiều", "buổi"): "số lần vắng mặt điểm quá trình được cộng trừ",
                 ("bố", "mẹ"): "phụ huynh",
                 ("quyền", "gì"): "quyền lợi của sinh viên",
                 ("slot",): "lớp đầy",
                 ("đủ", "người"): "lớp đầy",
                 ("học", "hè"): "học kỳ hè",
                 ("trường", "khác"): "chuyển cơ sở đào tạo khác",
                 ("chuyển", "trường"): "chuyển cơ sở đào tạo khác",
                 ("đổi", "lớp"): "đăng ký học tập điều chỉnh đăng ký",
                 ("chuyển", "lớp"): "đăng ký học tập điều chỉnh đăng ký",
                 ("thêm", "môn"): "đăng ký học tập điều chỉnh đăng ký",
                 # Rèn luyện criteria live in the Phụ lục 1 frames TC1–TC5 (clubs: TC3; class and civic meetings: TC1).
                 # "có được cộng không" (clubs, blood donation, class monitor): the points frames. Not "câu lạc bộ"
                 # itself, which also asks how to found a club (corpus question clb-1).
                 # Only the words every frame shares: the question's own words pick the frame (TOEIC is TC2).
                 ("được", "cộng"): "khung điểm rèn luyện",
                 # Students' own words from the coverage audit (2026-11-25), each the subject of an official page:
                 ("full", "slot"): "đăng ký lớp đầy", ("lớp", "full"): "đăng ký lớp đầy",
                 ("drl",): "điểm rèn luyện",
                 ("lố", "tín"): "vượt số tín chỉ học phí tín chỉ",
                 ("điểm", "có", "dấu"): "trích sao bảng điểm", ("điểm", "đóng", "dấu"): "trích sao bảng điểm",
                 ("giấy", "giới", "thiệu"): "cấp giấy giới thiệu giấy tờ sinh viên đăng ký eHUST",
                 # "điểm rèn luyện được chấm …": Điều 4 (cách thức, quy trình) and QĐ 10370 Điều 23 (phân loại);
                 # without it the archive notes and Điều 5 fill the top five (2026-11-25).
                 ("luyện", "được", "chấm"): "cách thức quy trình đánh giá phân loại kết quả rèn luyện",
                 ("sinh", "hoạt", "lớp"): "khung điểm rèn luyện chấp hành pháp luật nội quy quy chế",
                 ("họp", "lớp"): "khung điểm rèn luyện chấp hành pháp luật nội quy quy chế",
                 ("sinh", "hoạt", "công"): "khung điểm rèn luyện chấp hành pháp luật nội quy quy chế",
                 ("chép", "bài"): "khung xử lý kỷ luật liêm chính học thuật quay cóp",
                 # Round 3 (offline eval evals/regulations/vague.jsonl, 2026-11-22).
                 ("trùng", "lịch"): "đăng ký học tập điều chỉnh đăng ký",
                 ("không", "đi", "học"): "số lần vắng mặt điểm quá trình được cộng trừ",
                 # Điều 5 khoản 8: the highest attempt is the official grade, so "học lại" also asks about the CPA.
                 ("học", "lại"): "điểm học phần điểm lần cao nhất cải thiện điểm trung bình tích lũy",
                 # Round 4 (evals/regulations/real.jsonl, 2026-11-30).
                 # Three language rule versions (K65, K68, K71) apply by cohort; the version guide says which.
                 ("ngữ", "năm"): "chọn văn bản theo khóa phiên bản quy định",
                 ("chưa", "đủ", "tín"): "thời gian và kế hoạch học tập cảnh báo học tập",
                 ("thích", "ngành"): "chuyển chương trình đào tạo",
                 ("giùm",): "trách nhiệm của sinh viên",
                 ("hộ", "bạn"): "trách nhiệm của sinh viên",
                 # Digits are not words, so "sinh viên 5 tốt" reaches here as "sinh viên tốt".
                 ("sinh", "viên", "tốt"): "khung điểm cán bộ lớp đoàn thể và thành tích được khen thưởng",
                 ("vay", "vốn"): "hỗ trợ tài chính cho sinh viên",
                 ("sang", "trường"): "chuyển cơ sở đào tạo khác",
                 ("nợ", "môn"): "đăng ký tốt nghiệp cảnh báo học tập",
                 # Round 4 (rerun of the 79 poor answers, 2026-11-22).
                 ("cộng", "dồn"): "thời gian đánh giá trung bình cộng",
                 ("được", "ra", "trường"): "đăng ký tốt nghiệp",
                 # "bị buộc thôi học còn cứu được không": Điều 17 khoản 4b (move to another training form).
                 ("cứu",): "chuyển chương trình đào tạo hình thức đào tạo",
                 # "nghỉ học nhiều buổi": absences, not the Điều 16 leave its "nghỉ học" heading pair pulls in.
                 ("học", "nhiều", "buổi"): "số lần vắng mặt điểm quá trình",
                 # A second programme: Điều 18. "ngành 2" reaches here without its digit, so the words around it.
                 ("miễn", "môn"): "học cùng lúc hai chương trình",
                 ("ngành", "hai"): "học cùng lúc hai chương trình",
                 ("văn", "bằng", "hai"): "học cùng lúc hai chương trình",
                 # "4 điểm có qua không": Điều 5 khoản 7 (pass from D) and the khoản 6 conversion table.
                 ("qua", "môn"): "điểm đạt của học phần điểm chữ quy đổi",
                 ("điểm", "có", "qua"): "điểm đạt của học phần điểm chữ quy đổi",
                 # GDQP exemption (TTLT 18/2015 Điều 4): the enrolment notice that mentions "nghĩa vụ quân sự" pushed it out
                 # (corpus question gdqp-2, 2026-11-23). Not "miễn học" alone, which also asks about foreign languages.
                 ("miễn", "học", "giáo"): "đối tượng được miễn tạm hoãn học môn học gdqp an",
                 ("miễn", "học", "quốc"): "đối tượng được miễn tạm hoãn học môn học gdqp an",
                 ("miễn", "quốc", "phòng"): "đối tượng được miễn tạm hoãn học môn học gdqp an",
                 # "có những câu lạc bộ nào": the club list (its headings say "CLB"). Not "câu lạc bộ" alone, which also
                 # asks how to found or fund a club (corpus question clb-1, 2026-11-24).
                 ("lạc", "bộ", "nào"): "tên và trang liên hệ các clb",
                 ("các", "câu", "lạc"): "tên và trang liên hệ các clb",
                 # Second coverage audit (2026-11-25b): students say "chuyển ngành", "học quốc phòng", "học phí thạc sĩ".
                 ("chuyển", "ngành"): "chuyển chương trình đào tạo",
                 ("học", "quốc", "phòng"): "môn học gdqp an giáo dục quốc phòng an ninh",
                 ("học", "quân", "sự"): "môn học gdqp an giáo dục quốc phòng an ninh",
                 ("phí", "thạc", "sĩ"): "học phí chuẩn sau đại học",
                 # Relabelled real cases u002/u003 (2026-12-02). The QĐ 12006 tables say "nghìn đồng/TCHP", never
                 # "tín chỉ": "học phí mỗi tín chỉ" ranked them 53rd. Its heading words also lift the ELITECH and
                 # postgraduate tables for those programmes' questions.
                 ("phí", "mỗi", "tín"): "mức học phí nghìn đồng tchp học phí chương trình chuẩn đại học chính quy",
                 ("phí", "tín", "chỉ"): "mức học phí nghìn đồng tchp học phí chương trình chuẩn đại học chính quy",
                 # QĐ 5445 Điều 14 khoản 3: "được xét công nhận tốt nghiệp" (13th behind the language tables).
                 ("xét", "tốt", "nghiệp"): "xét công nhận tốt nghiệp đăng ký tốt nghiệp đại học"}
# Not "cpa"/"gpa" → "điểm trung bình …": the portal guides repeat that phrase and then outrank the articles
# (corpus questions real-4 and xl-5445-1 dropped out of the top 5).
ALIAS_WEIGHT = 0.5
# A decimal in the question ("CPA 1,7") and a range in a passage that holds it ("1,0-1,99"): grading tables
# answer such questions, yet their article titles rarely say so (QĐ 5445 Điều 12 is "Ý kiến phản hồi của người
# học, đánh giá kết quả học tập"). A matching passage that already shares words with the question gets this
# share of the best lexical score added.
DECIMAL = re.compile(r"(?<![\d,.])(\d{1,2}[,.]\d{1,3})(?![\d]|[.,/]\d)")
# Dates and times are not grades: "ngày 15.8", "lúc 7.30", "7.30h" (skills review, group B).
NOT_A_GRADE_BEFORE = re.compile(r"(?:ngày|ngay|lúc|luc|hôm|hom|vào|vao|giờ|gio|tháng|thang)\s*$")
NOT_A_GRADE_AFTER = re.compile(r"^\s*(?:h|giờ|gio|am|pm|sáng|sang|chiều|chieu|tối|toi)(?![\w])")
NUMBER_RANGE = re.compile(r"(?<![\d,.])(\d{1,2}[,.]\d{1,2})\s*(?:-|–|đến(?: cận)?)\s*(\d{1,2}[,.]\d{1,2})(?![\d])")
RANGE_WEIGHT = 0.5
# A pasted page as a question cost 15-20 s of CPU per search (review F085): only its first words are searched.
MAX_QUERY_WORDS = 200


def _decimal(text: str) -> float:
    return float(text.replace(",", "."))


def grade_numbers(question: str) -> list[float]:
    """Decimals in the question that can be a grade or a CPA ("CPA 1,7"); dates and times are left out."""
    lowered = question.lower()
    return [_decimal(match[1]) for match in DECIMAL.finditer(lowered)
            if not NOT_A_GRADE_BEFORE.search(lowered[:match.start()])
            and not NOT_A_GRADE_AFTER.match(lowered[match.end():])]


def _terms(text: str) -> list[str]:
    return [word.lower() for word in TOKEN.findall(text)]


def _unaccented(text: str) -> bool:
    """True when the student typed without Vietnamese diacritics ("thu tuc bao luu")."""
    return fold(text) == text.lower()


def names_engineer(question: str) -> bool:
    """True when the question names the kỹ sư chuyên sâu programme, or (in a chat turn) the student set it as their level
    in «Cá nhân hóa»."""
    profile = search_profile.get()
    if profile is not None and profile.engineer:
        return True
    norm = fold if _unaccented(question) else str
    lowered = norm(" ".join(question.casefold().split()))
    return any(re.search(rf"\b{re.escape(norm(marker))}\b", lowered) for marker in ENGINEER_MARKERS)


def names_postgrad(question: str) -> bool:
    """True when the question names a postgraduate level ("thạc sĩ", "cao hoc"), or (in a chat turn) the student set
    thạc sĩ or tiến sĩ as their level in «Cá nhân hóa»; hybrid vectors use it too."""
    profile = search_profile.get()
    if profile is not None and profile.postgrad:
        return True
    norm = fold if _unaccented(question) else str
    lowered = norm(" ".join(question.casefold().split()))
    return any(re.search(rf"\b{re.escape(norm(marker))}\b", lowered) for marker in POSTGRAD_MARKERS)


def _semesters(text: str) -> set[str]:
    """Semester codes "2026.2" / "20262" as "2026.2"; version strings such as "2023.1.0" are not codes."""
    return {f"{year}.{term}" for year, term in SEMESTER.findall(text)}


def _entities(text: str) -> set[str]:
    return {value.casefold() for value in ENTITY.findall(text)}


@dataclass(frozen=True, slots=True)
class Passage:
    id: str
    source: str
    section: str
    text: str
    terms: Counter[str]
    entities: set[str]


@dataclass(frozen=True, slots=True)
class RetrievedPassage:
    passage: Passage
    score: float
    score_kind: str = "bm25"


class LinearGraphRetriever:
    """Deterministic LinearRAG-style retrieval: BM25 plus one entity-graph hop.

    The index is built on first use, not in ``__init__``: building it reads every ``input/*.md`` and took ~1.5 s of
    the desktop app's start, since the app's service is made when ``app.main`` is imported (goal 18). The app builds
    it in its warm-up thread (``StudentAdvisoryService.warm``); any attribute of the index read before then waits for
    the build. It is built on a separate object and its attributes put in place in one step, under a lock, so another
    thread never sees half an index.
    """

    def __init__(self, input_dir: Path) -> None:
        self._input_dir = input_dir
        self._build_lock = threading.Lock()

    def __getattr__(self, name: str):
        # Only called for an attribute not found: before the build, every attribute of the index.
        if name.startswith("_") or "_build_lock" not in self.__dict__:
            raise AttributeError(name)
        self.ensure_built()
        try:
            return self.__dict__[name]
        except KeyError:
            raise AttributeError(name) from None

    def ensure_built(self) -> None:
        """Build the index now unless it is built (the warm-up thread calls this)."""
        if "_built" in self.__dict__:
            return
        with self._build_lock:
            if "_built" in self.__dict__:
                return
            index = object.__new__(type(self))
            index._build(self._input_dir)
            self.__dict__.update(index.__dict__, _built=True)  # one step: no thread sees a partial index

    def _build(self, input_dir: Path) -> None:
        self.passages = self._load(input_dir)
        self.document_frequency: Counter[str] = Counter()
        self.entity_to_passages: dict[str, set[int]] = defaultdict(set)
        self.average_length = 1.0
        # Past-cohort appendix tables are searchable but left out of the corpus statistics (term frequencies, mean
        # length, passage count): the 67 K65 course tables repeat "học phần", "tín chỉ"… and shifted every other
        # passage's BM25 score, so five unrelated questions of evals/regulations/real.jsonl lost their answer
        # (2026-11-26). The statistics stay those of the corpus before the tables were indexed.
        counted = [passage for passage in self.passages if not self._uncounted(passage)]
        self.counted_passages = len(counted)
        for passage in counted:
            self.document_frequency.update(passage.terms.keys())
        for index, passage in enumerate(self.passages):
            if self._uncounted(passage):
                continue  # the tables neither give nor take the one-hop bonus: it is shared out per neighbour
            for entity in passage.entities:
                self.entity_to_passages[entity].add(index)
        if counted:
            self.average_length = sum(sum(item.terms.values()) for item in counted) / len(counted)
        self.passage_semesters = [_semesters(passage.text) for passage in self.passages]
        self.engineer_only_ids = frozenset(passage.id for passage in self.passages if ENGINEER_ONLY.search(passage.text))
        self.old_cohorts = {passage.id: covered_cohorts(passage.text) for passage in self.passages
                            if self._uncounted(passage)}
        self.scope_cohorts = {passage.id: ranges for passage in self.passages
                              if (ranges := scope_cohort_ranges(passage.text))}
        self.passage_ranges = [[(_decimal(low), _decimal(high)) for low, high in NUMBER_RANGE.findall(passage.text)]
                               for passage in self.passages]
        # A second term space without diacritics, used only for questions typed without them: the
        # accented path stays exactly as before, and "bao luu" still finds "bảo lưu".
        self.folded_terms: list[Counter[str]] = []
        self.folded_frequency: Counter[str] = Counter()
        for passage in self.passages:
            folded: Counter[str] = Counter()
            for term, count in passage.terms.items():
                folded[fold(term)] += count
            self.folded_terms.append(folded)
            if not self._uncounted(passage):
                self.folded_frequency.update(folded.keys())
        self.headings = [' ' + ' '.join(_terms(passage.section)) + ' ' for passage in self.passages]
        self.folded_headings = [fold(heading) for heading in self.headings]
        # Word and word-pair counts of the corpus, used to put diacritics back on a question typed
        # without them ("bao luu" -> "bảo lưu", "bao gom" -> "bao gồm").
        self.unigrams: Counter[str] = Counter()
        self.bigrams: Counter[tuple[str, str]] = Counter()
        self.accented_forms: dict[str, set[str]] = defaultdict(set)
        for passage in counted:
            words = _terms(passage.text)
            self.unigrams.update(words)
            self.bigrams.update(zip(words, words[1:]))
        for word in self.unigrams:
            self.accented_forms[fold(word)].add(word)

    @staticmethod
    def _uncounted(passage) -> bool:
        return passage.section.startswith("Phụ lục") and bool(OLD_COHORT.search(passage.text))

    def public_names(self, text: str) -> list[str]:
        """Names in ``text`` that the school's documents themselves use (a library, a scholarship, a building):
        public, so the personal-data filter keeps them (skills review #7). A student's own name is not in them."""
        from app.core.pii import person_names
        return [name for name in person_names(text) if any(name in passage.text for passage in self.passages)]

    def restore_diacritics(self, question: str) -> str:
        """Return the question with corpus diacritics restored, or unchanged when it already has them.

        Viterbi over the corpus' own word pairs: on the 72 labelled regulation questions typed without
        diacritics, hybrid source hit goes from 62.5% to 81.9%, the same as the accented questions.
        A partly accented question ("nghi học được không", phone keyboards) keeps its accented words and gets
        diacritics only on the bare words the corpus nearly always writes with them (``_bare``).
        """
        matches = list(TOKEN.finditer(question))
        if not matches:
            return question
        if _unaccented(question):
            options = [sorted(self.accented_forms.get(fold(m.group()), {m.group().lower()})) for m in matches]
        else:
            options = [sorted(self.accented_forms[m.group().lower()]) if self._bare(m.group().lower())
                       else [m.group().lower()] for m in matches]
            if all(choices == [m.group().lower()] for choices, m in zip(options, matches)):
                return question
        best = {word: (math.log(self.unigrams[word] + 1), [word]) for word in options[0]}
        for choices in options[1:]:
            best = {word: max(((score + math.log(self.bigrams[(previous, word)] + 0.1)
                                + 0.1 * math.log(self.unigrams[word] + 1), path + [word])
                               for previous, (score, path) in best.items()), key=lambda item: item[0])
                    for word in choices}
        restored = max(best.values(), key=lambda item: item[0])[1]
        pieces, last = [], 0
        for match, word in zip(matches, restored):
            pieces += [question[last:match.start()], match.group() if word == match.group().lower() else word]
            last = match.end()
        return "".join(pieces) + question[last:]

    def _bare(self, word: str) -> bool:
        """A word typed without its diacritics: the corpus writes it with them at least 8 times as often ("nghi" →
        "nghỉ"; its bare forms come from links); "thi", "bao" and codes stay."""
        if fold(word) != word or not word.isalpha():
            return False
        accented = max((self.unigrams[form] for form in self.accented_forms.get(word, ()) if form != word), default=0)
        return accented > 0 and self.unigrams[word] * 8 < accented

    @staticmethod
    def _split_markdown(path: Path) -> list[Passage]:
        content = path.read_text(encoding="utf-8")
        positions = [(match.start(), match.group(1).strip()) for match in HEADING.finditer(content)]
        if not positions:
            positions = [(0, path.stem.replace("_", " "))]
        passages: list[Passage] = []
        pending_headings: list[str] = []
        for index, (start, section) in enumerate(positions):
            end = positions[index + 1][0] if index + 1 < len(positions) else len(content)
            block = content[start:end].strip()
            if HEADING.fullmatch(block):
                pending_headings.append(block)
                continue
            if pending_headings:
                block = "\n\n".join((*pending_headings, block))
                pending_headings.clear()
            text = block.strip()
            if len(text) < 40:
                continue
            passages.append(Passage(
                id=f"{path.stem}:{index}:0", source=path.name,
                section=section, text=text, terms=Counter(_terms(text)), entities=_entities(text),
            ))
        return passages

    def _load(self, input_dir: Path) -> list[Passage]:
        return [passage for path in sorted(input_dir.glob("*.md")) for passage in self._split_markdown(path)]

    def search(self, question: str, limit: int) -> list[RetrievedPassage]:
        if not self.passages:
            return []
        unaccented = _unaccented(question)
        norm = fold if unaccented else str
        terms_of = self.folded_terms if unaccented else [passage.terms for passage in self.passages]
        frequency_of = self.folded_frequency if unaccented else self.document_frequency
        headings = self.folded_headings if unaccented else self.headings
        words = [norm(word) for word in _terms(question)[:MAX_QUERY_WORDS]]
        query, total = Counter(words), self.counted_passages
        phrases = set(zip(words, words[1:]))
        runs = {tuple(words[i:i + n]) for n in (1, 2, 3) for i in range(len(words) - n + 1)}
        for key, alias in QUERY_ALIASES.items():
            if tuple(norm(word) for word in key) in runs:
                alias_words = [norm(word) for word in _terms(alias)]
                for word in alias_words:
                    query[word] += ALIAS_WEIGHT
                phrases.update(zip(alias_words, alias_words[1:]))
        if QUESTION_WEIGHT != 1.0:
            folded_words = {norm(word) for word in QUESTION_WORDS}
            for word in list(query):
                if word in folded_words:
                    query[word] *= QUESTION_WEIGHT
        postgrad = names_postgrad(question)
        # Cohorts named in the question ("K68"): a passage that never mentions any of them gets only half
        # of the heading-phrase bonus, so a page that matches the topic in its title but not the asked
        # cohort does not outrank the cohort's own rules (BM25 itself is unchanged).
        cohorts = {term for term in query if COHORT.fullmatch(term)}
        # The same holds for a semester code named in the question ("học kỳ 2026.2", "20262").
        semesters = _semesters(question)
        scores: dict[int, float] = defaultdict(float)
        for index, passage in enumerate(self.passages):
            terms = terms_of[index]
            length = sum(terms.values())
            for term, query_count in query.items():
                frequency = terms.get(term, 0)
                if not frequency:
                    continue
                idf = math.log(1 + (total - frequency_of[term] + 0.5) / (frequency_of[term] + 0.5))
                scores[index] += query_count * idf * frequency * 2.5 / (frequency + 1.5 * (0.25 + 0.75 * length / self.average_length))
            heading = headings[index]
            misses_cohort = bool(cohorts) and not any(passage.terms.get(cohort) for cohort in cohorts)
            misses_semester = bool(semesters) and not semesters & self.passage_semesters[index]
            weight = 0.75 if misses_cohort or misses_semester else 1.5
            for pair in phrases:
                if ' ' + ' '.join(pair) + ' ' in heading:
                    scores[index] += weight * sum(math.log(1 + (total - frequency_of[word] + 0.5)
                                                         / (frequency_of[word] + 0.5)) for word in pair)
        numbers = grade_numbers(question)
        if numbers and scores:
            best = max(scores.values())
            for index in [index for index, score in scores.items() if score > 0]:
                # "2,5-3,19" then "3,2-3,59": a range written to two decimals runs up to the next one, so 3,195
                # still meets a table (the article states how it is rounded).
                if any(low <= number < high + 0.01 for low, high in self.passage_ranges[index] for number in numbers):
                    scores[index] += RANGE_WEIGHT * best
        if not postgrad:
            for index in scores:
                if self.passages[index].source.startswith(POSTGRAD_SOURCE):
                    scores[index] *= POSTGRAD_WEIGHT
        for index in scores:
            if OUTSIDE_MARKER in self.passages[index].source:
                scores[index] *= OUTSIDE_WEIGHT
        if self.engineer_only_ids and not names_engineer(question):
            for index in scores:
                if self.passages[index].id in self.engineer_only_ids:
                    scores[index] *= POSTGRAD_WEIGHT
        own = own_cohort(question)
        if own is not None:
            for index in scores:
                scores[index] *= cohort_factor(self.scope_cohorts.get(self.passages[index].id, ()), own)
        if self.old_cohorts:
            # Left out, not only down-weighted: a down-weighted K65 table still took a place in the list.
            for index in [index for index in scores if misses_old_cohort(self.old_cohorts.get(self.passages[index].id), question)]:
                del scores[index]
        # Preserve lexical relevance: shared generic entities must not amplify
        # each other while iterating or swamp the actual question's subject.
        lexical = dict(scores)
        seeds = [index for index, _ in sorted(lexical.items(), key=lambda item: item[1], reverse=True)[:max(2, limit // 2)]]
        bonuses: dict[int, float] = defaultdict(float)
        for seed in seeds:
            for entity in self.passages[seed].entities:
                neighbors = self.entity_to_passages[entity]
                for neighbor in neighbors:
                    if neighbor != seed and not misses_old_cohort(self.old_cohorts.get(self.passages[neighbor].id), question):
                        bonuses[neighbor] = max(bonuses[neighbor], lexical[seed] * 0.12 / max(1, len(neighbors) - 1))
        for index, bonus in bonuses.items():
            scores[index] += bonus
        selected = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:limit]
        return [RetrievedPassage(self.passages[index], round(score, 4)) for index, score in selected if score > 0]
