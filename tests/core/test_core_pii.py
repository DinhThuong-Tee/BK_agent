"""Lock the redaction result measured before moving PII rules to core."""

from app.core import pii
from app.core import pii as core_pii


def test_redaction_sample_matches_pre_move_output():
    sample = (
        "MSSV 2026123456; SDT +84(0)24 3869 3108; "
        "email sv@example.edu.vn; ten Nguyễn Văn An; "
        "password=Secret123; token=abc123456789."
    )
    expected = (
        "MSSV [mã định danh đã che]; SDT [số điện thoại đã che]; "
        "email [email đã che]; ten [tên đã che]; "
        "password=[bí mật đã che]; token=[bí mật đã che]"  # F025: a password now stops at ";", which stays
    )
    assert pii.redact_user_text is core_pii.redact_user_text
    assert pii.redact_user_data is core_pii.redact_user_data
    assert pii.redact_user_text(sample) == expected


def test_names_are_found_by_cue_and_wider_surname_list():
    """F025: a name after "họ tên" or of another person is hidden whatever the surname or case. The student's own
    name, given about themselves, stays (owner, 2026-12-03: the memory keeps a full name)."""
    assert pii.redact_user_text("Em là Trịnh Văn Hùng") == "Em là Trịnh Văn Hùng"
    assert pii.redact_user_text("Chào bạn, tên mình là trịnh văn hùng") == "Chào bạn, tên mình là trịnh văn hùng"
    assert pii.redact_user_text("họ tên: Hà Thu Trang") == "họ tên: [tên đã che]"
    assert pii.redact_user_text("bạn em là Trịnh Văn Hùng") == "bạn em là [tên đã che]"
    assert pii.redact_user_text("Thầy Đinh Công Minh dạy") == "Thầy [tên đã che] dạy"
    token = pii.own_names.set(("Trịnh Văn Hùng",))
    try:  # the student's own name, known from «Cá nhân hóa» or the memory, stays wherever it appears
        assert pii.redact_user_text("Trịnh Văn Hùng hỏi thầy Đinh Công Minh") == "Trịnh Văn Hùng hỏi thầy [tên đã che]"
    finally:
        pii.own_names.reset(token)
    # Place names and ordinary sentences stay readable.
    assert pii.redact_user_text("Đại học Bách khoa Hà Nội") == "Đại học Bách khoa Hà Nội"
    assert pii.redact_user_text("em là sinh viên năm 2") == "em là sinh viên năm 2"


def test_password_with_spaces_is_hidden_whole():
    """F025: only the first word of "hoa hong 99" used to be hidden."""
    assert pii.redact_user_text("mật khẩu là hoa hong 99\nxin cảm ơn") == "mật khẩu là [bí mật đã che]\nxin cảm ơn"


def test_app_uuids_pass_through_but_student_numbers_next_to_them_do_not():
    """A UUID whose segment is all digits used to be partly masked, so the model could not name the event."""
    ids = ["00000000-0000-4000-8000-000000000002", "15569bd7-f4d5-4a29-85e3-315713341214",
           "78706668-2bcb-4170-8768-48e0251b7fe1"]
    for value in ids:
        assert pii.redact_user_text(value) == value
        assert pii.redact_user_data({"last_calendar_event_id": value}) == {"last_calendar_event_id": value}
    assert pii.redact_user_text(f"lịch {ids[1]} của MSSV 2026123456, gọi 0912345678") == (
        f"lịch {ids[1]} của MSSV [mã định danh đã che], gọi [số điện thoại đã che]")
    # Not a UUID: a bare 12-digit run, or a UUID-like string with an extra segment, is still masked.
    assert pii.redact_user_text("mã 315713341214") == "mã [mã định danh đã che]"
    assert "315713341214" not in pii.redact_user_text("15569bd7-f4d5-4a29-85e3-315713341214-315713341214")


def test_a_school_place_named_after_a_person_is_kept_and_the_person_or_address_is_not():
    # don06 of evals/agent/multi_step.jsonl: the drafted email read "thư viện [tên đã che]".
    for text in ("Họp nhóm lúc 14h ở thư viện Tạ Quang Bửu.", "Thư viện Tạ Quang Bửu mở cửa lúc 7 giờ",
                 "THƯ VIỆN TẠ QUANG BỬU", "gặp nhau ở cổng Trần Đại Nghĩa nhé"):
        assert pii.redact_user_text(text) == text
    for text in ("bạn Tạ Quang Bửu nhắn em", "sách của Tạ Quang Bửu", "thư viện của Tạ Quang Bửu"):
        assert "Tạ Quang Bửu" not in pii.redact_user_text(text)
    assert pii.redact_user_text("em ở số 12 ngõ 5 Tạ Quang Bửu") == "em ở [địa chỉ đã che]"
    assert pii.redact_user_text("Nguyễn Văn An ở thư viện Tạ Quang Bửu") == "[tên đã che] ở thư viện Tạ Quang Bửu"
