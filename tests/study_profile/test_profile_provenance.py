"""Dữ kiện sinh viên tự khai hay tự xác nhận không bao giờ được gắn nhãn «nhà trường / cổng trường xác nhận»
(docs/remaining_work.md, dòng Hồ sơ/PII).

Nguồn của một nút: `user-confirmed` (sinh viên gõ hoặc xác nhận bản xem trước «ghi nhận»), `google-confirmed`,
`portal-confirmed`, `derived` (suy ra), `mixed` (gộp hai nguồn). Chỉ `portal-confirmed` cho phép `course_checks` nói
`school-confirmed`, và chưa code nào ghi nguồn đó.
"""
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.skill_runtime.study_profile import task_profile
from mcp_servers.services.study_profile import course_checks, private_graph
from mcp_servers.services.study_profile import profile_query

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def graph(tmp_path, monkeypatch):
    monkeypatch.setattr(private_graph, "DB_PATH", tmp_path / "graph.sqlite3")
    return private_graph


def saved_like_ghi_nhan(graph):
    """The «ghi nhận» path: the facts the student confirmed in the preview."""
    graph.parse_and_index_document({"facts": [
        {"code": "MI1110", "credits": 4, "passed": True, "grade": "B+"},
        {"code": "IT1110", "credits": 4, "prerequisites": ["MI1110"]}],
        "semester": "20261", "used_credits": 18, "credit_limit": 24})


def test_facts_the_student_confirmed_are_never_school_confirmed(graph):
    saved_like_ghi_nhan(graph)
    sources = {node["source"] for node in profile_query.query_local_graph("")["nodes"]}
    assert sources <= {"user-confirmed", "derived"}
    report = course_checks.academic_check([{"course_code": "IT1110"}], "20261")
    assert report["status"] == "met" and report["certainty"] == "user-declared"
    assert "portal-confirmed" not in report["evidence_sources"]


def test_a_school_fact_mixed_with_a_declared_one_is_not_school_confirmed(graph):
    saved_like_ghi_nhan(graph)
    graph.upsert("semester:20261", "Học kỳ", "20261", {"semester": "20261", "credit_limit": 24}, "portal-confirmed")
    report = course_checks.academic_check([{"course_code": "IT1110"}], "20261")
    assert report["certainty"] != "school-confirmed"


def test_the_profile_table_says_who_gave_each_fact(graph):
    saved_like_ghi_nhan(graph)
    answer = task_profile.StudyProfileTaskMixin().graph_query(SimpleNamespace(query="IT1110"), {}, None).answer
    assert "Bạn xác nhận" in answer and "Cổng trường" not in answer
    assert "| user-confirmed |" not in answer and "| derived |" not in answer and "| mixed |" not in answer
    assert "Đủ điều kiện tiên quyết để học IT1110, theo dữ kiện bạn đã lưu. Đây chưa phải xác nhận từ cổng trường." in answer
    assert set(task_profile.SOURCE_LABELS) == {"user-confirmed", "google-confirmed", "portal-confirmed", "derived", "mixed"}


def test_no_code_writes_a_portal_confirmed_fact():
    """A writer of `portal-confirmed` (a QLĐT grade import, say) must be added here on purpose, with its own test that
    only data read from the portal itself gets that source."""
    readers = {"mcp_servers/services/study_profile/course_checks.py", "app/skill_runtime/study_profile/task_profile.py"}
    found = {path.relative_to(ROOT).as_posix() for folder in ("app", "skills", "desktop", "mcp_servers")
             for path in (ROOT / folder).rglob("*.py") if "portal-confirmed" in path.read_text(encoding="utf-8")}
    assert found == readers
