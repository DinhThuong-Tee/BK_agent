"""The Skills page's folder view (web/src/skills/): built-in skills (GET /v1/skills/builtin/<id>/files[/<path>]) and
extension skills of user_skills/ (GET /v1/skills/installed/<id>/files[/<path>])."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from skills import registry

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def test_every_folder_of_skills_is_a_listed_skill_with_its_skill_md():
    """The page lists the folders of skills/ one to one: no folder without a skill, no skill without SKILL.md."""
    assert set(registry.skill_folders()) == {registry.folder_of(skill.id).name for skill in registry.SKILLS}
    for skill in registry.SKILLS:
        paths = [item["path"] for item in registry.folder_listing(skill.id)]
        assert "SKILL.md" in paths, skill.id
        assert all("__pycache__" not in path and not path.endswith(".pyc") for path in paths), skill.id


def test_a_stray_folder_in_skills_stops_the_registry(monkeypatch, tmp_path):
    for skill in registry.SKILLS:
        (tmp_path / registry.folder_of(skill.id).name).mkdir()
    (tmp_path / "half_done").mkdir()
    (tmp_path / "__pycache__").mkdir()
    monkeypatch.setattr(registry, "STORE", tmp_path)
    with pytest.raises(registry.RegistryError, match="half_done"):
        registry.validate()


def test_list_carries_command_and_folder_without_changing_the_catalogue(client):
    builtins = client.get("/v1/skills").json()["builtins"]
    assert [item["id"] for item in builtins] == [skill.id for skill in registry.SKILLS]
    calendar = next(item for item in builtins if item["id"] == "personal-calendar")
    assert calendar["command"] is None and calendar["folder"] == "personal_calendar"
    # Owner, 2026-12-11: /hoi is the only command left.
    assert {item["id"]: item["command"] for item in builtins if item["command"]} == {"student-qa": "/hoi"}


def test_folder_view_lists_the_files_and_serves_skill_md(client):
    data = client.get("/v1/skills/builtin/personal-calendar/files").json()
    assert data["name"] == "Lịch cá nhân" and data["folder"] == "personal_calendar"
    paths = {item["path"] for item in data["files"]}
    assert {"SKILL.md", "references/cau_hoi_mau.md"} <= paths
    text = client.get("/v1/skills/builtin/personal-calendar/files/SKILL.md").json()["content"]
    assert text == (ROOT / "skills" / "personal_calendar" / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")


def test_a_built_in_folder_holds_no_code_since_4g(client):
    """Owner, 2026-12-11: a built-in skill shows every part of its folder; since step 4g (docs/mcp_server_plan.md) the
    folder holds only words (SKILL.md, references/), and the code that served from scripts/ is in app/skill_runtime/."""
    listing = {item["path"]: item for item in client.get("/v1/skills/builtin/wayfinding/files").json()["files"]}
    assert listing["SKILL.md"]["text"] and listing["references/cau_hoi_mau.md"]["text"]
    assert all(set(item) == {"path", "size", "text"} for item in listing.values())
    assert not any(path.startswith("scripts/") or path.endswith(".py") and path != "__init__.py" for path in listing)
    assert client.get("/v1/skills/builtin/wayfinding/files/scripts/routing.py").status_code == 404


def test_the_listing_is_the_whole_folder_but_caches_and_empty_init_files(client):
    for skill in registry.SKILLS:
        folder = registry.folder_of(skill.id)
        expected = {path.relative_to(folder).as_posix() for path in folder.rglob("*")
                    if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
                    and not (path.name == "__init__.py" and path.stat().st_size == 0)}
        assert {str(item["path"]) for item in registry.folder_listing(skill.id)} == expected, skill.id
    data = client.get("/v1/skills/builtin/student-qa/files").json()
    assert data["root"] == "skills/student_qa/"
    paths = {item["path"] for item in data["files"]}
    assert {"SKILL.md", "CLAUDE.md", "__init__.py", "references/retrieval_api.md", "scripts/deepagents/prompt.md"} <= paths
    assert "scripts/__init__.py" not in paths  # empty
    assert client.get("/v1/skills/builtin/student-qa/files/scripts/deepagents/prompt.md").status_code == 200
    assert client.get("/v1/skills/builtin/student-qa/files/scripts/__init__.py").status_code == 404


def test_download_is_a_zip_of_exactly_the_listed_files(client):
    import io
    import zipfile

    response = client.get("/v1/skills/builtin/wayfinding/download")
    assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
    assert 'filename="wayfinding.zip"' in response.headers["content-disposition"]
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    listed = {f"wayfinding/{item['path']}" for item in registry.folder_listing("wayfinding")}
    assert set(archive.namelist()) == listed and "wayfinding/SKILL.md" in listed
    assert archive.read("wayfinding/SKILL.md") == (ROOT / "skills" / "wayfinding" / "SKILL.md").read_bytes()


def test_download_refuses_unknown_skills_and_other_sites(client):
    assert client.get("/v1/skills/builtin/nope/download").status_code == 404
    assert client.get("/v1/skills/elsewhere/wayfinding/download").status_code == 404
    assert client.get("/v1/skills/installed/Bad_Id/download").status_code == 404
    refused = client.get("/v1/skills/builtin/wayfinding/download", headers={"Origin": "https://evil.example"})
    assert refused.status_code == 403


def test_one_skill_md_per_skill_folder():
    """Each skill folder has exactly one SKILL.md, at its top (the DeepAgents prompt is deepagents/prompt.md)."""
    for skill in registry.SKILLS:
        found = [path for path in registry.folder_of(skill.id).rglob("SKILL.md") if "__pycache__" not in path.parts]
        assert found == [registry.folder_of(skill.id) / "SKILL.md"], skill.id


@pytest.mark.parametrize("path", ["../registry.py", "..%2Fregistry.py", "scripts/__pycache__/skill.cpython-313.pyc",
                                  "C:/Windows/win.ini", "nope.md"])
def test_folder_view_reads_only_names_its_listing_has(client, path):
    assert client.get(f"/v1/skills/builtin/personal-calendar/files/{path}").status_code == 404


def test_folder_view_refuses_unknown_skills_and_other_sites(client):
    assert client.get("/v1/skills/builtin/study-plan/files").status_code == 404
    assert client.get("/v1/skills/builtin/nope/files/SKILL.md").status_code == 404
    refused = client.get("/v1/skills/builtin/student-qa/files", headers={"Origin": "https://evil.example"})
    assert refused.status_code == 403


@pytest.fixture
def user_skills(tmp_path, monkeypatch):
    """A bundled extension package in a user_skills/ of its own."""
    from app.skill_runtime.custom_skills import skills as skill_state

    monkeypatch.setattr(skill_state, "SKILL_ROOT", tmp_path)
    monkeypatch.setattr(skill_state, "DB_PATH", tmp_path / ".skills.sqlite3")
    bundled = tmp_path / "study-notes"
    (bundled / "examples").mkdir(parents=True)
    (bundled / "tools").mkdir()
    (bundled / "skill.yaml").write_text(
        "id: study-notes\nversion: 1.0.0\nname: Ghi chép\ndescription: Ghi chép môn học.\ncapabilities: [advisory]\n",
        encoding="utf-8")
    (bundled / "skill.md").write_bytes("# Ghi chép\r\nCác bước.".encode("utf-8"))
    (bundled / "examples" / "one.md").write_text("Ví dụ", encoding="utf-8")
    (bundled / "tools" / "helper.py").write_text("print('x')\n", encoding="utf-8")
    (bundled / "image.png").write_bytes(b"PNG")
    (bundled / ".secret").write_text("no", encoding="utf-8")
    return tmp_path


def test_extension_skill_folder_lists_every_file_and_serves_code(client, user_skills):
    """Extension skills show their code (only uploaded skills do): skill.md, references and tools/ open whole."""
    data = client.get("/v1/skills/installed/study-notes/files").json()
    assert data["name"] == "Ghi chép" and data["root"] == "user_skills/study-notes/" and data["bundled"] is True
    listing = {item["path"]: item["text"] for item in data["files"]}
    assert listing == {"examples/one.md": True, "image.png": False, "skill.md": True, "skill.yaml": True,
                       "tools/helper.py": True}
    assert client.get("/v1/skills/installed/study-notes/files/skill.md").json()["content"] == "# Ghi chép\nCác bước."
    assert client.get("/v1/skills/installed/study-notes/files/tools/helper.py").json()["content"] == "print('x')\n"


def test_extension_skill_downloads_as_a_zip_of_its_listing(client, user_skills):
    import io
    import zipfile

    response = client.get("/v1/skills/installed/study-notes/download")
    assert response.status_code == 200
    names = set(zipfile.ZipFile(io.BytesIO(response.content)).namelist())
    assert names == {f"study-notes/{path}" for path in
                     ("examples/one.md", "image.png", "skill.md", "skill.yaml", "tools/helper.py")}


@pytest.mark.parametrize("path", ["image.png", ".secret", "../study-notes/skill.md", "nope.md", "C:/Windows/win.ini"])
def test_extension_folder_reads_only_text_names_its_listing_has(client, user_skills, path):
    assert client.get(f"/v1/skills/installed/study-notes/files/{path}").status_code == 404


def test_extension_folder_refuses_unknown_and_built_in_skills_and_other_sites(client, user_skills):
    assert client.get("/v1/skills/installed/nope/files").status_code == 404
    assert client.get("/v1/skills/installed/student-qa/files").status_code == 404
    assert client.get("/v1/skills/installed/Bad_Id/files").status_code == 404
    refused = client.get("/v1/skills/installed/study-notes/files", headers={"Origin": "https://evil.example"})
    assert refused.status_code == 403
