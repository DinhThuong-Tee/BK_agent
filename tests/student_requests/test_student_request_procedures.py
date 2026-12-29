"""Form/email templates take recipients, tags and form links from the Ban Đào tạo procedures table."""

import json
import re

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.paths import PROGRAM as ROOT
from app.skill_runtime.student_requests import procedures, student_requests
from tests.student_requests.test_student_requests_api import CASES, NAME, STUDENT_ID

REAL_TABLE = procedures.PROCEDURES_FILE.read_text(encoding="utf-8")
ROW_17 = next(line for line in REAL_TABLE.splitlines() if line.startswith("| 17. |"))
ROW_26 = next(line for line in REAL_TABLE.splitlines() if line.startswith("| 26. |"))
ROW_05 = next(line for line in REAL_TABLE.splitlines() if line.startswith("| 05. |"))


@pytest.fixture
def table(tmp_path, monkeypatch):
    """Point the skill at an edited copy of the real table."""
    def use(text):
        path = tmp_path / "table.md"
        path.write_text(text, encoding="utf-8")
        monkeypatch.setattr(procedures, "PROCEDURES_FILE", path)
        return path
    return use


def draft(template_id, fields=None):
    fields = CASES[template_id][0] if fields is None else fields
    return TestClient(app).post("/v1/student-requests/draft", json={"template_id": template_id, "fields": fields})


def listed():
    return {item["id"]: item for item in TestClient(app).get("/v1/student-requests").json()["templates"]}


# 1. Recipients come from the data.

def test_recipients_are_the_addresses_in_the_procedures_table():
    templates = listed()
    assert templates["tuition"]["recipient_email"] == "hung.tranle@hust.edu.vn"  # row 01 [Học phí]
    assert templates["course_withdrawal"]["recipient_email"] == "dat.nguyenquoc@hust.edu.vn"  # row 17
    assert templates["leave"]["recipient_name"] == "Ban Đào tạo — chuyên viên Nguyễn Kim Huệ"


def test_changing_the_table_changes_the_recipient(table):
    table(REAL_TABLE.replace(ROW_17, ROW_17.replace("dat.nguyenquoc@", "nguoi.moi@")))
    assert draft("course_withdrawal").json()["to"] == "nguoi.moi@hust.edu.vn"
    assert draft("registration").json()["to"] == "dat.nguyenquoc@hust.edu.vn"  # other rows untouched


def test_no_address_is_written_into_code_or_template_config():
    for path in (ROOT / "app/skill_runtime/student_requests/student_requests.py",
                 ROOT / "app/skill_runtime/student_requests/procedures.py", procedures.TEMPLATES_FILE):
        assert not re.search(r"[\w.]+@[\w.]*hust\.edu\.vn", path.read_text(encoding="utf-8")), path


# 2. No internal corpus codes reach students.

def test_nothing_shown_to_students_contains_internal_codes():
    leak = re.compile(r"\bS\d{3}\b|kb_\d|kb_\w+\.md|THAM[_ ]KHAO|DA_DOI_CHIEU|hd-thu-tuc|qd\d{3,}-\d{4}")
    shown = [json.dumps(TestClient(app).get("/v1/student-requests").json(), ensure_ascii=False)]
    shown += [json.dumps(draft(template_id).json(), ensure_ascii=False) for template_id in CASES]
    for text in shown:
        assert not leak.search(text), leak.search(text).group(0)
    assert all(item["source"]["title"].startswith("[Ban Đào tạo]") for item in listed().values())


def test_template_config_rejects_internal_codes(tmp_path):
    config = procedures.TEMPLATES_FILE.read_text(encoding="utf-8").replace(
        "Hỏi về học phí", "Hỏi về học phí (S042)", 1)
    with pytest.raises(procedures.ProcedureDataError, match="mã nội bộ"):
        procedures.parse_config(config)


