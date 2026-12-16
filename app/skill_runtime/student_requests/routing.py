"""Keyword route: composing a student application or email (the form card).

The matcher calls ``student_requests.requested_template`` through the module at call time, so tests that
patch ``chat_api.student_requests.requested_template`` still take effect.
"""
from __future__ import annotations

from app.core.skills.api import Match, Turn
from app.core.tasks.helpers import reply
from app.schemas import Citation
from app.skill_runtime.student_requests import student_requests


def match(turn: Turn) -> Match | None:
    template = student_requests.requested_template(turn.question)
    if template is None:
        return None
    if template == "" and turn.advisory_topic:
        # "Soạn đơn luôn giúp mình" right after a regulations question: that question names the procedure (T-X-01).
        from_topic = student_requests.template_in(turn.advisory_topic)
        if from_topic:
            return Match("student-requests", f"form:{from_topic}",
                         {"template_id": from_topic, "topic": turn.advisory_topic, "sources": turn.advisory_sources})
    return Match("student-requests", f"form:{template}", {"template_id": template})


def _quoted(text: str, limit: int = 80) -> str:
    text = " ".join(str(text).split())
    return f"«{text}»" if len(text) <= limit else f"«{text[:limit - 1].rstrip()}…»"


def _source_name(source) -> str:
    name = " ".join(str(source.get("title") or source.get("source") or "").split())
    article = " ".join(str(source.get("article") or "").split())
    return f"{article}, {name}" if article and name and article not in name else name or article


def respond(turn: Turn, found: Match):
    template = found.data["template_id"]
    label = student_requests.template_title(template)
    # The sentence follows how the template is handed in (T-REQ-14: a guide-only card promised an email).
    closing = {
        "email": "Điền mẫu ngay trong cuộc trò chuyện; mình sẽ tạo bản xem trước để bạn kiểm tra. "
                 "BK-Agent chỉ gửi email khi bạn bấm «Xác nhận gửi».",
        "in_person": "Điền mẫu để có đơn hoàn chỉnh; bạn in, ký và nộp trực tiếp ở nơi ghi trên thẻ.",
        "form": "Điền mẫu để có nội dung đơn; thẻ có link mẫu chính thức và nơi nộp.",
        "guide": "Việc này không cần soạn đơn hay email: thẻ ghi nơi hỏi, giấy tờ cần chuẩn bị và link chính thức.",
    }.get(student_requests.template_submission(template),
          "Chọn mẫu phù hợp trong thẻ; mình sẽ tạo bản xem trước để bạn kiểm tra.")
    topic = found.data.get("topic")
    if topic and label:
        lead = f"Theo câu hỏi vừa rồi {_quoted(topic)}, mẫu phù hợp: {label}. "
    else:
        lead = f"Mẫu phù hợp: {label}. " if label else "Mình chưa xác định được mẫu cụ thể. "
    sources = list(found.data.get("sources") or ()) if topic and label else []
    names = [name for name in dict.fromkeys(_source_name(source) for source in sources) if name]
    if names:
        # The rule that answer cited is the ground for the application (handoff with sources, T-X-01).
        closing += "\n\nCăn cứ từ câu trả lời trước: " + "; ".join(names) + "."
    result = reply(
        lead + closing,
        "needs_information",
        [{"type": "student_request_form", "template_id": template or None},
         {"type": "builtin_skill", "skill_id": "student-requests"}],
    )
    if names:
        result.citations = [Citation(**source) for source in sources]
    return result
