from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.routing_text import fold

from app.schemas import RetrievalMode


@dataclass(frozen=True, slots=True)
class RetrievalPlan:
    mode: RetrievalMode
    reason: str


def _words(*phrases: str) -> re.Pattern[str]:
    """Whole-word alternatives on folded text, so "hạn" does not match inside "hạnh kiểm"."""
    return re.compile(r"\b(?:" + "|".join(re.escape(fold(phrase)) for phrase in phrases) + r")\b")


class QuestionRouter:
    """Small, explainable router that avoids an extra paid LLM classification call.

    Matching is on folded text (no diacritics) with whole words, so "hoc phi bao nhieu" routes like
    "học phí bao nhiêu". Every automatic plan includes the linear tier (BM25 + vectors, with
    citations) or GraphRAG alone. Order: an overview with no concrete lookup is global; a relationship
    with no concrete lookup, asked as one question, is local; comparing or joining ideas is hybrid
    (linear + local); anything else is linear, a question with no clear signal or two lookups in one message
    too. Those used to be hybrid: with GraphRAG on, 98 answers were no better (0.854 fully right either way)
    and P95 went from 13.6 to 31.1 s (evals/report/benchmark_answers_20261223_graph.md); 40 of the 69
    questions of evals/regulations/vague.jsonl paid for it (owner, 2026-12-30). The GraphRAG-only modes have
    no citations, so a word asking for a concrete fact keeps a question out of them.
    Measured by tests/student_qa/test_student_qa_router.py.
    """

    # Direct lookups: one authoritative passage answers them.
    _direct = _words(
        "bao nhiêu", "mấy", "mức", "học phí", "lệ phí", "hạn", "hạn chót", "deadline", "khi nào", "bao giờ",
        "bao lâu", "thời gian", "ngày nào", "ở đâu", "phòng nào", "địa chỉ", "số điện thoại", "email", "liên hệ",
        "biểu mẫu", "mẫu đơn", "tải", "download", "quy trình", "thủ tục", "cách", "làm thế nào", "làm sao",
        "như thế nào", "là gì", "gồm những gì", "cần những gì", "cần gì", "hồ sơ", "điều kiện", "có được",
        "có phải", "có cần", "được không", "tối đa", "tối thiểu",
        # Lookups that fell to the "no clear signal" default and paid for GraphRAG (plan item Q1).
        "nộp cho", "đơn vị nào", "chuẩn bị gì", "cần chuẩn bị", "cần kiểm tra", "kiểm tra những gì",
        "tính thế nào", "được tính", "chấm thế nào", "ra sao", "thế nào là", "làm gì", "học phần nào", "khóa nào",
        "áp dụng cho", "được miễn", "đạt chuẩn",
        # A noun phrase the agent loop's model writes as its query ("Chuẩn ngoại ngữ đầu ra K68 theo tín chỉ") names a
        # concrete requirement: it paid for GraphRAG and about 30 s (2026-12-24).
        "đầu ra", "chuẩn ngoại ngữ", "chuẩn tiếng anh", "yêu cầu ngoại ngữ",
    )
    # A picture of a whole area: GraphRAG global search over the community reports.
    _overview = _words(
        "tổng quan", "tổng hợp", "khái quát", "nhìn chung", "nói chung", "toàn bộ", "tất cả các", "các chủ đề",
        "những chủ đề", "bức tranh chung",
    )
    # What one thing is connected to: GraphRAG local search over its entities.
    _relation = _words("liên quan", "mối quan hệ", "quan hệ giữa", "gắn với những")
    # Comparing or joining several ideas: cited passages plus GraphRAG local search.
    _compare = _words(
        "so sánh", "khác nhau", "khác gì", "giống nhau", "có giống", "mỗi nơi", "ảnh hưởng", "các đơn vị", "kết hợp", "đồng thời",
        "trường hợp nào", "những trường hợp", "vì sao", "tại sao", "lộ trình", "kế hoạch", "nên chọn", "nên ưu tiên", "ưu tiên gì",
        "lợi ích", "rủi ro",
    )
    # "Trích sao bảng điểm khác bản sao văn bằng thế nào?": the thing compared stands between the two words.
    _differs = re.compile(r"\bkhac (?!thi\b|nhu\b)(?:\w+ ){2,10}(?:the nao|nhu the nao|ra sao|o diem nao|cho nao)\b")
    # Two questions in one message.
    _second_question = re.compile(r"\?.*\S.*\?|;")

    def plan(self, question: str, requested: RetrievalMode) -> RetrievalPlan:
        if requested is not RetrievalMode.AUTO:
            return RetrievalPlan(requested, f"Người dùng đã chọn chế độ {requested.value}.")

        text = " ".join(fold(question).split())
        direct = bool(self._direct.search(text))
        overview = bool(self._overview.search(text))
        relation = bool(self._relation.search(text))
        several = bool(self._second_question.search(question))

        if overview and not direct:
            return RetrievalPlan(RetrievalMode.GLOBAL, "Câu hỏi tổng quan cả một mảng nên dùng GraphRAG global.")
        if relation and not direct and not several:
            return RetrievalPlan(RetrievalMode.LOCAL, "Câu hỏi về mối quan hệ quanh một đối tượng nên dùng GraphRAG local.")
        if overview or relation or self._compare.search(text) or self._differs.search(text):
            return RetrievalPlan(
                RetrievalMode.HYBRID,
                "Câu hỏi cần liên kết hoặc tổng hợp nhiều ý nên dùng cả nguồn trực tiếp lẫn GraphRAG.",
            )
        if direct:
            return RetrievalPlan(
                RetrievalMode.LINEAR,
                "Câu hỏi tra cứu thông tin cụ thể nên ưu tiên nguồn trực tiếp (BM25 + vector).",
            )
        return RetrievalPlan(
            RetrievalMode.LINEAR,
            "Câu hỏi không cần tổng hợp nhiều văn bản nên dùng nguồn trực tiếp (BM25 + vector).",
        )