@pytest.mark.parametrize("config", [
    "templates:\n  - just a string\n",
    "templates:\n  - id: hoc_phi\n    submission: guide\n",  # no title
    "templates:\n  - id: hoc_phi\n    title: Học phí\n    submission: guide\n    keywords: abc\n",
    "fields: [a]\ntemplates: []\n",
    "templates: {hoc_phi: 1}\n",
])
def test_a_template_entry_of_the_wrong_shape_is_a_data_problem(config, tmp_path):
    """Skills review 2026-12-08: such entries raised AttributeError / KeyError (a 500 on every form request)."""
    with pytest.raises(procedures.ProcedureDataError):
        procedures.parse_config(config)
    path = tmp_path / "templates.yaml"
    path.write_text(config, encoding="utf-8")
    assert procedures.routing_rules(path) == []  # routing goes on without template rules


# 3. New templates are generated correctly.

def test_course_withdrawal_follows_the_subject_format_and_links_the_official_form():
    result = draft("course_withdrawal").json()
    assert result["subject"] == f"[Rút học phần] {STUDENT_ID} – {NAME}"
    assert result["form_url"].startswith("https://husteduvn.sharepoint.com/") and result["form_url"] in ROW_17
    assert "Ảnh chụp thẻ sinh viên" in result["body"]
    assert result["body"].startswith("Kính gửi Thầy/Cô phụ trách mục [Rút học phần] – Ban Đào tạo,")
    assert "MI1111" in result["body"]


def test_change_major_uses_its_own_form_and_fields():
    result = draft("change_major").json()
    assert result["to"] == "hue.nguyenkim@hust.edu.vn"
    assert result["form_url"].endswith("DonXinChuyenNganh.docx")
    assert "Ngành / chương trình muốn chuyển sang: Khoa học máy tính" in result["body"]
    assert draft("change_major", {**CASES["change_major"][0], "target_program": ""}).status_code == 422


def test_in_person_procedures_have_no_email_recipient():
    for template_id in ("exam_deferral", "dropout"):
        result = draft(template_id).json()
        assert result["kind"] == "in_person" and result["to"] == ""
        assert "trực tiếp" in result["submit_at"] and "Nơi nộp: " + result["submit_at"] in result["body"]
        assert result["form_url"].startswith("https://")
    deferral = draft("exam_deferral").json()
    assert deferral["recipient_name"] == "Ban Đào tạo — chuyên viên Trần Thị Hạnh"
    assert deferral["see_also"][0]["url"] == "https://forms.office.com/r/QTh54tSjhm"  # thi bù, row 32


def test_grade_review_puts_the_official_form_first_and_marks_the_fallback():
    template = listed()["grade_review"]
    assert template["form_url"] == "https://ctt-sis.hust.edu.vn/Content/BieuMau/DonPhucTraQuaEmail.doc"
    result = draft("grade_review").json()
    assert result["to"] == "" and result["form_url"] == template["form_url"]
    assert result["body"].startswith("(Bản dự phòng — chép nội dung này vào mẫu đơn chính thức của trường:")
    assert "Ban Đào tạo không tiếp nhận đơn phúc tra" in result["notice"]
    assert "7 ngày" in result["notice"]


def test_every_configured_template_matches_the_current_table():
    items = procedures.templates()
    assert {item.id for item in items} == set(CASES) | {"scholarship"}
    assert all(item.available for item in items), [(item.id, item.problem) for item in items if not item.available]
    for item in items:
        data = item.data
        assert not data["form_url"] or data["form_url"].startswith("https://")
        if data["kind"] == "email":
            assert data["subject_tag"] and data["recipient_email"].endswith("@hust.edu.vn")


@pytest.mark.parametrize("text, expected", [
    ("Soạn đơn xin chuyển ngành sang Khoa học máy tính", "change_major"),
    ("Viết email xin hoãn thi cuối kỳ môn Giải tích 2", "exam_deferral"),
    ("Soạn email rút học phần MI1111", "course_withdrawal"),
    ("Soạn email hỏi thầy về các môn chuyên ngành", ""),
])
def test_routing_rules_come_from_the_template_config(text, expected):
    assert student_requests.requested_template(text) == expected


