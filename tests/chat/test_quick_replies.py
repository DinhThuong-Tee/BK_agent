"""Replies an answer asks the student to type become buttons (app/core/chat/quick_replies.py)."""
from app.core.chat import quick_replies
from pydantic import TypeAdapter

from app.schemas import ChatAction


def test_asked_replies_become_buttons_in_order():
    answer = ("Lịch bị trùng.\nĐổi giờ rồi gửi lại, hoặc nhắn “vẫn tạo” để tạo dù trùng.\n"
              "Nhắn 'tiếp tục' khi có mạng. Nhắn “vẫn tạo” lần nữa.")
    assert quick_replies.options_for(answer, []) == [
        {"label": "Vẫn tạo", "message": "vẫn tạo"}, {"label": "Tiếp tục", "message": "tiếp tục"}]


def test_templates_are_not_buttons():
    answer = "Gửi “sửa lịch số N …, chỉ buổi này”, hoặc nhắn “ID: 123456789”; nhắn “sửa lịch số 2…”."
    assert quick_replies.options_for(answer, []) == []


def test_a_confirm_card_is_not_doubled():
    actions = [{"type": "confirm_draft", "draft_id": "d", "expires_at": "x"}]
    answer = "Nhắn 'chốt lịch' để lưu, hoặc nhắn 'hủy'. Nhắn “xóa cả chuỗi” để xóa hết."
    assert quick_replies.options_for(answer, actions) == [{"label": "Xóa cả chuỗi", "message": "xóa cả chuỗi"}]


def test_attach_adds_one_valid_action():
    class Result:
        answer = "Nhắn “ghi đè lên Google” để thay."
        actions = []
    result = Result()
    quick_replies.attach(result)
    quick_replies.attach(result)
    assert result.actions == [{"type": "quick_replies", "options": [{"label": "Ghi đè lên Google", "message": "ghi đè lên Google"}]}]
    TypeAdapter(ChatAction).validate_python(result.actions[0])
