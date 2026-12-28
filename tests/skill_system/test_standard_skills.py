"""A shared skill with only SKILL.md (the public Agent Skills form) can be added as it is: the app writes its skill.yaml,
keeps the documents, leaves the rest out and says so (skill_import.py; owner, 2026-12-28)."""
import io
import zipfile
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.skill_runtime.custom_skills import skills

MAIN = """---
name: weekly-report
description: Write a weekly team report. Use when asked for a status update.
license: MIT
metadata:
  author: Someone
---

# Weekly report
Read `references/format.md` first. The `themes/` folder has the tones. Run scripts/fill.py.
"""
FILES = {
    "SKILL.md": MAIN, "LICENSE.txt": "MIT", "README.md": "About", "references/format.md": "Ba phần: xong, sắp làm, vướng.",
    "themes/calm.md": "Giọng điềm tĩnh.", "references/unused-notes.md": "Không ai nhắc tới.",
    "scripts/fill.py": "import pandas\nprint(1)", "scripts/requirements.txt": "x", "assets/logo.png": b"\x89PNG\x00\xff",
    ".gitignore": "x", "references/nul.md": "x",
}


def archive(files=None, prefix="weekly-report/"):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as target:
        for name, content in (FILES if files is None else files).items():
            target.writestr(prefix + name, content)
    return output.getvalue()


@pytest.fixture
def client():
    return TestClient(app)


def upload(client, data, kind="application/zip"):
    return client.post("/v1/skills", content=data, headers={"Content-Type": kind})


def review(client, version="1.0.0"):
    return client.get(f"/v1/skills/weekly-report/versions/{version}").json()


def publish(client, version="1.0.0"):
    response = client.post(f"/v1/skills/weekly-report/versions/{version}/publish", json={})
    assert response.status_code == 200, response.text


def refused(client, data, kind="application/zip"):
    response = upload(client, data, kind)
    assert response.status_code == 422, response.text
    assert client.get("/v1/skills").json()["pending_versions"] == []
    return response.json()["detail"]


@pytest.mark.parametrize("prefix", ["weekly-report/", "", "repo-main/skills/weekly-report/"])
def test_a_shared_skill_waits_for_review_with_the_manifest_the_app_wrote(client, prefix):
    response = upload(client, archive(prefix=prefix))
    assert response.status_code == 201, response.text
    assert response.json()["id"] == "weekly-report" and response.json()["review_status"] == "pending_review"
    assert "scripts/fill.py: cần thư viện ngoài: pandas" in response.json()["skipped"]  # the page then says to look
    assert client.get("/v1/skills").json()["skills"] == []  # nothing is used before the student publishes it
    seen = review(client)
    manifest = seen["manifest"]
    assert manifest["description"].startswith("Write a weekly team report") and manifest["publisher"] == "Someone"
    assert manifest["standard"] and manifest["capabilities"] == ["advisory"] and manifest["scripts"] == []
    assert manifest["skipped"] == [".gitignore", "assets/logo.png", "references/nul.md", "scripts/requirements.txt"]
    assert manifest["unrunnable"] == ["scripts/fill.py: cần thư viện ngoài: pandas"]
    assert seen["scripts"] == [] and set(seen["files"]) == {
        "SKILL.md", "LICENSE.txt", "README.md", "references/format.md", "references/unused-notes.md", "themes/calm.md", "skill.yaml"}
    # What always goes into the prompt is what SKILL.md points to, its file before its folder; the review shows it.
    assert [(item["path"], "*" in item["when"]) for item in seen["references"]] == [
        ("references/format.md", True), ("themes/calm.md", True), ("references/unused-notes.md", False)]
    assert "Ba phần" in seen["references"][0]["content"]


