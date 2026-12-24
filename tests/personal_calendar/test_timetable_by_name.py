"""A class asked for by the course's name: «bóng đá 1 2 có những lớp nào» said there was none (2026-12-24)."""
from __future__ import annotations

from mcp_servers.services.timetable_lookup import lookup

ROWS = [{"course_code": code, "title": title} for code, title in (
    ("PE2201", "Bóng đá 1"), ("PE2202", "Bóng đá 2"), ("PE3203", "Chuyên sâu Bóng đá 3"),
    ("MI1121", "Giải tích II"), ("MI1131", "Giải tích III"), ("XX1000", "Toán"))]


def test_names_and_their_numbers():
    assert lookup.codes_by_name(ROWS, "bóng đá 1 2 có những lớp nào") == ["PE2201", "PE2202"]
    assert lookup.codes_by_name(ROWS, "bong da 1 va 2") == ["PE2201", "PE2202"]
    assert lookup.codes_by_name(ROWS, "giải tích 2 thứ 3") == ["MI1121"]
    assert lookup.codes_by_name(ROWS, "giải tích III") == ["MI1131"]


def test_a_name_with_no_number_means_all_and_the_longest_name_wins():
    assert lookup.codes_by_name(ROWS, "lớp bóng đá") == ["PE2201", "PE2202"]
    assert lookup.codes_by_name(ROWS, "chuyên sâu bóng đá 3") == ["PE3203"]


def test_ordinary_words_name_no_course():
    for text in ("thời khóa biểu của tôi kỳ này", "tuần 12", "lớp toán", "giải tích 1"):
        assert lookup.codes_by_name(ROWS, text) == []
