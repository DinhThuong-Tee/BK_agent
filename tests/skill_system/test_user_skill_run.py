"""A user skill run by the agent's ``use_user_skill`` tool (app/skill_runtime/custom_skills/agent_tools.py): its
instructions and the reference the question asks for go to the model, its package's code never runs, and a skill that
is turned off cannot be picked."""
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch
from uuid import uuid4

import yaml
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.settings import AppSettings
from app.main import app
from app.skill_runtime.custom_skills import agent_tools as user_skill_tools
from tests.agent.fake_writer import deciding


def archive(skill_id, name, description, instructions):
    metadata = {"id": skill_id, "version": "1.0.0", "name": name, "description": description,
                "capabilities": ["advisory"], "references": [{"path": "examples/sample.md", "when": ["ôn thi"]}]}
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as package:
        package.writestr("skill.yaml", yaml.safe_dump(metadata, allow_unicode=True))
        package.writestr("skill.md", instructions)
        package.writestr("examples/sample.md", "Ví dụ nạp có điều kiện.")
        package.writestr("tools/helper.py", "raise RuntimeError('must never run')")
    return output.getvalue()


class UserSkillRunTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        asked = patch("app.skill_runtime.custom_skills.model_check.ask", return_value="ok")  # unittest loads no conftest
        asked.start()
        self.addCleanup(asked.stop)
        for target, value in [("app.skill_runtime.custom_skills.skills.DB_PATH", Path(self.temp.name) / "skills.sqlite3"),
                              ("app.skill_runtime.custom_skills.skills.SKILL_ROOT", Path(self.temp.name) / "skill")]:
            override = patch(target, value)
            override.start()
            self.addCleanup(override.stop)
        for name in ("deepseek_api_key", "intent_api_key"):
            override = patch.object(AppSettings, name, new_callable=PropertyMock, return_value="test-key")
            override.start()
            self.addCleanup(override.stop)
        self.client = TestClient(app)
        self.upload("ke-hoach-hoc", "Lập kế hoạch học", "Lập kế hoạch học và ôn thi.", "Hướng dẫn riêng cho ke-hoach-hoc")
        self.model_messages = []

        def create(**kwargs):
            self.model_messages.append(kwargs["messages"])
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Đã lập kế hoạch học."),
                                                            finish_reason="stop")])

        fake_model = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        model_patch = patch("openai.OpenAI", return_value=fake_model)
        model_patch.start()
        self.addCleanup(model_patch.stop)

    def upload(self, skill_id, name, description, instructions):
        response = self.client.post("/v1/skills", content=archive(skill_id, name, description, instructions),
                                    headers={"Content-Type": "application/zip"})
        self.assertEqual(response.status_code, 201)
        version = response.json()["version"]
        published = self.client.post(f"/v1/skills/{skill_id}/versions/{version}/publish", json={})
        self.assertEqual(published.status_code, 200)

    def test_the_picked_skill_loads_instructions_and_conditional_reference(self):
        with deciding(("use_user_skill", {"skill_id": "ke-hoach-hoc"})), \
             patch("app.skill_runtime.custom_skills.skills.log_skill_event") as logged:
            response = self.client.post("/v1/chat", json={"question": "Giúp tôi ôn thi 2 tuần",
                                                          "session_id": str(uuid4()), "request_id": str(uuid4())})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer"], "Đã lập kế hoạch học.")
        prompt = self.model_messages[-1][-1]["content"]
        self.assertIn("Hướng dẫn riêng cho ke-hoach-hoc", prompt)
        self.assertIn("Ví dụ nạp có điều kiện", prompt)
        self.assertNotIn("must never run", prompt)
        self.assertEqual(logged.call_args.args[0], "agent")
        self.assertIn("ke-hoach-hoc/examples/sample.md", logged.call_args.args[3])
        self.assertEqual(logged.call_args.args[4], "success")

    def test_a_disabled_skill_cannot_be_picked(self):
        self.client.patch("/v1/skills/ke-hoach-hoc", json={"enabled": False})
        with self.assertRaises(ValidationError):
            user_skill_tools.UserSkill(skill_id="ke-hoach-hoc")
