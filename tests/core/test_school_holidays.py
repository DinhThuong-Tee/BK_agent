"""school_week nêu cả ngày nghỉ còn lại của năm học: hỏi nghỉ Tết mà chỉ thấy tuần này thì agent nói là không có căn cứ."""
from datetime import date

from app.core.mcp import core_tools


def test_the_later_holidays_of_the_year_are_listed_once_each():
    result = core_tools.school_week(core_tools.Day(day=date(2026, 12, 30)))
    assert result['days_off'] == {'2027-01-01': 'Tết Dương lịch'}
    assert {'from': '2027-02-01', 'to': '2027-02-14', 'name': 'Tết Nguyên đán'} in result['holidays_ahead']
    assert '- Tết Nguyên đán: 01/02/2027 đến 14/02/2027' in result['text'] and 'Quốc khánh' not in result['text']


def test_a_holiday_under_way_is_still_listed():
    ahead = core_tools.school_week(core_tools.Day(day=date(2027, 2, 10)))['holidays_ahead']
    assert ahead[0]['name'] == 'Tết Nguyên đán'
