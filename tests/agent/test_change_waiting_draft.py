"""A message that changes the waiting calendar draft never gets the same card back (2026-12-24)."""
import pytest

from app.core.agent import rest

STATE = {'pending': {'id': 'd', 'intent': {'action': 'calendar_add', 'events': [
    {'title': 'Học tiếng Anh', 'day': '2026-12-29', 'start': '18:00', 'end': '19:00', 'room': '', 'reminder_minutes': 15}]}}}


@pytest.mark.parametrize('text', ['chuyển buổi thứ ba sang 20h', 'đổi giờ thành 8h tối', 'thêm một buổi thứ 5 nữa'])
def test_a_change_is_sent_back_with_the_sessions(text):
    words = rest.refuse_unchanged(STATE, text)
    assert 'operation=add' in words and '"start": "18:00"' in words and '"room"' not in words


@pytest.mark.parametrize('text', ['ừ cứ tiếp tục đi bạn', 'thôi hủy cái vừa rồi nha', 'xem lại bản nháp', None,
                                  'thôi, chuyển sang việc khác'])
def test_other_words_show_the_draft(text):
    assert rest.refuse_unchanged(STATE, text) == ''


def test_a_class_draft_is_left_to_its_skill():
    assert rest.refuse_unchanged({'pending': {'intent': {'action': 'class_register', 'registrations': []}}}, 'đổi lớp') == ''
    assert rest.refuse_unchanged({}, 'đổi giờ') == ''
