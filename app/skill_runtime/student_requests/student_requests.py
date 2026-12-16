from __future__ import annotations

import re
import unicodedata
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.skill_runtime.student_requests import procedures


router = APIRouter(prefix="/v1/student-requests", tags=["student requests"])

# Templates are defined in config/student_request_templates.yaml; recipients, subject tags, places and official
# form links come from the Ban Đào tạo procedures table (see procedures.py). These are drafts only: the app does
# not send email, call a model, or retain student details.
PUBLIC_KEYS = ("id", "title", "description", "kind", "procedure", "subject_tag", "recipient_name", "recipient_email",
               "recipient_missing", "submit_at", "procedure_note", "form_url", "links", "see_also", "fields",
               "notice", "source")


def configured_templates() -> list[procedures.Template]:
    """The templates, or 503 with the reason when the configuration itself cannot be read (plan item D3)."""
    try:
        return procedures.templates()
    except procedures.ProcedureDataError as error:
        raise HTTPException(503, f"Mẫu đơn/email tạm thời chưa dùng được: {error}") from None


def template_title(template_id: str | None) -> str | None:
    """Title of a configured template, available or not (chat routing only needs the label)."""
    try:
        return next((item.title for item in procedures.templates() if item.id == template_id), None)
    except procedures.ProcedureDataError:
        return None  # the card explains the problem when it loads the templates


def template_submission(template_id: str | None) -> str | None:
    """How a configured template is handed in: email, in_person, form or guide (no draft)."""
    try:
        return next((item.submission for item in procedures.templates() if item.id == template_id), None)
    except procedures.ProcedureDataError:
        return None


def requested_template(text: str) -> str | None:
    """Route explicit document/email composition requests into chat UI."""
    # Whole-word rules on folded text (see app/core/routing_text.py); measured by evals/routing/keyword_cases.jsonl.
    from app.core.routing_text import looks_like_question, rule_text
    from app.core.tasks.calendar_rules import calendar_command
    value = rule_text(text)
    # "Soạn email gửi phòng CTSV hỏi vì sao…": the question words after "hỏi" are what the email asks,
    # so only the words before "hỏi" decide whether the message itself is a question.
    asks_in_email = re.match(r"(?:(?:hay|giup (?:toi|minh|em)|nho(?: ban)?)\s+)?(?:soan|viet|draft)\b(?:(?!\bhoi\b).)*"
                             r"\b(?:don|e-?mail|mail|thu)\b(?:(?!\bhoi\b).)*\bhoi\b", value)
    head = value[:asks_in_email.end()] if asks_in_email else text
    if looks_like_question(head) or re.search(r"\bquy trinh\b", value):
        return None
    # "Làm đơn gửi ai", "nộp đơn ở đâu": asks where a form goes, which the regulations answer (evaluation of 2026-11-20).
    if re.search(r"\b(?:gui|nop)\s+(?:cho\s+)?(?:ai|dau|o dau|phong nao|don vi nao)\b", value):
        return None
    if calendar_command(text) or re.search(r"^(?:(?:hay|giup (?:toi|minh|em)|cho (?:toi|minh|em))\s+)*nhac\b", value):
        return None  # "Tạo lịch nhắc nộp đơn…" is a calendar task whose title mentions a form
    helper = r"(?:(?:giup|ho)(?:\s+(?:toi|minh|em))?\s+)?(?:(?:mot|cai|ban|la)\s+)?(?:mau\s+)?"
    composing = (re.search(r"\b(?:soan|tao|viet|lam|draft)\s+" + helper + r"(?:don|e-?mail|mail)\b", value)
                 or re.search(r"\b(?:soan|viet|draft)\s+" + helper + r"thu\b", value)
                 or re.search(r"\bdien\s+(?:vao\s+)?(?:mau\s+)?don\b", value))
    asks_for_form = (re.search(r"\bmau don\b", value)
                     or re.search(r"^(?:(?:toi|em|minh)\s+)?(?:can|muon|xin)\s+(?:mot\s+)?(?:la\s+|mau\s+)?don\b", value))
    if not (composing or asks_for_form):
        return None
    return template_in(text) or ""


def template_in(text: str) -> str | None:
    """The template whose keywords the text names, if any; does not check that the text asks for a form.

    Keywords live with each template in the YAML, in priority order (phúc tra before đăng ký, …)."""
    from app.core.routing_text import rule_text
    value = rule_text(text)
    for template_id, patterns in procedures.routing_rules():
        if any(re.search(rf"\b(?:{pattern})\b", value) for pattern in patterns):
            return template_id
    return None


class DraftRequest(BaseModel):
    template_id: str = Field(min_length=1, max_length=40)
    fields: dict[str, str] = Field(default_factory=dict)


def _clean(value: str) -> str:
    return "\n".join(line.strip() for line in value.replace("\r", "").split("\n")).strip()


def _one_line(value: str) -> str:
    """For the subject line: line/paragraph separators (U+2028, U+2029) and control characters become spaces."""
    return " ".join("".join(" " if unicodedata.category(char) in ("Zl", "Zp", "Cc") else char for char in value).split())


