"""A package shipped in user_skills/<id>/ is a system skill: always on, never switched off,
deleted or replaced by an upload, and listed as built-in on the Skills page."""

import io
import zipfile
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.skill_runtime.custom_skills import routing, skills
from tests.skill_system.test_reserved_skill_ids import package


@pytest.fixture
def client(tmp_path):
    root = tmp_path / "skills"
    with zipfile.ZipFile(io.BytesIO(package("goi-kem"))) as archive:
        archive.extractall(root / "goi-kem")
    with patch.object(skills, "SKILL_ROOT", root), patch.object(skills, "DB_PATH", tmp_path / "skills.db"):
        yield TestClient(app)


def test_shipped_package_is_listed_as_builtin(client):
    listed = {row["id"]: row for row in client.get("/v1/skills").json()["skills"]}
    assert listed["goi-kem"]["builtin"] is True and listed["goi-kem"]["enabled"] is True
    assert "hint" not in listed["goi-kem"]  # no «/skill <id>» hint: the command is gone (owner, 2026-12-11)


def test_shipped_package_cannot_be_switched_off_deleted_or_replaced(client):
    assert client.patch("/v1/skills/goi-kem", json={"enabled": False}).status_code == 409
    assert client.delete("/v1/skills/goi-kem").status_code == 409
    assert skills.SKILL_ROOT.joinpath("goi-kem", "skill.yaml").is_file()
    upload = client.post("/v1/skills", content=package("goi-kem"), headers={"Content-Type": "application/zip"})
    assert upload.status_code == 422
    assert skills.skill_status("goi-kem") == "enabled"


def test_chat_toggle_refuses_and_an_old_off_flag_is_undone(client):
    with skills.connection() as conn:
        skills.sync_folders(conn)
        conn.execute("UPDATE skills SET enabled=0 WHERE id='goi-kem'")
    assert skills.skill_status("goi-kem") == "enabled"
    assert "tích hợp sẵn" in routing.toggle_reply("goi-kem", False).answer


def test_uploaded_skill_is_not_builtin(client):
    assert client.post("/v1/skills", content=package("on-thi"), headers={"Content-Type": "application/zip"}).status_code == 201
    assert client.post("/v1/skills/on-thi/versions/1.0.0/publish", json={}).status_code == 200
    listed = {row["id"]: row for row in client.get("/v1/skills").json()["skills"]}
    assert listed["on-thi"]["builtin"] is False and not skills.is_bundled("on-thi")
    assert client.patch("/v1/skills/on-thi", json={"enabled": False}).status_code == 200


def test_the_row_of_a_package_that_became_built_in_is_forgotten(client):
    """study-plan was a package until 2026-12-28: its row in the student's database must not show it as an upload."""
    with skills.connection() as conn:
        conn.execute("INSERT INTO skills(id, version, name, description, instructions) VALUES ('study-plan', '1.0.0', 'x', 'x', '')")
        conn.execute("INSERT INTO skill_versions(id, version, status, content_hash, storage_path) "
                     "VALUES ('study-plan', '1.0.0', 'published', 'x', 'study-plan')")
    found = client.get("/v1/skills").json()
    assert [row["id"] for row in found["skills"]] == ["goi-kem"]
    assert "study-plan" in {row["id"] for row in found["builtins"]}
    assert skills.skill_status("study-plan") == "builtin"
    with skills.connection() as conn:
        assert not conn.execute("SELECT 1 FROM skill_versions WHERE id='study-plan'").fetchall()
