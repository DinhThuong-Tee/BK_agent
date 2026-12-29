"""The app's note for a CPA or GPA written with more than two decimals ("CPA 3,195 là loại gì?").

QĐ 5445/QĐ-ĐHBK Điều 7 khoản 2 and 3 round both to two decimals before anything is read off a table, so 3,195 is 3,20:
Giỏi. The passage with the bands (Điều 12) does not say so, and the model answered Khá (2026-12-30). The arithmetic is
done here, half up, and told next to the question, as the other notes of the app are."""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

_AVERAGE = re.compile(r"\b(?:cpa|gpa)\b|trung bình (?:tích lũy|học kỳ)|trung binh (?:tich luy|hoc ky)", re.I)
_LONG_DECIMAL = re.compile(r"(?<![\d,.])([0-4][,.]\d{3,6})(?![\d]|[.,/]\d)")


def rounded(text: str) -> str:
    """"3,20" for "3,195"."""
    return str(Decimal(text.replace(",", ".")).quantize(Decimal("0.01"), ROUND_HALF_UP)).replace(".", ",")


def rounding_note(question: str) -> str:
    """The note for the averages of ``question`` that must be rounded first; "" when there is none."""
    if not _AVERAGE.search(question):
        return ""
    pairs = [f"{found.replace('.', ',')} → {rounded(found)}" for found in dict.fromkeys(_LONG_DECIMAL.findall(question))]
    if not pairs:
        return ""
    return ("\n(Ghi chú của hệ thống: theo Điều 7 khoản 2 và 3 QĐ 5445/QĐ-ĐHBK (Quy chế đào tạo 2025), GPA và CPA được làm tròn tới 2 "
            f"chữ số thập phân: {'; '.join(pairs)}. Đối chiếu số đã làm tròn với bảng xếp loại hay ngưỡng, và nói rõ bước làm "
            "tròn này kèm căn cứ.)")
