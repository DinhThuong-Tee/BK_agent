"""Questions that name something with several meanings under different rules ("nghỉ học được không?").

"Nghỉ học" can be missing a class, a temporary leave (bảo lưu) or leaving the university: each has its own rule, and
the answer used to pick one (the leave) and miss the others. When a question uses such a term and none of the words
that settle it, the regulations answer searches each reading too, and the answer model is told to answer every reading
briefly and ask which one applies, instead of choosing.

Add a term here when a short question keeps being answered for only one of its meanings; check first that the corpus
has a passage for every reading (each reading's ``query`` should bring it into the top results). Patterns are written
with diacritics and matched on the lower-cased message ("hoãn" is not "hoàn"); a message typed without diacritics is
matched with the folded patterns instead.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.core.routing_text import fold


@dataclass(frozen=True, slots=True)
class Reading:
    label: str   # shown to the answer model and, through it, to the student
    query: str   # searched to bring this reading's rules into the context


@dataclass(frozen=True, slots=True)
class Term:
    trigger: str               # the ambiguous wording
    settled: str               # words that already pick one reading
    readings: tuple[Reading, ...]


TERMS = (
    Term(  # "nghỉ học được không"
        trigger=r"\bnghỉ học\b",
        settled=(r"\b(?:tạm thời|bảo lưu|dài hạn|thôi học|tự nguyện|buổi|tiết|một ngày|hai ngày|hôm nay|ngày mai|"
                 r"vắng mặt|chuyên cần|điểm danh|tiếp nhận|quay lại|trở lại|kỷ luật|buộc|nguy cơ)\b"),
        readings=(
            Reading("nghỉ một hay vài buổi học (vắng mặt)", "số lần vắng mặt điểm quá trình được cộng trừ điểm học phần"),
            Reading("nghỉ học tạm thời (bảo lưu)", "nghỉ học tạm thời bảo lưu điều kiện thủ tục"),
            Reading("thôi học hẳn (tự nguyện thôi học)", "tự nguyện thôi học thủ tục"),
        ),
    ),
    Term(  # "xin hoãn được không"
        trigger=r"\b(?:tạm )?hoãn\b",
        settled=(r"\b(?:thi|kiểm tra|nghĩa vụ|quân sự|nhập ngũ|nvqs|quốc phòng|gdqp|qpan|thể chất|gdtc|học phí|"
                 r"đóng tiền|nợ|tốt nghiệp|đồ án|bảo vệ|"
                 # typed without diacritics, "hoàn" (refund, complete) folds to the same "hoan"
                 r"hoàn thành|hoàn tiền|hoàn trả|hoàn phí|hoàn lại|hoàn tất|hoàn thiện)\b"),
        readings=(
            Reading("hoãn thi cuối kỳ (vắng thi có lý do chính đáng)", "hoãn thi cuối kỳ lý do chính đáng đơn xin hoãn thi"),
            Reading("tạm hoãn nghĩa vụ quân sự", "tạm hoãn gọi nhập ngũ nghĩa vụ quân sự giấy xác nhận sinh viên"),
            Reading("hoãn, miễn học Giáo dục quốc phòng – an ninh hoặc Giáo dục thể chất",
                    "tạm hoãn miễn học giáo dục quốc phòng an ninh giáo dục thể chất"),
        ),
    ),
    Term(  # "thi lại được không": the university has no retake exam; it is one of these
        trigger=r"\bthi lại\b",
        # "chuyển ngành có phải thi lại không" asks about the transfer, not a retake (rerun of 2026-11-22).
        settled=(r"\b(?:học lại|cải thiện|thi bù|hoãn thi|vắng thi|trượt|rớt|điểm f|bị f|chưa đạt|không đạt|"
                 r"chuyển (?:ngành|chương trình|trường|cơ sở))\b"),
        readings=(
            Reading("học lại học phần bị trượt (điểm F)", "học lại học phần điểm F đăng ký học lại"),
            Reading("học cải thiện điểm học phần đã đạt", "học cải thiện điểm học phần đã đạt"),
            Reading("thi bù khi đã được hoãn thi vì lý do chính đáng", "vắng thi có lý do chính đáng thi bù hoãn thi"),
        ),
    ),
    Term(  # "lỡ không đi thi thì sao"
        trigger=r"\b(?:vắng|bỏ|nghỉ|không đi|lỡ|quên|trễ|muộn) (?:buổi )?thi\b",
        settled=r"\b(?:lý do|ốm|bệnh|tai nạn|hoãn|đơn|giấy|có phép|không phép|chính đáng)\b",
        readings=(
            Reading("vắng thi có lý do chính đáng (xin hoãn thi, thi bù)", "hoãn thi cuối kỳ lý do chính đáng thi bù"),
            Reading("vắng thi không có lý do (nhận điểm 0 cho lần thi đó)", "vắng thi không có lý do điểm 0 điểm F"),
        ),
    ),
    Term(  # "em muốn chuyển được không"
        trigger=r"\b(?:muốn|xin|được|cách|thủ tục|điều kiện|có thể) chuyển\b",
        settled=(r"\b(?:ngành|chương trình|trường|cơ sở|hình thức|lớp|khoản|tiền|ký túc|phòng|nhà|lịch|giờ|ngày|"
                 r"điểm|tín chỉ|kết quả|hồ sơ|nvqs|nghĩa vụ|sinh hoạt)\b"),
        readings=(
            Reading("chuyển ngành hoặc chuyển chương trình đào tạo", "chuyển ngành chuyển chương trình đào tạo điều kiện"),
            Reading("chuyển hình thức đào tạo", "chuyển hình thức đào tạo"),
            Reading("chuyển sang cơ sở đào tạo khác (chuyển trường)", "chuyển cơ sở đào tạo khác chuyển trường"),
        ),
    ),
    Term(  # "điểm em bị sai"
        trigger=(r"\bđiểm\b[^.?!]*\b(?:sai|nhầm|lỗi|thiếu|không đúng|bất thường|thấp bất thường)\b"
                 r"|\bthắc mắc (?:về )?điểm\b"),
        settled=(r"\b(?:phúc tra|phúc khảo|chấm lại|bài thi|cuối kỳ|quá trình|giữa kỳ|chưa lên|chưa có|"
                 r"chưa cập nhật|vào điểm|nhập điểm|đính chính)\b"),
        readings=(
            Reading("điểm thi cuối kỳ khác mong đợi (xin phúc tra bài thi)", "phúc tra điểm thi cuối kỳ đơn phúc tra"),
            Reading("giảng viên vào điểm sai (đính chính, sửa điểm)", "giảng viên vào điểm sai đính chính sửa điểm thời hạn"),
            Reading("điểm chưa lên hệ thống", "điểm chưa lên hệ thống thắc mắc điểm"),
        ),
    ),
    Term(  # "xin giấy xác nhận ở đâu"
        trigger=r"\b(?:xin|làm|cấp|lấy) (?:giấy )?xác nhận\b|\bgiấy xác nhận\b",
        settled=(r"\b(?:sinh viên|vay vốn|ngân hàng|nghĩa vụ|quân sự|nvqs|bảng điểm|kết quả|văn bằng|tốt nghiệp|"
                 r"gdqp|quốc phòng|thể chất|gdtc|tạm trú|cư trú|ký túc|hoàn thành)\b"),
        readings=(
            Reading("giấy xác nhận sinh viên (đang học)", "giấy xác nhận sinh viên"),
            Reading("xác nhận vay vốn ngân hàng chính sách", "xác nhận vay vốn ngân hàng chính sách xã hội"),
            Reading("xác nhận để tạm hoãn nghĩa vụ quân sự", "xác nhận tạm hoãn nghĩa vụ quân sự"),
            Reading("xác nhận kết quả học tập, bảng điểm, văn bằng", "xác nhận kết quả học tập bảng điểm văn bằng"),
        ),
    ),
    Term(  # "điều kiện học bổng là gì"
        trigger=r"\bhọc bổng\b",
        settled=(r"\b(?:khuyến khích|kkht|trần đại nghĩa|tđn|tài trợ|doanh nghiệp|chính sách|vượt khó|"
                 r"nước ngoài|du học|trao đổi|tiến sĩ|thạc sĩ|"
                 # "học bổng ngoài" is a sponsored one (rerun of 2026-11-22)
                 r"học bổng (?:bên )?ngoài)\b"),
        readings=(
            Reading("học bổng khuyến khích học tập (xét theo kết quả mỗi học kỳ)", "học bổng khuyến khích học tập điều kiện"),
            Reading("học bổng Trần Đại Nghĩa", "học bổng Trần Đại Nghĩa điều kiện hồ sơ"),
            Reading("học bổng tài trợ và các học bổng khác", "học bổng tài trợ doanh nghiệp các học bổng khác"),
        ),
    ),
    Term(  # "rút môn được không"
        trigger=r"\b(?:rút|hủy|huỷ|bỏ) (?:bớt )?(?:môn|học phần|lớp)\b",
        settled=r"\b(?:bị hủy|bị huỷ|không đủ|trường hủy|điều chỉnh|hạn|thời gian|đợt|sau khi học|giữa kỳ)\b",
        readings=(
            Reading("tự rút bớt học phần trong thời gian điều chỉnh đăng ký", "rút bớt học phần đã đăng ký thời gian điều chỉnh"),
            Reading("xin rút, hủy học phần sau thời hạn (làm đơn)", "đơn rút hủy đăng ký học phần"),
            Reading("lớp bị Trường hủy vì không đủ sinh viên", "lớp học phần bị hủy không đủ sinh viên"),
        ),
    ),
)


def readings(question: str) -> tuple[Reading, ...]:
    """The readings of an ambiguous question, or () when it has none or already says which one."""
    text = " ".join(unicodedata.normalize("NFC", question.lower()).split())
    unaccented = fold(text) == text
    for term in TERMS:
        trigger, settled = (fold(term.trigger), fold(term.settled)) if unaccented else (term.trigger, term.settled)
        if re.search(trigger, text) and not re.search(settled, text):
            return term.readings
    return ()


def instruction(found: tuple[Reading, ...]) -> str:
    cases = "; ".join(f"({index}) {reading.label}" for index, reading in enumerate(found, 1))
    return (f"\n(Câu hỏi này có thể hiểu theo nhiều trường hợp có quy định khác nhau: {cases}. Không tự chọn một "
            "trường hợp: trả lời ngắn từng trường hợp mà NGỮ CẢNH có quy định (1–2 câu, nêu Điều và văn bản), "
            "trường hợp nào ngữ cảnh không có thì nói chưa có thông tin, rồi hỏi sinh viên đang ở trường hợp nào.)")
