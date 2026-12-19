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
    "app/core/memory/dreaming.py": "redact_user_data on the sweep source (memory entries, summaries, the student's messages)",
    "app/core/memory/skill_review.py": "redact_user_data on the review source (recent turns, lessons)",
    "app/core/tasks/intents.py": "redact_user_data on the intent context (message, history, OCR text)",
    "app/core/models/llm.py": "client factory, no payload of its own",
    "app/core/models/client.py": "RoutedClient forwards a payload built by a caller above",
    "app/core/tracing.py": "wraps a client, no payload of its own",
    "app/skill_runtime/custom_skills/skill_router.py": "redact_user_data on the routing payload",
    "mcp_servers/services/document_reader/ocr.py": "an image cannot be redacted: sent only after the student agreed for that "
                                             "upload (428 before), and the question names where it goes",
    "app/skill_runtime/student_qa/service.py": "redact_user_text on the question, the previous turn and the attachment",
    "app/skill_runtime/study_projects/project_advisor.py": "redact_user_text on the project context",
}


def test_every_module_that_calls_a_model_was_reviewed():
    found = {path.relative_to(ROOT).as_posix() for folder in ("app", "skills", "desktop", "mcp_servers")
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
    # «anh Hùng» used to be listed here; since 2026-12-16 a one-word name after a form of address is hidden.
    for text in ("học tiếng Anh với cô", "ĐẠI HỌC BÁCH KHOA HÀ NỘI", "anh hùng dân tộc", "các bạn Bách Khoa",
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


def test_one_word_names_after_a_form_of_address_are_hidden():
    cases = {
        "anh Hùng": "anh [tên đã che]",
        "hỏi cô Lan xem có lịch không": "hỏi cô [tên đã che] xem có lịch không",
        "Thầy Hùng dạy có hay không?": "Thầy [tên đã che] dạy có hay không?",
        "em nhắn chị Hoa rồi, Chị Hoa chưa trả lời": "em nhắn chị [tên đã che] rồi, Chị [tên đã che] chưa trả lời",
        "gặp ông Tâm ở phòng CTSV": "gặp ông [tên đã che] ở phòng CTSV",
    }
    for text, safe in cases.items():
        assert pii.redact_user_text(text) == safe
    token = pii.own_names.set(("Đỗ Văn Thượng",))
    try:  # the student's own full name still stays next to a hidden one-word name
        assert pii.redact_user_text("Đỗ Văn Thượng nhờ anh Hùng") == "Đỗ Văn Thượng nhờ anh [tên đã che]"
    finally:
        pii.own_names.reset(token)


def test_one_word_rule_leaves_titles_places_and_subjects():
    for text in ("Anh Văn là môn bắt buộc", "đi qua phố Bà Triệu", "Bà Rịa - Vũng Tàu", "Thầy Cô Bách Khoa luôn đồng hành",
                 "cô Giáo chủ nhiệm", "gửi Thầy Hiệu trưởng", "học tiếng Anh với cô", "anh hùng dân tộc",
                 "Cô Tô đẹp lắm", "trường ở Hai Bà Trưng"):
        assert pii.redact_user_text(text) == text


def test_unaccented_full_names_after_thay_co_are_hidden():
    cases = {
        "thay nguyen van an day IT1110": "thay [tên đã che] day IT1110",
        "co tran thi binh bao em nop don": "co [tên đã che] bao em nop don",
        "Thay Le Quang Huy chua tra loi": "Thay [tên đã che] chua tra loi",
        "hoi co pham thi thu ha": "hoi co [tên đã che]",
    }
    for text, safe in cases.items():
        assert pii.redact_user_text(text) == safe


def test_unaccented_thay_co_in_ordinary_sentences_stay():
    """«thay do an» is «thay đồ án», «co le thi» is «có lẽ thì», «co do an» is «có đồ án»."""
    for text in ("thay do an tot nghiep", "co le thi minh nen hoc lai", "co do an mon hoc khong", "em muon thay le phi",
                 "thay doi lop", "co le minh nen hoc lai", "thay do an sang ky sau duoc khong"):
        assert pii.redact_user_text(text) == text


def test_street_addresses_without_a_label_are_hidden():
    cases = {
        "em ở số 12 ngõ 5 Tạ Quang Bửu, Hai Bà Trưng, Hà Nội nhé": "em ở [địa chỉ đã che] nhé",
        "nhà mình ở 45 Lê Thanh Nghị": "nhà mình ở [địa chỉ đã che]",
        "gửi về ngõ 12 phố Huế giúp em": "gửi về [địa chỉ đã che] giúp em",
        "nhà em 23 đường Giải Phóng, quận Hai Bà Trưng": "nhà em [địa chỉ đã che]",
        "phòng trọ ở hẻm 12/3 Lê Văn Sỹ": "phòng trọ ở [địa chỉ đã che]",
    }
    for text, safe in cases.items():
        assert pii.redact_user_text(text) == safe


def test_numbers_and_public_places_are_not_taken_for_addresses():
    for text in ("Trường ở số 1 Đại Cồ Việt, Hai Bà Trưng, Hà Nội", "có 2 đường đi tới thư viện",
                 "sinh viên năm 2 Bách Khoa", "phòng 203 nhà C1", "thư viện mở cửa lúc 7 giờ", "học ở D9-105",
                 "câu 3 trang 12", "Lớp 742001 học ở D9-105", "đọc điều 12 quy chế"):
        assert pii.redact_user_text(text) == text


def test_one_word_names_after_ban_em_unaccented_cues_and_alone_are_hidden():
    cases = {
        "hỏi bạn Hùng xem": "hỏi bạn [tên đã che] xem",
        "em Lan khóa dưới nhờ mình": "em [tên đã che] khóa dưới nhờ mình",
        "thay Hung chua tra loi": "thay [tên đã che] chua tra loi",
        "hoi co Lan di": "hoi co [tên đã che] di",
        "thay nguyen minh duc": "thay [tên đã che]",
        "co tran anh tuan day lop em": "co [tên đã che] day lop em",
        "Hùng bảo em nộp đơn": "[tên đã che] bảo em nộp đơn",
        "hôm qua Lan nhắn em": "hôm qua [tên đã che] nhắn em",
        "em đi cùng Mai và Hương": "em đi cùng [tên đã che] và [tên đã che]",
    }
    for text, safe in cases.items():
        assert pii.redact_user_text(text) == safe
    # The student's own one-word name, given about themselves, stays; someone else's after the same cue does not.
    assert pii.redact_user_text("mình là Thượng, Hùng bảo mình hỏi") == "mình là Thượng, [tên đã che] bảo mình hỏi"
    assert pii.redact_user_text("bạn em là Hùng") == "bạn em là [tên đã che]"
    token = pii.own_names.set(("Hùng",))
    try:  # a one-word own name stays too
        assert pii.redact_user_text("Hùng hỏi thầy Long") == "Hùng hỏi thầy [tên đã che]"
    finally:
        pii.own_names.reset(token)


def test_one_word_names_leave_places_courses_and_ordinary_sentences():
    for text in ("các bạn Bách Khoa", "em ở miền Nam", "tiếng Việt", "nước Đức", "Bình thường em học buổi sáng",
                 "Mai em thi rồi", "học An toàn thông tin", "ngành Khoa học máy tính", "môn Phương pháp tính",
                 "Trung tâm tin học", "chủ nghĩa Mác", "đi Hà Nội", "Thành phố Huế", "người Hà Giang",
                 "thay doi lop hoc", "co le minh se hoc lai", "co le anh nen hoi"):
        assert pii.redact_user_text(text) == text


def test_addresses_without_a_house_number_or_accents_are_hidden():
    cases = {
        "nhà em ở phố Huế": "nhà em ở [địa chỉ đã che]",
        "mình sống ở phường Bách Khoa, quận Hai Bà Trưng": "mình sống ở [địa chỉ đã che]",
        "em trọ ở đường Trần Đại Nghĩa": "em trọ ở [địa chỉ đã che]",
        "quê em ở Nam Định": "quê em ở [địa chỉ đã che]",
        "em o so 12 ngo 5 ta quang buu nhe": "em o [địa chỉ đã che] nhe",
        "nha minh 23 duong giai phong, hai ba trung, ha noi a": "nha minh [địa chỉ đã che] a",
    }
    for text, safe in cases.items():
        assert pii.redact_user_text(text) == safe
    for text in ("phòng đào tạo ở đường Giải Phóng phải không?", "thư viện ở phố nào", "em ở ký túc xá",
                 "so 12 cau hoi", "nha o xa truong", "trường ở phường Bách Khoa"):
        assert pii.redact_user_text(text) == text


def test_street_only_and_unaccented_home_addresses_are_hidden():
    cases = {
        "ở phố Huế": "ở [địa chỉ đã che]",
        "gặp nhau tại đường Giải Phóng nhé": "gặp nhau tại [địa chỉ đã che] nhé",
        "nhà em ở Hai Bà Trưng": "nhà em ở [địa chỉ đã che]",
        "nha em o hai ba trung": "nha em o [địa chỉ đã che]",
        "que minh o nam dinh nhe": "que minh o [địa chỉ đã che] nhe",
    }
    for text, safe in cases.items():
        assert pii.redact_user_text(text) == safe
    for text in ("trường ở phường Bách Khoa", "Trung tâm ở đường Giải Phóng", "thư viện ở phố nào", "em ở Hà Nội",
                 "nha em o xa truong", "nha em o gan truong", "nhà em ở gần trường", "em ở ký túc xá"):
        assert pii.redact_user_text(text) == text


def test_names_without_any_cue_are_hidden():
    cases = {
        "nguyen van an lop em": "[tên đã che] lop em",
        "em hoi tran thi binh roi": "em hoi [tên đã che] roi",
        "hung bao em nop don": "[tên đã che] bao em nop don",
        "hom qua hoa nhan em": "hom qua [tên đã che] nhan em",
        "Khoa bảo em nộp đơn": "[tên đã che] bảo em nộp đơn",
        "hôm qua Đông nhắn em": "hôm qua [tên đã che] nhắn em",
        "Hung bao em roi": "[tên đã che] bao em roi",
    }
    for text, safe in cases.items():
        assert pii.redact_user_text(text) == safe
    for text in ("dang thi cuoi ky", "lai thi lai mon nay", "doan van nay kho", "do thi hoa nhanh", "truong thanh hon",
                 "minh hoi thay roi", "dung bao ai", "mai hoi thay", "phong gui mail roi", "lan sau em nop",
                 "Em bảo bạn rồi", "Mình hỏi thầy rồi", "Trường bảo em nộp đơn", "Phòng Đào tạo nhắn em",
                 "Ai nói vậy", "Mọi người bảo thế", "Mẹ bảo em học", "tran thi dau hom nay", "huong dan dang ky",
                 "Chatbot nói sai", "Giảng viên bảo em nộp đơn", "Đơn xin hoãn thi", "Mẫu hỏi đáp", "Quy chế nói gì về học lại"):
        assert pii.redact_user_text(text) == text
