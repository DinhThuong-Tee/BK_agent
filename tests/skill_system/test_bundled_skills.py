"""A package shipped in user_skills/<id>/ (like study-plan) is a system skill: always on, never switched off,
deleted or replaced by an upload, and listed as built-in on the Skills page."""

import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.skill_runtime.custom_skills import routing, skills
from tests.skill_system.test_reserved_skill_ids import package

SHIPPED = Path(__file__).resolve().parents[2] / "user_skills" / "study-plan"


@pytest.fixture
def client(tmp_path):
    root = tmp_path / "skills"
    shutil.copytree(SHIPPED, root / "study-plan")
    with patch.object(skills, "SKILL_ROOT", root), patch.object(skills, "DB_PATH", tmp_path / "skills.db"):
        yield TestClient(app)


def test_shipped_package_is_listed_as_builtin(client):
    listed = {row["id"]: row for row in client.get("/v1/skills").json()["skills"]}
    assert listed["study-plan"]["builtin"] is True and listed["study-plan"]["enabled"] is True
    assert "hint" not in listed["study-plan"]  # no «/skill <id>» hint: the command is gone (owner, 2026-12-11)


def test_shipped_package_cannot_be_switched_off_deleted_or_replaced(client):
    assert client.patch("/v1/skills/study-plan", json={"enabled": False}).status_code == 409
    assert client.delete("/v1/skills/study-plan").status_code == 409
    assert skills.SKILL_ROOT.joinpath("study-plan", "skill.yaml").is_file()
    upload = client.post("/v1/skills", content=package("study-plan"), headers={"Content-Type": "application/zip"})
    assert upload.status_code == 422
    assert skills.skill_status("study-plan") == "enabled"


def test_chat_toggle_refuses_and_an_old_off_flag_is_undone(client):
    with skills.connection() as conn:
        skills.sync_folders(conn)
        conn.execute("UPDATE skills SET enabled=0 WHERE id='study-plan'")
    assert skills.skill_status("study-plan") == "enabled"
    assert "tích hợp sẵn" in routing.toggle_reply("study-plan", False).answer


def test_uploaded_skill_is_not_builtin(client):
    assert client.post("/v1/skills", content=package("on-thi"), headers={"Content-Type": "application/zip"}).status_code == 201
    assert client.post("/v1/skills/on-thi/versions/1.0.0/publish", json={}).status_code == 200
    listed = {row["id"]: row for row in client.get("/v1/skills").json()["skills"]}
    assert listed["on-thi"]["builtin"] is False and not skills.is_bundled("on-thi")
    assert client.patch("/v1/skills/on-thi", json={"enabled": False}).status_code == 200
