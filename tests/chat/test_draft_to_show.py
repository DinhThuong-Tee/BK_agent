"""«Bạn vẫn còn một bản nháp đang chờ» chỉ đi kèm khi có bản nháp để xem lại."""
from app.core.tasks.task_agent import draft_to_show


def test_work_that_stopped_before_its_preview_is_no_draft():
    assert draft_to_show({'id': 'a', 'intent': {}}, 'needs_information') is False
    assert draft_to_show(None, 'done') is False


def test_a_preview_or_a_sign_in_under_way_is_one():
    assert draft_to_show({'id': 'a', 'awaiting_confirmation': True}, 'needs_information') is True
    assert draft_to_show({'id': 'a', 'confirmed': True}, 'done') is True
    assert draft_to_show({'id': 'a'}, 'authentication_required') is True
