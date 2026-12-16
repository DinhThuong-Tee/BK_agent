"""Legacy route exports and mutable patch points survive either import order."""
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("first,second", [
    ("app.skill_runtime.custom_skills.skills", "app.skill_runtime.custom_skills.skill_routes"),
    ("app.skill_runtime.custom_skills.skill_routes", "app.skill_runtime.custom_skills.skills"),
])
def test_skills_and_routes_import_in_either_order(first, second):
    script = f"""
import importlib
from unittest.mock import patch
importlib.import_module({first!r})
importlib.import_module({second!r})
from app.skill_runtime.custom_skills import skills, skill_routes
assert skill_routes.skill_state is skills
assert skills.router is skill_routes.router
for name in ('SkillEnabled', 'delete_skill', 'discard_skill_version',
             'list_skills', 'publish_skill_version', 'review_skill_version',
             'set_enabled', 'upload_skill'):
    assert getattr(skills, name) is getattr(skill_routes, name)
for name in ('DB_PATH', 'SKILL_ROOT', 'connection'):
    marker = object()
    with patch.object(skills, name, marker):
        assert getattr(skill_routes.skill_state, name) is marker
import app.main
"""
    result = subprocess.run([sys.executable, "-c", script], cwd=ROOT,
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", check=False)
    assert result.returncode == 0, result.stderr
