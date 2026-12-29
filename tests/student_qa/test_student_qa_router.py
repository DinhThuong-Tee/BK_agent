"""Retrieval-path choice for regulation questions (app/skill_runtime/student_qa/regulations/routing.py)."""
import pytest

from app.schemas import GRAPH_LED_MODES, RetrievalMode
from app.skill_runtime.student_qa.regulations.routing import QuestionRouter

LINEAR, HYBRID = RetrievalMode.LINEAR, RetrievalMode.HYBRID
LOCAL, GLOBAL = RetrievalMode.LOCAL, RetrievalMode.GLOBAL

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
    # Noun phrases the agent loop's model writes as its query for one part of a question (2026-12-24).
    ("Chuẩn ngoại ngữ đầu ra K68 theo tín chỉ", LINEAR),
    ("Quy định chuẩn tiếng Anh đầu ra K68 chương trình chuẩn", LINEAR),
    ("Quy định đầu ra tiếng anh?", LINEAR),
    # Relating or synthesising: add GraphRAG to the direct sources.
    ("So sánh bảo lưu và thôi học", HYBRID),
    ("Vì sao em bị cảnh báo học tập?", HYBRID),
    ("Điểm rèn luyện ảnh hưởng gì đến học bổng?", HYBRID),
    ("Lộ trình học tiếng Anh cho K68 nên thế nào?", HYBRID),
    ("Học phí bao nhiêu? Hạn nộp khi nào?", LINEAR),             # two lookups: nothing to synthesise
    ("Bảo lưu khác gì với nghỉ học tạm thời", HYBRID),
    ("Lộ trình học tiếng Anh nên làm gì trước?", HYBRID),           # a lookup word does not hide a synthesis one
    # No clear signal: the direct sources alone (GraphRAG made these slower, not better; owner, 2026-12-30).
    ("Em muốn hỏi về học bổng", LINEAR),
    ("Hạnh kiểm của sinh viên", LINEAR),                          # "hạn" must not match inside "hạnh"
    ("Tiếp nhận tạm thời vào chương trình Kỹ sư chuyên sâu có giống công nhận chính thức không?", HYBRID),
    ("Ban Đào tạo và Ban CTSV mỗi nơi hỗ trợ việc gì?", HYBRID),
    ("Trích sao bảng điểm khác bản sao văn bằng bảng điểm tốt nghiệp thế nào?", HYBRID),
    ("đăng ký ít thì bị gì", LINEAR),
    ("rớt lần 2 thì sao", LINEAR),
    ("CPA 3,195 thì xếp loại gì?", LINEAR),
    ("Muốn chuyển sang trường khác thì thế nào?", LINEAR),         # "khác" that compares nothing
    # A picture of a whole area: GraphRAG global alone.
    ("Tổng quan các đơn vị hỗ trợ sinh viên", GLOBAL),
    ("Tổng quan các quy định về học bổng", GLOBAL),
    ("tong hop giup minh quyen loi cua sinh vien", GLOBAL),
    # What one thing is connected to: GraphRAG local alone.
    ("Mối quan hệ giữa cảnh báo học tập và học bổng", LOCAL),
    ("Điểm rèn luyện liên quan đến những gì", LOCAL),
    # A concrete fact keeps a question out of the modes that cite nothing.
    ("Tổng quan về học phí", HYBRID),
    ("Phòng Đào tạo liên quan đến những thủ tục nào?", HYBRID),
    ("Học bổng liên quan gì đến rèn luyện? Xét ra sao", HYBRID),
]


@pytest.mark.parametrize("question,expected", CASES)
def test_auto_plan(question, expected):
    assert QuestionRouter().plan(question, RetrievalMode.AUTO).mode is expected


def test_only_overviews_and_relationships_go_without_cited_sources():
    router = QuestionRouter()
    for question, expected in CASES:
        assert (router.plan(question, RetrievalMode.AUTO).mode in GRAPH_LED_MODES) == (expected in (LOCAL, GLOBAL))


@pytest.mark.parametrize("mode", [LINEAR, HYBRID, LOCAL, GLOBAL])
def test_explicit_mode_is_respected(mode):
    assert QuestionRouter().plan("So sánh bảo lưu và thôi học", mode).mode is mode
