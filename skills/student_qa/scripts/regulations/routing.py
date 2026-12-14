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
    citations); GraphRAG is added when the question asks to relate or synthesise. A pure graph plan
    is used only when the caller asks for it. Measured by tests/student_qa/test_student_qa_router.py.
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
    )
    # Relationship and synthesis: GraphRAG's entity/community context helps.
    _graph = _words(
        "so sánh", "khác nhau", "khác gì", "giống nhau", "liên quan", "ảnh hưởng", "tổng quan", "toàn bộ",
        "tất cả các", "các đơn vị", "mối quan hệ", "kết hợp", "đồng thời", "trường hợp nào", "những trường hợp",
        "vì sao", "tại sao", "lộ trình", "kế hoạch", "nên chọn", "ưu tiên", "tổng hợp", "lợi ích", "rủi ro",
    )
    # Two questions in one message.
    _second_question = re.compile(r"\?.*\S.*\?|;")

    def plan(self, question: str, requested: RetrievalMode) -> RetrievalPlan:
        if requested is not RetrievalMode.AUTO:
            return RetrievalPlan(requested, f"Người dùng đã chọn chế độ {requested.value}.")

        text = " ".join(fold(question).split())
        direct = bool(self._direct.search(text))
        graph = bool(self._graph.search(text))
        several = bool(self._second_question.search(question))

        if graph or several:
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
            RetrievalMode.HYBRID,
            "Chưa rõ dạng câu hỏi nên dùng cả nguồn trực tiếp lẫn GraphRAG.",
        )