def test_its_documents_reach_the_model_with_a_note_that_nothing_can_run(client):
    assert upload(client, archive()).status_code == 201
    publish(client)
    with patch("app.core.models.llm.model_ready", return_value=True), patch("app.core.models.llm.make_client"), \
         patch("app.core.models.llm.first_answer", return_value=("Xong.", None)) as first:
        result = skills.execute_skills(["weekly-report"], "Viết báo cáo tuần, giọng calm", "manual", "test")
    sent = first.call_args.kwargs["messages"][1]["content"]
    assert "Ba phần: xong" in sent and "viết cho một agent khác" in sent and "print(1)" not in sent
    assert sent.index("Giọng điềm tĩnh") < sent.index("Ba phần: xong")  # the document the question names comes first
    assert result.answer == "Xong." and not any(action["type"] == "script_run" for action in result.actions)


def test_a_document_skill_md_never_mentions_needs_its_name_in_the_question(client):
    files = {"SKILL.md": MAIN.replace("references/format.md", "the format").replace("`themes/`", "a"),
             "chapters/exam-week.md": "Tuần thi."}
    assert upload(client, archive(files)).status_code == 201
    assert review(client)["references"][0]["when"] == ["exam-week", "exam week"]
    publish(client)
    assert skills.get_enabled_skill("weekly-report", "báo cáo tuần")["context"] == ""
    assert "Tuần thi." in skills.get_enabled_skill("weekly-report", "báo cáo Exam week")["context"]


def test_a_skill_md_on_its_own_is_enough(client):
    response = upload(client, MAIN.replace("\n", "\r\n").encode("utf-8-sig"), "text/markdown")
    assert response.status_code == 201, response.text
    assert review(client)["files"] == ["SKILL.md", "skill.yaml"]
    assert upload(client, b"x", "text/plain").status_code == 415


def test_the_same_skill_again_is_said_and_a_changed_one_is_the_next_version(client):
    assert upload(client, archive()).status_code == 201
    again = upload(client, archive())
    assert again.status_code == 409 and "nội dung không đổi" in again.json()["detail"]
    publish(client)
    changed = upload(client, archive({**FILES, "references/format.md": "Bốn phần."}))
    assert changed.status_code == 201 and changed.json()["version"] == "1.0.1"
    assert skills.get_enabled_skill("weekly-report")["manifest"].version == "1.0.0"  # until it is reviewed
    publish(client, "1.0.1")
    assert "Bốn phần." in skills.get_enabled_skill("weekly-report")["context"]
    back = upload(client, archive())
    assert back.status_code == 409  # the first version is still kept


def test_a_declared_version_is_used(client):
    text = MAIN.replace("  author: Someone", "  version: \"2.1\"")
    assert upload(client, archive({"SKILL.md": text})).json()["version"] == "2.1.0"


@pytest.mark.parametrize("files, said", [
    ({"SKILL.md": "# Không có phần đầu"}, "name và description"),
    ({"SKILL.md": "---\nname: weekly-report\n---\nx"}, "name và description"),
    ({"SKILL.md": "---\nname: [a\ndescription: x\n---\nx"}, "name và description"),
    ({"SKILL.md": MAIN.replace("weekly-report", "x")}, "ít nhất 3 ký tự"),
    ({"SKILL.md": MAIN.replace("weekly-report", "student-qa")}, "dành riêng"),
    ({"SKILL.md": MAIN + "a" * 16000}, "tệp này dài 16."),
    ({"SKILL.md": MAIN.encode("utf-16")}, "UTF-8"),
    ({"notes.md": "x"}, "Không thấy tệp SKILL.md"),
    ({"a/SKILL.md": MAIN, "b/SKILL.md": MAIN}, "Gói có 2 skill (a, b)"),
    ({**FILES, "../../escape.md": "x"}, "ra ngoài gói"),
    ({**FILES, "C:/escape.md": "x"}, "ra ngoài gói"),
])
def test_what_cannot_be_a_skill_is_refused_with_the_reason(client, files, said):
    assert said in refused(client, archive(files))


def test_a_broken_zip_is_said_in_vietnamese(client):
    assert "không phải ZIP" in refused(client, b"PK not a zip")