@router.get("")
def list_templates() -> dict[str, list[dict[str, Any]]]:
    return {"templates": [{key: item.data[key] for key in PUBLIC_KEYS}
                          for item in configured_templates() if item.available]}


def _email_body(template: dict, fields: dict[str, str], name: str, student_id: str) -> str:
    tag = template["subject_tag"]
    greeting = f"Kính gửi Thầy/Cô phụ trách mục [{tag}] – {procedures.OFFICE}," if tag else f"Kính gửi {template['recipient_name']},"
    details = [f"- {item['label']}: {fields[item['name']]}" for item in template["fields"]
               if fields.get(item["name"]) and item["name"] not in ("full_name", "student_id")]
    lines = [greeting, "", f"Em là {name}, MSSV {student_id}.",
             template["purpose"] or "Em xin phép được hỏi/hỗ trợ về nội dung sau:", *details]
    if template["attachments"]:
        lines += ["", "Em xin gửi kèm:", *["- " + item for item in template["attachments"]]]
    lines += ["", "Kính mong Thầy/Cô xem xét và hướng dẫn giúp em.", "", "Em xin cảm ơn.", name, f"MSSV: {student_id}"]
    return "\n".join(lines)


def _form_body(template: dict, fields: dict[str, str], name: str) -> str:
    lines = []
    if template["form_url"]:
        lines += ["(Bản dự phòng — chép nội dung này vào mẫu đơn chính thức của trường: " + template["form_url"] + ")", ""]
    lines += [template["heading"] or template["title"].upper(), "", "Kính gửi: " + template["recipient_name"], ""]
    lines += [f"{item['label']}: {fields.get(item['name'], '')}" for item in template["fields"] if item["name"] != "details"]
    detail_label = next((item["label"] for item in template["fields"] if item["name"] == "details"), "")
    if detail_label:
        lines += ["", detail_label + ":", fields.get("details", "")]
    lines += ["", "Kính đề nghị đơn vị xem xét và giải quyết cho em theo quy định.", "", "Em xin cảm ơn.", "",
              "Hà Nội, ngày ...... tháng ...... năm ......", "Người làm đơn", "(Ký và ghi rõ họ tên)", name]
    if template["submit_at"]:
        lines += ["", "Nơi nộp: " + template["submit_at"]]
    return "\n".join(lines)


@router.post("/draft")
def create_draft(request: DraftRequest) -> dict[str, Any]:
    return build_draft(request.template_id, request.fields)


def build_draft(template_id: str, raw_fields: dict[str, str]) -> dict[str, Any]:
    """The preview shown to the student; mail_send.py rebuilds exactly this before sending."""
    item = next((entry for entry in configured_templates() if entry.id == template_id), None)
    if item is None:
        raise HTTPException(404, "Không tìm thấy mẫu email.")
    if not item.available:
        raise HTTPException(503, f"Mẫu «{item.title}» tạm thời chưa dùng được: {item.problem}")
    template = item.data
    if template["kind"] == "guide":
        raise HTTPException(422, f"«{item.title}» không có mẫu đơn/email để soạn. {template['procedure_note']}.")
    if template["recipient_missing"]:
        source = template["source"]
        raise HTTPException(422, f"Bảng thủ tục của {procedures.OFFICE} chưa ghi địa chỉ email cho «{template['procedure']}». "
                                 f"BK-Agent không tự điền địa chỉ; xem «{source['title']}» ({source['url']}).")

    fields = {key: _clean(value)[:4000] for key, value in raw_fields.items()}
    allowed = {entry["name"] for entry in template["fields"]}
    if set(fields) - allowed:
        raise HTTPException(422, "Mẫu email nhận trường thông tin không hợp lệ.")
    missing = [entry["label"] for entry in template["fields"] if entry["required"] and not fields.get(entry["name"], "")]
    if missing:
        raise HTTPException(422, "Vui lòng điền: " + ", ".join(missing))

    name = _one_line(fields.get("full_name", ""))
    student_id = _one_line(fields.get("student_id", ""))
    if template["kind"] == "email":
        # Subject format required by the procedures article: "[Hạng mục viết tắt] MSSV – Họ và tên".
        subject = f"[{template['subject_tag']}] {student_id} – {name}"
        body = _email_body(template, fields, name, student_id)
    else:
        subject = f"[{template['title']}] {student_id} – {name}"
        body = _form_body(template, fields, name)
    return {
        "kind": template["kind"],
        "to": template["recipient_email"] if template["kind"] == "email" else "",
        "recipient_name": template["recipient_name"],
        "subject": subject,
        "body": body,
        "notice": template["notice"],
        "submit_at": template["submit_at"],
        "procedure_note": template["procedure_note"],
        "form_url": template["form_url"],
        "see_also": template["see_also"],
        "source": template["source"],
    }


# Sending through the student's own mailbox: off unless STUDENT_MAIL_SEND_ENABLED, and only after the student
# confirms on the card (see mail_send.py). Part of this skill's router, so app/main.py needs no new import.
from app.skill_runtime.student_requests import mail_send  # noqa: E402

router.include_router(mail_send.router)