# 4. Missing data is reported, never filled in.

def test_missing_address_is_reported_and_not_invented(table):
    table(REAL_TABLE.replace(ROW_17, ROW_17.replace("dat.nguyenquoc@hust.edu.vn", "")))
    item = listed()["course_withdrawal"]
    assert item["recipient_missing"] is True and item["recipient_email"] == ""
    response = draft("course_withdrawal")
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "chưa ghi địa chỉ email" in detail and "Rút/hủy đăng ký học phần" in detail
    assert "@" not in detail


def test_missing_row_hides_the_template_and_explains_why(table):
    table(REAL_TABLE.replace(ROW_26 + "\n", ""))
    assert "change_major" not in listed()
    response = draft("change_major")
    assert response.status_code == 503
    assert "[Chuyển ngành]" in response.json()["detail"]
    assert draft("leave").status_code == 200


def test_unverified_table_is_not_used(table):
    table(REAL_TABLE.replace("verification: trang_web", "verification: THAM_KHAO", 1))
    assert listed() == {}
    assert "chưa phải văn bản đã đối chiếu" in draft("tuition").json()["detail"]


def test_pinned_recipient_must_appear_in_the_row(tmp_path):
    config = procedures.TEMPLATES_FILE.read_text(encoding="utf-8").replace(
        "    procedure: {tag: Rút học phần}\n", "    procedure: {tag: Rút học phần}\n    recipient: nguoi.khac@hust.edu.vn\n")
    path = tmp_path / "templates.yaml"
    path.write_text(config, encoding="utf-8")
    item = next(entry for entry in procedures.templates(config_path=path) if entry.id == "course_withdrawal")
    assert not item.available and "không có trong mục" in item.problem


def test_in_person_template_fails_when_the_table_no_longer_says_so(table):
    row_31 = next(line for line in REAL_TABLE.splitlines() if line.startswith("| 31. |"))
    table(REAL_TABLE.replace(row_31, row_31.replace("Nộp đơn trực tiếp tại", "Gửi đơn tới").replace("Nộp đơn kèm minh chứng", "Gửi")))
    assert "exam_deferral" not in listed()


# 5. Scholarships: guide-only card pointing where the table says (row 05), no draft.

def test_scholarship_is_a_guide_built_from_row_05():
    item = listed()["scholarship"]
    assert item["kind"] == "guide" and item["fields"] == [] and item["recipient_email"] == ""
    assert item["links"] == [{"label": "Đặt câu hỏi tại đây", "url": "https://ctsv.hust.edu.vn/#/viet-giay/1"}]
    assert item["procedure_note"] == "Nếu có thắc mắc cần liên hệ Ban Công tác sinh viên (phòng 103-104 C1)"
    assert item["links"][0]["url"] in ROW_05 and "phòng 103-104 C1" in ROW_05
    response = draft("scholarship", {})
    assert response.status_code == 422
    assert "không có mẫu đơn/email" in response.json()["detail"] and "Ban Công tác sinh viên" in response.json()["detail"]


def test_scholarship_follows_the_table(table):
    table(REAL_TABLE.replace(ROW_05, ROW_05.replace("phòng 103-104 C1", "phòng 999 C9")))
    assert "phòng 999 C9" in listed()["scholarship"]["procedure_note"]


def test_scholarship_is_hidden_when_the_row_loses_its_link(table):
    table(REAL_TABLE.replace(ROW_05, ROW_05.replace(" (https://ctsv.hust.edu.vn/#/viet-giay/1)", "")))
    assert "scholarship" not in listed()
    assert draft("scholarship", {}).status_code == 503


@pytest.mark.parametrize("text", ["Viết đơn xin học bổng khuyến khích", "Soạn đơn đăng ký học bổng"])
def test_scholarship_requests_route_to_the_guide(text):
    assert student_requests.requested_template(text) == "scholarship"
