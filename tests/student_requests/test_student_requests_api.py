"""Freeze the existing form-preview API before introducing the trusted wrapper."""

import builtins
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.tasks import intents as task_intents
from app.skill_runtime.student_requests import student_requests
from app.skill_runtime.student_qa import telemetry
from app.core.settings import ROOT
from app.skill_runtime.student_qa import service


NAME = "Sinh Viên Mẫu"
STUDENT_ID = "2099001234"
BASE = {"full_name": NAME, "student_id": STUDENT_ID}
# (fields, kind, recipient read from the Ban Đào tạo procedures table, subject tag)
CASES = {
    "registration": ({**BASE, "details": "Xin hướng dẫn"}, "email", "dat.nguyenquoc@hust.edu.vn", "Đăng ký học tập"),
    "tuition": ({**BASE, "semester": "20991", "details": "Xin hướng dẫn"}, "email", "hung.tranle@hust.edu.vn", "Học phí"),
    "leave": ({**BASE, "details": "Xin hướng dẫn"}, "email", "hue.nguyenkim@hust.edu.vn", "Nghỉ học"),
    "grade_review": ({**BASE, "course_code": "IT1110", "class_code": "123456", "semester": "20991",
                      "exam_type": "Viết", "details": "Xin xem lại"}, "form", "", "Đơn xin phúc tra điểm"),
    "course_withdrawal": ({**BASE, "course_code": "MI1111", "semester": "20991", "details": "Trùng lịch"},
                          "email", "dat.nguyenquoc@hust.edu.vn", "Rút học phần"),
    "return_to_study": ({**BASE, "details": "Xin trở lại học"}, "email", "hue.nguyenkim@hust.edu.vn", "Tiếp nhận học"),
    "change_major": ({**BASE, "current_program": "Cơ khí", "target_program": "Khoa học máy tính", "details": "Phù hợp"},
                     "email", "hue.nguyenkim@hust.edu.vn", "Chuyển ngành"),
    "dropout": ({**BASE, "details": "Lý do gia đình"}, "in_person", "", "Đơn xin thôi học, rút hồ sơ"),
    "exam_deferral": ({**BASE, "course_code": "MI1111", "class_code": "123456", "semester": "20991", "details": "Ốm"},
                      "in_person", "", "Đơn xin hoãn thi cuối kỳ"),
}


def test_list_templates_keeps_the_four_original_choices_and_adds_data_driven_ones():
    response = TestClient(app).get("/v1/student-requests")
    assert response.status_code == 200
    templates = {item["id"]: item for item in response.json()["templates"]}
    assert set(templates) == set(CASES) | {"scholarship"}  # scholarship is guide-only: no draft
    assert {"registration", "tuition", "leave", "grade_review"} <= set(templates)
    assert templates["grade_review"]["recipient_email"] == ""
    assert all((item["fields"] or item["kind"] == "guide") and item["source"]["title"] and item["source"]["url"].startswith("https://")
               for item in templates.values())


@pytest.mark.parametrize("template_id", CASES)
def test_draft_preserves_existing_template_output(template_id):
    fields, kind, recipient, subject_tag = CASES[template_id]
    response = TestClient(app).post("/v1/student-requests/draft", json={"template_id": template_id, "fields": fields})
    assert response.status_code == 200
    draft = response.json()
    assert set(draft) == {"kind", "to", "recipient_name", "subject", "body", "notice", "submit_at",
                          "procedure_note", "form_url", "see_also", "source"}
    assert draft["kind"] == kind
    assert draft["to"] == recipient
    assert draft["subject"] == f"[{subject_tag}] {STUDENT_ID} – {NAME}"
    assert NAME in draft["body"] and STUDENT_ID in draft["body"]
    assert fields["details"] in draft["body"]
    assert draft["notice"] or draft["procedure_note"] or draft["see_also"] or kind == "email"


@pytest.mark.parametrize("template_id", CASES)
def test_draft_rejects_missing_and_extra_fields(template_id):
    fields = CASES[template_id][0]
    client = TestClient(app)
    missing = {key: value for key, value in fields.items() if key != "full_name"}
    assert client.post("/v1/student-requests/draft", json={"template_id": template_id, "fields": missing}).status_code == 422
    assert client.post("/v1/student-requests/draft", json={"template_id": template_id, "fields": {**fields, "unknown": "x"}}).status_code == 422


def test_draft_rejects_unknown_template():
    response = TestClient(app).post("/v1/student-requests/draft", json={"template_id": "unknown", "fields": {}})
    assert response.status_code == 404


def test_preview_does_not_import_mail_clients_call_model_trace_or_network():
    client = TestClient(app)
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "smtplib" or name.startswith("googleapiclient") or name.startswith("gmail"):
            raise AssertionError("draft must not import a mail client")
        return original_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=guarded_import), \
         patch("socket.create_connection", side_effect=AssertionError("draft must not open a network connection")), \
         patch.object(service, "OpenAI", side_effect=AssertionError("draft must not call the answer model")), \
         patch.object(task_intents, "OpenAI", side_effect=AssertionError("draft must not call the intent model")), \
         patch.object(telemetry, "record_regulations_trace", side_effect=AssertionError("draft must not emit trace")):
        assert client.get("/v1/student-requests").status_code == 200
        for template_id, (fields, _, _, _) in CASES.items():
            assert client.post("/v1/student-requests/draft", json={"template_id": template_id, "fields": fields}).status_code == 200


def test_a_broken_template_file_does_not_break_the_chat(tmp_path, monkeypatch):
    """Plan item D3: a YAML error used to make every form-related chat message a 500."""
    from app.skill_runtime.student_requests import procedures, student_requests
    broken = tmp_path / "templates.yaml"
    broken.write_text("templates:\n  - id: tuition\n    title: [không đóng ngoặc\n", encoding="utf-8")
    monkeypatch.setattr(procedures, "TEMPLATES_FILE", broken)
    assert procedures.routing_rules() == []
    assert student_requests.requested_template("Soạn đơn xin phúc tra điểm") == ""  # the card lists and explains
    assert student_requests.template_title("tuition") is None
    client = TestClient(app)
    listing = client.get("/v1/student-requests")
    assert listing.status_code == 503 and "lỗi cú pháp (dòng" in listing.json()["detail"]
    draft = client.post("/v1/student-requests/draft", json={"template_id": "tuition", "fields": {}})
    assert draft.status_code == 503
