"""Dữ liệu cá nhân và dữ liệu học tập trước khi tới model ngoài (docs/remaining_work.md, dòng Hồ sơ/PII).

Mỗi module gọi model phải nằm trong danh sách đã xem dưới đây, kèm lý do; module mới gọi model làm test này hỏng
cho tới khi có người xem payload của nó qua ``app.core.pii`` chưa. Tên người khác (cả viết HOA trên bảng điểm, cả
sau «thầy / cô / chị»), mã số, số điện thoại, email và ngày sinh bị che; tên của chính sinh viên, mã học phần, mã
lớp, phòng và điểm thì giữ (model cần chúng để trả lời).
"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.core import pii
from app.core.chat import api as chat_api

ROOT = Path(__file__).resolve().parents[2]

REVIEWED = {
    "app/core/agent/answer.py": "redact_user_data on the answer payload",
    "app/core/agent/runtime.py": "redact_user_data on the step context",
    "app/core/chat/api.py": "small talk: redact_user_text on the question; the history comes from memory.context",
    "app/core/memory/context.py": "redact_user_data on the history and the summary source",
    "app/core/memory/review.py": "redact_user_data on the review source",
    "app/core/tasks/intents.py": "redact_user_data on the intent context (message, history, OCR text)",
    "app/core/models/llm.py": "client factory, no payload of its own",
    "app/core/models/client.py": "RoutedClient forwards a payload built by a caller above",
    "app/core/tracing.py": "wraps a client, no payload of its own",
    "skills/custom_skills/scripts/skill_router.py": "redact_user_data on the routing payload",
    "skills/document_reader/scripts/ocr.py": "an image cannot be redacted: sent only after the student agreed for that "
                                             "upload (428 before), and the question names where it goes",
    "skills/student_qa/scripts/service.py": "redact_user_text on the question, the previous turn and the attachment",
    "skills/study_projects/scripts/project_advisor.py": "redact_user_text on the project context",
}


def test_every_module_that_calls_a_model_was_reviewed():
    found = {path.relative_to(ROOT).as_posix() for folder in ("app", "skills", "desktop")
             for path in (ROOT / folder).rglob("*.py") if "completions.create(" in path.read_text(encoding="utf-8")}
    assert found == set(REVIEWED)


def test_a_transcript_keeps_the_study_data_and_hides_the_people():
    text = ("BẢNG ĐIỂM\nHọ tên: ĐỖ VĂN THƯỢNG  MSSV: 20215678  Ngày sinh: 27/04/2004\n"
            "IT1110 Tin học đại cương 4 B+\nSSH1050 TƯ TƯỞNG HỒ CHÍ MINH 2 A\n"
            "Cố vấn học tập: NGUYỄN THỊ HOA, email hoa.nt@hust.edu.vn, SĐT 0912 345 678\n"
            "Lớp 742001 học ở D9-105, hỏi chị Mai Anh ở phòng CTSV")
    token = pii.own_names.set(("Đỗ Văn Thượng",))
    try:
        safe = pii.redact_user_text(text, keep=("Tư tưởng Hồ Chí Minh",))
    finally:
        pii.own_names.reset(token)
    for hidden in ("20215678", "27/04/2004", "NGUYỄN THỊ HOA", "hoa.nt@hust.edu.vn", "0912 345 678", "Mai Anh"):
        assert hidden not in safe
    for kept in ("ĐỖ VĂN THƯỢNG", "IT1110", "B+", "TƯ TƯỞNG HỒ CHÍ MINH", "742001", "D9-105", "phòng CTSV"):
        assert kept in safe
    assert "chị [tên đã che]" in safe and "Ngày sinh: [ngày sinh đã che]" in safe


def test_ordinary_words_are_not_taken_for_names():
    for text in ("học tiếng Anh với cô", "ĐẠI HỌC BÁCH KHOA HÀ NỘI", "anh Hùng", "các bạn Bách Khoa",
                 "ĐIỂM TRUNG BÌNH TÍCH LŨY: 3.21", "sinh viên năm 2 ngày 27/04/2026 nộp đơn"):
        assert pii.redact_user_text(text) == text


def test_the_greeting_reaches_the_model_redacted():
    """Today only plain greetings take this path (persona.small_talk_kinds), but the payload is redacted anyway."""
    seen = []

    def create(**request):
        seen.append(request)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Chào bạn!"))])
    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    with patch.object(chat_api.llm, "make_client", return_value=fake):
        chat_api.small_talk_answer("chào thầy Nguyễn Văn An, số em 0912345678", ["greeting"])
    sent = seen[0]["messages"][-1]["content"]
    assert "0912345678" not in sent and "Nguyễn Văn An" not in sent


def test_unaccented_names_after_a_clear_cue_and_home_addresses_are_hidden():
    cases = {
        "thầy nguyen van an day IT1110": "thầy [tên đã che] IT1110",
        "Họ tên: tran thi binh": "Họ tên: [tên đã che]",
        "gv: pham quang huy": "gv: [tên đã che]",
        "Địa chỉ: số 12 ngõ 5 Tạ Quang Bửu, Hà Nội": "Địa chỉ: [địa chỉ đã che]",
        "địa chỉ nhà em là 45 Lê Thanh Nghị": "địa chỉ nhà em là [địa chỉ đã che]",
        "quê quán: Nam Định": "quê quán: [địa chỉ đã che]",
        "dia chi: 12 ngo 5 ta quang buu": "dia chi: [địa chỉ đã che]",
    }
    for text, safe in cases.items():
        assert pii.redact_user_text(text) == safe


def test_unaccented_words_and_address_questions_are_not_hidden():
    """Unaccented «thay» / «co» are not cues: «thay do an» is «thay đồ án», «co le» is «có lẽ»."""
    for text in ("thay do an tot nghiep", "co le minh nen hoc lai", "em muon thay le phi", "thay doi lop",
                 "địa chỉ phòng đào tạo ở đâu?", "địa chỉ là gì", "gửi đơn tới địa chỉ nào?", "địa chỉ em là gì nhỉ",
                 "Phòng Đào tạo có địa chỉ ở nhà C1"):
        assert pii.redact_user_text(text) == text