def test_a_big_folder_keeps_what_fits(client):
    """Too many or too large files never refuse a shared skill; the ones SKILL.md points to stay."""
    files = {"SKILL.md": MAIN, **{f"data/n{index:03}.md": "x" for index in range(90)}, "references/format.md": "Giữ lại.",
             "references/huge.md": "y" * (300 * 1024)}
    assert upload(client, archive(files)).status_code == 201
    seen = review(client)
    assert len(seen["files"]) == 40 and "references/format.md" in seen["files"] and "references/huge.md" not in seen["files"]
    assert len(seen["manifest"]["references"]) == 30
    assert len(seen["manifest"]["skipped"]) == 51 and seen["manifest"]["skipped"][-1] == "… và 4 tệp khác"


def test_html_json_and_csv_files_are_read_as_text(client):
    """Kept as text for the model (owner, 2026-12-28); the settings of programs are not."""
    text = MAIN + "Fill assets/page.html. Numbers: data/kpi.csv.\n"
    files = {**FILES, "SKILL.md": text, "assets/page.html": "<h1>{{tuần}}</h1><script>alert(1)</script>",
             "data/kpi.csv": "ngày,số\n1,2", "data/levels.json": '{"mức": 3}', "package.json": "{}", "scripts/x.json": "{}",
             "data/bad.csv": b"\xff\xfe\x00"}
    assert upload(client, archive(files)).status_code == 201
    seen = review(client)
    # Prose goes before data, though SKILL.md names the page and the table before the themes folder's file.
    assert [(item["path"], "*" in item["when"]) for item in seen["references"]] == [
        ("references/format.md", True), ("themes/calm.md", True), ("assets/page.html", True), ("data/kpi.csv", True),
        ("references/unused-notes.md", False), ("data/levels.json", False)]
    assert {"package.json", "scripts/x.json", "data/bad.csv", "assets/logo.png"} <= set(seen["manifest"]["skipped"])
    publish(client)
    context = skills.get_enabled_skill("weekly-report", "báo cáo theo levels")["context"]
    assert "<h1>{{tuần}}</h1>" in context and "ngày,số" in context and '{"mức": 3}' in context
    saved = client.get("/v1/skills/installed/weekly-report/download").content
    assert client.delete("/v1/skills/weekly-report").status_code == 200
    assert upload(client, saved).status_code == 201  # its skill.yaml now declares it: the strict rules take them too


def test_the_model_is_told_when_a_document_is_cut(client):
    text = MAIN + "Use kpi-a.csv, kpi-b.csv, kpi-c.csv and kpi-d.csv.\n"
    files = {"SKILL.md": text, **{f"kpi-{name}.csv": name * 6000 for name in "abcd"}, "references/format.md": "Ngắn."}
    assert upload(client, archive(files)).status_code == 201
    publish(client)
    skill = skills.get_enabled_skill("weekly-report", "báo cáo tuần")
    context = skill["context"]
    assert "TÀI LIỆU references/format.md:\nNgắn." in context
    assert "TÀI LIỆU kpi-a.csv (chỉ 5000 ký tự đầu trong 6000" in context
    assert "TÀI LIỆU kpi-c.csv (chỉ 1995 ký tự đầu trong 6000" in context  # what is left of the 12,000
    assert "kpi-d.csv" not in context and skill["loaded_files"] == ["SKILL.md", "references/format.md", "kpi-a.csv", "kpi-b.csv",
                                                                  "kpi-c.csv"]


def test_a_package_with_skill_yaml_keeps_its_strict_rules(client):
    declared = "id: weekly-report\nversion: 1.0.0\nname: x\ndescription: x\ncapabilities: [advisory]\n"
    assert "không được hỗ trợ" in refused(client, archive({**FILES, "skill.yaml": declared}))


def test_a_skill_saved_from_the_app_can_be_added_again(client):
    """«Tải về» wraps the files in a folder, which used to refuse the app's own ZIP."""
    assert upload(client, archive()).status_code == 201
    publish(client)
    saved = client.get("/v1/skills/installed/weekly-report/download").content
    assert client.delete("/v1/skills/weekly-report").status_code == 200
    assert upload(client, saved).status_code == 201
