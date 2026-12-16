"""Fixes from reports/system_review_2026-11-18.md in core, storage and infra code (one test per finding)."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.core.tasks import intents as task_intents
from app.core.tasks import calendar_rules
from app.core.tasks import intent_schema

NOW = datetime(2026, 11, 19, 9, 0, tzinfo=timezone(timedelta(hours=7)))


@pytest.mark.parametrize("text", ["tạo lịch họp ngày 24/12 14h", "tạo lịch họp nhóm mai 14h", "tạo lịch thi 24/12/26 8h sáng"])
def test_unread_date_forms_go_to_the_model_not_the_title(text):
    """F138: "24/12" or "mai" used to stay in the title with day=None, and the app asked for the day again."""
    assert calendar_rules.simple_calendar(text, NOW) is None
    assert calendar_rules.partial_calendar(text, NOW) is None


def test_read_date_forms_still_parse_locally():
    intent = calendar_rules.simple_calendar("tạo lịch họp nhóm ngày mai 14h", NOW)
    assert intent.events[0].title == "họp nhóm" and intent.events[0].day == NOW.date() + timedelta(days=1)


@pytest.mark.parametrize("grade", ["A+", "B+", "C+", "D+"])
def test_plus_grades_are_valid(grade):
    """F110: the HUST letter scale has 9 steps; "B+" was a ValidationError."""
    fact = intent_schema.AcademicFact(code="MI1111", grade=grade, passed=True)
    assert fact.grade == grade
    assert intent_schema.AcademicFact(code="MI1111", minimum_grade=grade).minimum_grade == grade


@pytest.mark.parametrize("text", ["ok", "Ok ạ", "không"])
def test_a_short_answer_to_the_agent_question_continues_the_agent(text):
    """F022: "ok" after the agent asked became confirm, which answered "no table waiting to confirm"."""
    state = {"pending": None, "agent_run": {"id": "a", "goal": "tìm giờ trống", "status": "needs_information"}}
    intent = task_intents.extract(text, state, NOW)
    assert intent.action == "agent_run" and intent.continuation is True and intent.query == text


def test_confirm_still_confirms_a_waiting_draft():
    state = {"pending": {"id": "p", "intent": {"action": "calendar_add"}, "awaiting_confirmation": True},
             "agent_run": {"status": "needs_information"}}
    assert task_intents.extract("ok", state, NOW).action == "confirm"


def test_postgres_transcript_drops_nul(monkeypatch):
    """F133: PostgreSQL TEXT refuses NUL, so the turn was answered but its transcript was lost (500)."""
    from app import chat_postgres
    from app.db.repositories import chat_postgres as repo
    calls = []

    @contextmanager
    def fake_connection(dsn):
        yield SimpleNamespace(execute=lambda sql, params=(): calls.append(params))

    monkeypatch.setattr(chat_postgres, "connection", fake_connection)
    repo.record_exchange("dsn", "s", "r", "câu\x00hỏi", {"answer": "đáp\x00án"})
    assert calls[0][2] == "câuhỏi" and calls[1][2] == "đápán"
    assert "\x00" not in calls[1][3]  # the JSON payload escapes it as \u0000


def test_large_library_log_is_rotated_at_start(tmp_path):
    """F106: GraphRAG appends to logs/query.log and never rotates it."""
    from app.core import retention
    log = tmp_path / "query.log"
    log.write_bytes(b"x" * 50)
    (tmp_path / "query.log.1").write_bytes(b"old")
    assert retention.rotate_if_large(log, limit=10, backups=3)
    assert not log.exists()
    assert (tmp_path / "query.log.1").read_bytes() == b"x" * 50
    assert (tmp_path / "query.log.2").read_bytes() == b"old"
    small = tmp_path / "small.log"
    small.write_bytes(b"x")
    assert not retention.rotate_if_large(small, limit=10)
    assert small.exists()


def test_skill_file_that_is_not_utf8_is_unavailable_not_a_500(tmp_path, monkeypatch):
    """F116: get_enabled_skill caught only OSError; a non-UTF-8 skill.md raised a 500."""
    from app.skill_runtime.custom_skills import skills
    (tmp_path / "skill.md").write_bytes(b"\xff\xfe h\xe9 not utf-8")

    @contextmanager
    def fake_connection():
        row = {"name": "x", "version": "1.0.0", "instructions": ""}
        yield SimpleNamespace(execute=lambda *args: SimpleNamespace(fetchone=lambda: row))

    monkeypatch.setattr(skills, "connection", fake_connection)
    monkeypatch.setattr(skills, "sync_folders", lambda conn: None)
    monkeypatch.setattr(skills, "_skill_folder", lambda skill_id, version: tmp_path)
    monkeypatch.setattr(skills, "read_manifest", lambda folder: SimpleNamespace(name="x", references=[]))
    assert skills.get_enabled_skill("my-skill") is None


def test_catalogue_signature_follows_the_main_file(tmp_path, monkeypatch):
    """F060: a skill whose skill.md was deleted stayed in the cached catalogue."""
    from app.skill_runtime.custom_skills import skills
    monkeypatch.setattr(skills, "SKILL_ROOT", tmp_path)
    monkeypatch.setattr(skills, "DB_PATH", tmp_path / "missing.sqlite3")
    folder = tmp_path / "my-skill"
    folder.mkdir()
    (folder / "skill.yaml").write_text("id: my-skill", encoding="utf-8")
    (folder / "skill.md").write_text("Hướng dẫn", encoding="utf-8")
    before = skills._catalogue_signature()
    (folder / "skill.md").unlink()
    assert skills._catalogue_signature() != before


def test_skill_selector_skips_the_model_when_no_skill_is_plausible(monkeypatch):
    """F036: every advisory question paid an intent-model call while any user skill was enabled."""
    from app.skill_runtime.custom_skills import skill_router
    catalog = [{"id": "cv-review", "name": "Sửa CV", "description": "Góp ý CV xin thực tập.", "activation": ["hồ sơ xin việc"]}]
    monkeypatch.setattr(skill_router, "enabled_skill_metadata", lambda: catalog)
    monkeypatch.setattr(skill_router, "settings", SimpleNamespace(intent_api_key="k"))
    monkeypatch.setattr(skill_router, "log_skill_event", lambda *args, **kwargs: None)
    seen = []
    monkeypatch.setattr(skill_router, "decide", lambda question, items: seen.append(items) or skill_router.SkillChoice())
    assert skill_router.select_skills("Điều kiện xét tốt nghiệp là gì?") == ([], "no_plausible_skill")
    assert seen == []
    skill_router.select_skills("Góp ý giúp mình bản CV")
    skill_router.select_skills("Xem hồ sơ xin việc của mình")
    assert len(seen) == 2 and seen[0] == catalog


def test_nul_is_stripped_from_chat_and_project_input():
    # Review F133: PostgreSQL text cannot hold NUL, so it never gets past validation.
    from app.schemas import ChatRequest
    from app.skill_runtime.study_projects.project_routes import ProjectInput, ProjectPatch
    request = ChatRequest(question="Học\x00 phí?", conversation=["a\x00b"])
    assert (request.question, request.conversation) == ("Học phí?", ["ab"])
    assert ProjectInput(name="Đồ\x00 án").name == "Đồ án"
    assert ProjectPatch(student_notes="x\x00").student_notes == "x"


def test_plus_grades_rank_between_the_plain_ones():
    # Review F110: HUST uses A+, B+, C+, D+.
    from mcp_servers.services.study_profile.course_checks import GRADE_RANKS
    assert GRADE_RANKS["B"] < GRADE_RANKS["B+"] < GRADE_RANKS["A"] < GRADE_RANKS["A+"]
    assert GRADE_RANKS["F"] == 0
