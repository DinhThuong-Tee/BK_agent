"""Uploaded packages cannot claim application-owned skill IDs."""

import io
import zipfile
from unittest.mock import patch

import pytest
import yaml
from fastapi.testclient import TestClient

from app.skill_runtime.custom_skills import skills
from skills.registry import BUILTIN_IDS
from app.main import app
from skills import registry
from uuid import uuid4


def package(skill_id: str) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("skill.yaml", yaml.safe_dump({
            "id": skill_id, "version": "1.0.0", "name": "User skill",
            "description": "Advisory skill", "capabilities": ["advisory"],
        }))
        archive.writestr("SKILL.md", "User advisory instructions")
    return output.getvalue()


@pytest.mark.parametrize("skill_id", ["regulations-qa", "student-forms", "study-projects", "schedule-reminder",
                                      "study-profile", "student-qa", "personal-calendar"])
def test_trusted_id_upload_is_rejected(skill_id, tmp_path):
    with patch.object(skills, "SKILL_ROOT", tmp_path / "skills"), \
         patch.object(skills, "DB_PATH", tmp_path / "skills.db"):
        response = TestClient(app).post("/v1/skills", content=package(skill_id),
                                        headers={"Content-Type": "application/zip"})
    assert response.status_code == 422
    assert not (tmp_path / "skills.db").exists()
    assert not (tmp_path / "skills").exists()


def test_future_registry_id_is_reserved_automatically(tmp_path):
    future = "future-skill"
    registrations = registry.LEGACY_TRUSTED_IDS | {future}
    with patch.object(registry, "LEGACY_TRUSTED_IDS", registrations), \
         patch.object(skills, "SKILL_ROOT", tmp_path / "skills"), \
         patch.object(skills, "DB_PATH", tmp_path / "skills.db"):
        assert skills.reserved_skill_ids() == BUILTIN_IDS | registrations
        response = TestClient(app).post("/v1/skills", content=package(future),
                                        headers={"Content-Type": "application/zip"})
    assert response.status_code == 422
    assert not (tmp_path / "skills.db").exists()


def test_non_reserved_valid_zip_is_still_accepted(tmp_path):
    with patch.object(skills, "SKILL_ROOT", tmp_path / "skills"), \
         patch.object(skills, "DB_PATH", tmp_path / "skills.db"), \
         patch.object(skills, "LEGACY_DB_PATH", tmp_path / "no-legacy.db"):
        response = TestClient(app).post("/v1/skills", content=package("ordinary-advisory"),
                                        headers={"Content-Type": "application/zip"})
    assert response.status_code == 201
    assert response.json()["id"] == "ordinary-advisory"


def test_existing_folder_with_reserved_id_keeps_the_user_skill_path(tmp_path):
    """A hand-placed folder that predates reservation still runs when the selector picks it, only as a user skill
    («/skill <id>» is gone, owner 2026-12-11).

    Kept from the removed trusted registry tests: it may answer as a user skill (text only), but it can never
    replace a built-in skill (see the U2 note in docs/improvement_progress.md).
    """
    from types import SimpleNamespace
    from unittest.mock import PropertyMock
    from app.core.chat import api as chat_api
    from app.core.settings import AppSettings
    root = tmp_path / "user-skills"
    folder = root / "study-projects"
    folder.mkdir(parents=True)
    (folder / "skill.yaml").write_text(yaml.safe_dump({
        "id": "study-projects", "version": "1.0.0", "name": "Legacy user skill",
        "description": "A legacy catalog entry", "capabilities": ["advisory"],
    }), encoding="utf-8")
    (folder / "SKILL.md").write_text("Only legacy user skill instructions", encoding="utf-8")
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **_: SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content="Legacy user response"))]))))
    with patch.object(skills, "SKILL_ROOT", root), \
         patch.object(skills, "DB_PATH", tmp_path / "catalog.db"), \
         patch.object(skills, "LEGACY_DB_PATH", tmp_path / "no-legacy.db"), \
         patch.object(skills, "log_skill_event"), \
         patch.object(AppSettings, "deepseek_api_key", new_callable=PropertyMock, return_value="fake"), \
         patch("openai.OpenAI", return_value=fake_client), \
         patch.object(chat_api.agent, "remember_advisory"), \
         patch.object(chat_api.agent, "handle", return_value=None), \
         patch.object(chat_api, "select_skills", return_value=(["study-projects"], "test")):
        response = TestClient(app).post("/v1/chat", json={"question": "Giải thích đoạn này giúp mình", "session_id": str(uuid4()), "request_id": str(uuid4())})
    assert response.status_code == 200
    assert response.json()["answer"] == "Legacy user response"
    assert {"type": "user_skill", "skill_ids": ["study-projects"]} in response.json()["actions"]
