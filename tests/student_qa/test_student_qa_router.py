"""Retrieval-path choice for regulation questions (app/skill_runtime/student_qa/regulations/routing.py)."""
import pytest

from app.schemas import RetrievalMode
from app.skill_runtime.student_qa.regulations.routing import QuestionRouter

LINEAR, HYBRID, GRAPH = RetrievalMode.LINEAR, RetrievalMode.HYBRID, RetrievalMode.GRAPH

CASES = [
    # Direct lookups: one passage answers them; no paid GraphRAG call.
    ("Học phí K68 bao nhiêu?", LINEAR),
    ("hoc phi k68 bao nhieu", LINEAR),
    ("Học phí và lệ phí thi lại bao nhiêu?", LINEAR),          # "và" alone is not a second question
    ("Thủ tục xin bảo lưu nộp ở đâu?", LINEAR),
    ("thu tuc xin bao luu nop o dau", LINEAR),
    ("Điều kiện tốt nghiệp là gì?", LINEAR),
    ("Hạn đăng ký học phần học kỳ 2026.2 là khi nào?", LINEAR),
    ("Số điện thoại Ban Đào tạo, email liên hệ?", LINEAR),      # a comma is not a second question
    ("Làm sao để chuyển ngành?", LINEAR),
    ("Được đăng ký tối đa bao nhiêu tín chỉ?", LINEAR),
    ("Mẫu đơn phúc khảo tải ở đâu", LINEAR),
    ("Nếu trượt môn thì phải học lại như thế nào?", LINEAR),
    # Lookups that used to fall to the "no clear signal" default and pay for GraphRAG (plan item Q1; questions
    # from evals/regulations/real.jsonl and holdout.jsonl).
    ("Đơn xin phúc tra điểm nộp cho đơn vị nào?", LINEAR),
    ("Cần chuẩn bị gì trước khi xin giấy xác nhận sinh viên?", LINEAR),
    ("Trước khi xin bảo lưu cần kiểm tra những gì?", LINEAR),
    ("CPA được tính thế nào khi sinh viên học lại một học phần?", LINEAR),
    ("Điểm rèn luyện được chấm thế nào và phân loại ra sao?", LINEAR),
    ("Thế nào là điểm liệt và vắng thi không lý do thì bị tính thế nào?", LINEAR),
    ("Đăng ký lớp bị đầy thì phải làm gì?", LINEAR),
    ("Điểm đã thi xong nhưng chưa thấy hiển thị trên hệ thống thì làm gì?", LINEAR),
    ("Học phần nào không được phúc khảo?", LINEAR),
    ("Quy định ngoại ngữ năm 2026 áp dụng cho khóa nào?", LINEAR),
    ("HUST Placement Test của K71 để làm gì và kiểm tra những kỹ năng nào?", LINEAR),
    ("Có chứng chỉ tiếng Anh rồi thì có tự động được miễn học phần ngoại ngữ không?", LINEAR),
    ("Chứng chỉ tiếng Nhật N3 của em đã đạt chuẩn ngoại ngữ đầu ra chưa?", LINEAR),
    # Relating or synthesising: add GraphRAG to the direct sources.
    ("So sánh bảo lưu và thôi học", HYBRID),
    ("Vì sao em bị cảnh báo học tập?", HYBRID),
    ("Điểm rèn luyện ảnh hưởng gì đến học bổng?", HYBRID),
    ("Tổng quan các đơn vị hỗ trợ sinh viên", HYBRID),
    ("Lộ trình học tiếng Anh cho K68 nên thế nào?", HYBRID),
    ("Học phí bao nhiêu? Hạn nộp khi nào?", HYBRID),             # two questions
    ("Bảo lưu khác gì với nghỉ học tạm thời", HYBRID),
    ("Lộ trình học tiếng Anh nên làm gì trước?", HYBRID),           # a lookup word does not hide a synthesis one
    # No clear signal: both tiers.
    ("Em muốn hỏi về học bổng", HYBRID),
    ("Hạnh kiểm của sinh viên", HYBRID),                          # "hạn" must not match inside "hạnh"
    ("Tiếp nhận tạm thời vào chương trình Kỹ sư chuyên sâu có giống công nhận chính thức không?", HYBRID),
    ("Ban Đào tạo và Ban CTSV mỗi nơi hỗ trợ việc gì?", HYBRID),
    ("Trích sao bảng điểm khác bản sao văn bằng bảng điểm tốt nghiệp thế nào?", HYBRID),
]


@pytest.mark.parametrize("question,expected", CASES)
def test_auto_plan(question, expected):
    assert QuestionRouter().plan(question, RetrievalMode.AUTO).mode is expected


def test_auto_never_drops_the_cited_sources():
    assert all(QuestionRouter().plan(q, RetrievalMode.AUTO).mode is not GRAPH for q, _ in CASES)


@pytest.mark.parametrize("mode", [LINEAR, HYBRID, GRAPH])
def test_explicit_mode_is_respected(mode):
    assert QuestionRouter().plan("So sánh bảo lưu và thôi học", mode).mode is mode
