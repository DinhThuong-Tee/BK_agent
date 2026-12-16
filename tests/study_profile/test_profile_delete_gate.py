"""Deleting from the study profile has no approval step yet, so nothing may reach it.

`profile_delete.remove_course` and `remove_class` only guard against deleting several records at once
(`confirm_multiple`); they do not ask the student. docs/remaining_work.md (Xác nhận): wiring them into a chat
action, an agent tool or an API route needs a draft -> confirm gate first. When that gate exists, list the caller
here together with the test that proves the confirmation.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFINED_IN = ROOT / "app" / "skill_runtime" / "study_profile" / "profile_delete.py"
ALLOWED_CALLERS: set[Path] = set()


class ProfileDeleteGateTest(unittest.TestCase):
    def test_no_app_code_calls_profile_deletes(self):
        calls = re.compile(r"\bremove_(?:course|class)\b")
        callers = sorted(
            str(path.relative_to(ROOT)) for folder in ("app", "skills", "desktop", "mcp_servers")
            for path in (ROOT / folder).rglob("*.py")
            if path != DEFINED_IN and path not in ALLOWED_CALLERS
            and calls.search(path.read_text(encoding="utf-8")))
        self.assertEqual(callers, [], "profile deletes need a draft -> confirm gate before they are wired")

    def test_agent_tools_stay_read_only_or_draft(self):
        from app.core.agent.tools import TOOLS
        from skills import registry
        names = set(TOOLS) | {tool.name for tool in registry.agent_tools()}  # main-path tools included
        self.assertFalse({name for name in names if re.search(r"remove|delete|xoa", name)})


if __name__ == "__main__":
    unittest.main()
