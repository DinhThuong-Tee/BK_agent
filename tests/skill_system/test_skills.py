import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


def package(extra=None, version="1.0.0", instructions="Giải thích ngắn gọn và đưa ví dụ minh họa."):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("skill.yaml", """id: study-helper
version: {version}
name: Trợ lý học tập
description: Giải thích bài học theo từng bước.
capabilities: [advisory]
tools: []
data_scopes: []
""".format(version=version))
        archive.writestr("instructions.md", instructions)
        if extra:
            archive.writestr(extra, "print('unsafe')")
    return output.getvalue()


def package_manifest(version="1.0.0"):
    return """id: study-helper
version: {version}
name: Trợ lý học tập
description: Giải thích bài học theo từng bước.
capabilities: [advisory]
tools: []
data_scopes: []
""".format(version=version)


def folder_package():
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("skill.yaml", """id: study-helper
version: 1.0.0
name: Trợ lý học tập
description: Lập kế hoạch học.
capabilities: [advisory]
references:
  - path: examples/plan.md
    when: [ôn thi]
""")
        archive.writestr("skill.md", "Đọc ví dụ khi người dùng hỏi ôn thi.")
        archive.writestr("examples/plan.md", "Ví dụ kế hoạch ôn thi hai tuần.")
        archive.writestr("requirements/rules.md", "Không bịa lịch thi.")
        archive.writestr("context/hust.md", "Ngữ cảnh HUST.")
        archive.writestr("tools/helper.py", "def helper(): return 42\n")
    return output.getvalue()


class SkillTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = patch("app.skill_runtime.custom_skills.skills.DB_PATH", Path(self.temp.name) / "skills.sqlite3")
        self.db.start()
        self.addCleanup(self.db.stop)
        self.root = patch("app.skill_runtime.custom_skills.skills.SKILL_ROOT", Path(self.temp.name) / "skill")
        self.root.start()
        self.addCleanup(self.root.stop)
        asked = patch("app.skill_runtime.custom_skills.model_check.ask", return_value="ok")  # unittest loads no conftest
        asked.start()
        self.addCleanup(asked.stop)
        self.client = TestClient(app)

    def test_upload_manage_and_delete(self):
        response = self.client.post("/v1/skills", content=package(), headers={"Content-Type": "application/zip"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["id"], "study-helper")
        self.assertEqual(response.json()["review_status"], "pending_review")
        listed = self.client.get("/v1/skills").json()
        self.assertEqual(listed["skills"], [])
        self.assertEqual(len(listed["pending_versions"]), 1)
        from app.skill_runtime.custom_skills import skills
        self.assertIsNone(skills.get_enabled_skill("study-helper"))
        review = self.client.get("/v1/skills/study-helper/versions/1.0.0").json()
        self.assertIn("Giải thích ngắn gọn", review["instructions"])
        published = self.client.post("/v1/skills/study-helper/versions/1.0.0/publish", json={})
        self.assertEqual(published.status_code, 200)
        self.assertTrue(published.json()["enabled"])
        self.assertEqual(len(self.client.get("/v1/skills").json()["skills"]), 1)
        disabled = self.client.patch("/v1/skills/study-helper", json={"enabled": False})
        self.assertEqual(disabled.status_code, 200)
        self.assertFalse(disabled.json()["enabled"])
        self.assertEqual(self.client.delete("/v1/skills/study-helper").status_code, 200)
        self.assertEqual(self.client.get("/v1/skills").json()["skills"], [])

    def test_chat_switches_skills_and_says_missing_or_builtin(self):  # T-CS-05
        from app.core.skills.api import Turn
        from app.skill_runtime.custom_skills import routing, skills
        # «/skill <id>» and its skill_response are gone (owner, 2026-12-11): the chat only switches skills on and off.
        self.assertFalse(hasattr(skills, "skill_response"))
        self.client.post("/v1/skills", content=package(), headers={"Content-Type": "application/zip"})
        self.client.post("/v1/skills/study-helper/versions/1.0.0/publish", json={})

        def say(text):
            turn = Turn(question=text)
            found = routing.match_management(turn)
            self.assertEqual(found.label, "skills", text)  # the routing eval label is unchanged
            return routing.respond(turn, found)
        self.assertIn("Đã tắt skill `study-helper`", say("Tắt skill study-helper").answer)
        self.assertEqual(skills.skill_status("study-helper"), "disabled")
        self.assertNotIn("study-helper", [item["id"] for item in skills.enabled_skill_metadata()])
        self.assertIn("Đã bật skill `study-helper`", say("Bật lại skill study-helper giúp mình").answer)
        self.assertEqual(skills.skill_status("study-helper"), "enabled")
        self.assertIn("Không có skill `khong-co`", say("Tắt skill khong-co").answer)
        self.assertIn("không tắt được", say("Tắt skill student-qa").answer)
        self.assertEqual(skills.skill_status("student-qa"), "builtin")
        # Without one named id it is still the management card.
        self.assertIn({"type": "builtin_manager", "manager": "skills"}, say("Quản lý skill").model_dump(mode="json")["actions"])

    def test_rejects_executable_archive(self):
        response = self.client.post("/v1/skills", content=package("run.py"), headers={"Content-Type": "application/zip"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.client.get("/v1/skills").json()["skills"], [])
        self.assertEqual(self.client.get("/v1/skills").json()["pending_versions"], [])

    def test_folder_package_and_conditional_references(self):
        from app.skill_runtime.custom_skills import skills

        response = self.client.post("/v1/skills", content=folder_package(), headers={"Content-Type": "application/zip"})
        self.assertEqual(response.status_code, 201)
        # F079: the review shows what each reference would add to the prompt, not only its file name.
        review = self.client.get("/v1/skills/study-helper/versions/1.0.0").json()
        self.assertEqual(review["references"], [{"path": "examples/plan.md", "when": ["ôn thi"],
                                                 "content": "Ví dụ kế hoạch ôn thi hai tuần."}])
        published = self.client.post("/v1/skills/study-helper/versions/1.0.0/publish", json={})
        self.assertEqual(published.status_code, 200)
        folder = Path(self.temp.name) / "skill" / "study-helper" / "versions" / "1.0.0"
        self.assertTrue((folder / "skill.md").is_file())
        self.assertTrue((folder / "tools" / "helper.py").is_file())
        self.assertEqual(skills.get_enabled_skill("study-helper", "lập lịch")["context"], "")
        self.assertIn("Ví dụ kế hoạch", skills.get_enabled_skill("study-helper", "ôn thi")["context"])

    def test_skill_update_is_versioned_and_must_be_reviewed_before_activation(self):
        self.client.post("/v1/skills", content=package(), headers={"Content-Type": "application/zip"})
        self.client.post("/v1/skills/study-helper/versions/1.0.0/publish", json={})
        updated = package(version="1.1.0", instructions="Giải thích cụ thể và đưa ví dụ minh họa.")
        response = self.client.post("/v1/skills", content=updated, headers={"Content-Type": "application/zip"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.client.get("/v1/skills").json()["skills"][0]["version"], "1.0.0")
        self.assertEqual(self.client.get("/v1/skills").json()["pending_versions"][0]["version"], "1.1.0")
        published = self.client.post("/v1/skills/study-helper/versions/1.1.0/publish", json={})
        self.assertEqual(published.status_code, 200)
        self.assertEqual(self.client.get("/v1/skills").json()["skills"][0]["version"], "1.1.0")
        self.assertTrue((Path(self.temp.name) / "skill" / "study-helper" / "versions" / "1.0.0" / "instructions.md").is_file())

    def test_modified_quarantined_package_cannot_be_published(self):
        self.client.post("/v1/skills", content=package(), headers={"Content-Type": "application/zip"})
        instructions = Path(self.temp.name) / "skill" / "study-helper" / "versions" / "1.0.0" / "instructions.md"
        instructions.write_text("Nội dung đã bị thay đổi sau review.", encoding="utf-8")
        response = self.client.post("/v1/skills/study-helper/versions/1.0.0/publish", json={})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.client.get("/v1/skills").json()["skills"], [])

    def test_rejects_path_traversal(self):
        self.assertEqual(self.client.post("/v1/skills", content=package("../escape.py"),
                                          headers={"Content-Type": "application/zip"}).status_code, 422)

    def test_rejects_names_windows_would_change_or_treat_as_devices(self):
        """U3: device names (whatever the extension), trailing dot/space, and names differing only in case."""
        from app.skill_runtime.custom_skills.skill_package import safe_path
        for name in ("context/nul.md", "context/CON", "context/com1.txt", "context/Lpt9.md",
                     "context/ghi-chu.md.", "context/ghi-chu.md "):
            self.assertFalse(safe_path(name), name)
        self.assertTrue(safe_path("context/console.md"))  # only the exact device names
        for extra in ("context/nul.md", "context/a.md."):
            self.assertEqual(self.client.post("/v1/skills", content=package(extra),
                                              headers={"Content-Type": "application/zip"}).status_code, 422, extra)
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr("skill.yaml", package_manifest())
            archive.writestr("instructions.md", "Giải thích ngắn gọn.")
            archive.writestr("context/Ghi-chu.md", "một")
            archive.writestr("context/ghi-chu.md", "hai")
        response = self.client.post("/v1/skills", content=output.getvalue(), headers={"Content-Type": "application/zip"})
        self.assertEqual(response.status_code, 422)
        self.assertIn("chữ hoa/thường", response.json()["detail"])

    def test_enabled_catalogue_is_cached_until_the_skills_change(self):
        """2.3: read before every advisory answer; the folders and the database are read again only on change."""
        import os
        import time
        from app.skill_runtime.custom_skills import skills
        self.assertEqual(self.client.post("/v1/skills", content=package(), headers={"Content-Type": "application/zip"}).status_code, 201)
        self.client.post("/v1/skills/study-helper/versions/1.0.0/publish", json={})
        first = skills.enabled_skill_metadata()
        self.assertEqual([item["id"] for item in first], ["study-helper"])
        with patch.object(skills, "_read_enabled_skill_metadata", side_effect=AssertionError("read again")):
            self.assertEqual(skills.enabled_skill_metadata(), first)
        later = time.time() + 5
        os.utime(skills.DB_PATH, (later, later))  # e.g. the skill was disabled
        self.client.patch("/v1/skills/study-helper", json={"enabled": False})
        self.assertEqual(skills.enabled_skill_metadata(), [])

    def test_a_skill_turned_off_leaves_the_catalogue_at_once(self):
        """Also when the clock did not tick between two writes, and when it is turned off during a read."""
        from app.skill_runtime.custom_skills import skills
        self.client.post("/v1/skills", content=package(), headers={"Content-Type": "application/zip"})
        self.client.post("/v1/skills/study-helper/versions/1.0.0/publish", json={})
        for enabled in (False, True) * 30:
            skills.enabled_skill_metadata()
            skills.set_skill_enabled("study-helper", enabled)
            self.assertEqual(bool(skills.enabled_skill_metadata()), enabled)
        read = skills._read_enabled_skill_metadata

        def turned_off_meanwhile():
            found = read()
            skills.set_skill_enabled("study-helper", False)
            return found

        skills._metadata_cache = None
        with patch.object(skills, "_read_enabled_skill_metadata", side_effect=turned_off_meanwhile):
            skills.enabled_skill_metadata()
        self.assertEqual(skills.enabled_skill_metadata(), [])

    def test_old_skill_record_becomes_folder(self):
        from app.skill_runtime.custom_skills import skills

        with skills.connection() as conn:
            conn.execute("INSERT INTO skills(id, version, name, description, instructions) VALUES (?, ?, ?, ?, ?)",
                         ("legacy-helper", "1.0.0", "Skill cũ", "Mô tả", "Hướng dẫn cũ"))
        skill = skills.get_enabled_skill("legacy-helper")
        self.assertEqual(skill["instructions"], "Hướng dẫn cũ")
        self.assertTrue((Path(self.temp.name) / "skill" / "legacy-helper" / "skill.md").is_file())


if __name__ == "__main__":
    unittest.main()
