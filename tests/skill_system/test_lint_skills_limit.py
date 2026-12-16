"""The lint's SKILL.md length rule (scripts/lint_skills.py, RISKS.md B4) measures exactly what the agent loop's
``skill_view`` serves, against the loop's own limit: a SKILL.md that passes the lint is never cut."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from app.core.agent import tools as agent_tools
from skills import registry

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("lint_skills", ROOT / "scripts" / "lint_skills.py")
lint_skills = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lint_skills)


def test_the_lint_limit_is_the_skill_view_limit():
    assert lint_skills.SKILL_VIEW_LIMIT == agent_tools.SKILL_VIEW_LIMIT


@pytest.mark.parametrize("skill", [skill.id for skill in registry.SKILLS])
def test_the_lint_measures_what_skill_view_serves(skill):
    shown = lint_skills.skill_view_text(registry.folder_of(skill) / "SKILL.md")
    assert shown == registry.skill_document(skill)
    assert len(shown) < agent_tools.SKILL_VIEW_LIMIT


def test_timetable_lookup_is_served_whole_with_its_details_in_references():
    """B4: the details left SKILL.md for references/action_va_tool.md, which skill_view also serves."""
    result = agent_tools.execute_read('skill_view', agent_tools.SkillView(skill='timetable-lookup'), {}, None)
    assert result['truncated'] is False and 'references/action_va_tool.md' in result['content']
    assert 'references/action_va_tool.md' in result['files']
    details = registry.skill_document('timetable-lookup', 'references/action_va_tool.md')
    assert 'turn_notices' in details and 'keyword_cases.jsonl' in details and 'class_refresh' in details
