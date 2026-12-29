"""CPA và GPA làm tròn 2 chữ số trước khi tra bảng (QĐ 5445 Điều 7 khoản 2, 3): 3,195 là 3,20, xếp loại Giỏi."""
import pytest

from app.skill_runtime.student_qa.rounding import rounded, rounding_note


@pytest.mark.parametrize('text, expected', [('3,195', '3,20'), ('3.194', '3,19'), ('2,4949', '2,49'), ('3,595', '3,60')])
def test_half_goes_up(text, expected):
    assert rounded(text) == expected


def test_the_note_names_the_rounded_number_and_its_article():
    note = rounding_note('CPA 3,195 là loại gì?')
    assert '3,195 → 3,20' in note and 'Điều 7' in note
    assert '2,495 → 2,50' in rounding_note('gpa 2.495 co bi canh bao khong')


@pytest.mark.parametrize('question', ['CPA 3,19 là loại gì?', 'Học phí 1.250.000 đồng, CPA bao nhiêu?', 'Điểm 3,195 là gì?', 'CPA là gì?'])
def test_no_note_when_there_is_nothing_to_round(question):
    assert rounding_note(question) == ''
