"""The built-in skill registry built from each folder's skill.py (Phase 4b of docs/improvement_plan.md)."""
import json
from pathlib import Path

import pytest

from app.core.skills.api import Skill, TaskAction
from skills import registry
from tests.structure.test_architecture_imports import SKILL_REQUIRES

ROOT = Path(__file__).resolve().parents[2]
SKILLSET = ROOT / "skills"


def folder_of(skill: Skill) -> str:
    return skill.id.replace("-", "_")


def test_catalogue_is_unchanged_from_the_old_builtin_list():
    golden = json.loads((ROOT / "tests" / "golden" / "builtin_catalog.json").read_text(encoding="utf-8"))
    assert registry.public_catalog() == golden


def test_every_skill_folder_declares_its_skill():
    """skills/<folder>/: SKILL.md (required) and references/; the code and its skill.py in app/skill_runtime/<folder>/."""
    folders = {path.parent.name for path in SKILLSET.glob("*/__init__.py")}
    assert folders == {folder_of(skill) for skill in registry.SKILLS}
    for skill in registry.SKILLS:
        folder = SKILLSET / folder_of(skill)
        assert (folder / "SKILL.md").is_file(), folder
        assert (ROOT / "app" / "skill_runtime" / folder_of(skill) / "skill.py").is_file(), folder
        assert not (folder / "scripts").exists(), folder  # the code left the folder in 4g
        assert not [path for path in folder.rglob("*.py") if path.name != "__init__.py"], folder
        assert (folder / "references").is_dir(), folder


def test_every_skill_action_has_a_method_and_engine_verbs_have_none():
    from app.core.tasks import task_agent as chat_tasks
    verbs = {"advisory", "clarify", "resume", "cancel", "confirm", "agent_run", "tasks_list", "task_switch"}
    for action in registry.task_actions():
        if action.name in verbs:
            assert action.method is None, action.name
        else:
            assert action.method and hasattr(chat_tasks.TaskAgent, action.method), action.name
    assert {name for name, owner in registry.action_owners().items() if owner == "student-workflows"} == verbs


def test_requires_match_the_architecture_rules():
    declared = {folder_of(skill): {needed.replace("-", "_") for needed in skill.requires}
                for skill in registry.SKILLS if skill.requires}
    assert declared == {folder: needs for folder, needs in SKILL_REQUIRES.items() if needs}


def test_reserved_ids_cover_catalogue_and_legacy_manifest_ids():
    assert registry.reserved_ids() == registry.BUILTIN_IDS | registry.LEGACY_TRUSTED_IDS
    assert {"student-qa", "regulations-qa", "schedule-reminder"} <= registry.reserved_ids()


def test_validate_refuses_an_action_with_two_owners(monkeypatch):
    clash = Skill(id="clash", name="x", description="x", handler="task-agent",
                  actions=(TaskAction("calendar_add", 999),))
    monkeypatch.setattr(registry, "SKILLS", (*registry.SKILLS, clash))
    monkeypatch.setattr(registry, "BY_ID", {**registry.BY_ID, "clash": clash})
    try:
        registry.validate()
    except registry.RegistryError as error:  # F117: raised, not asserted, so python -O keeps the check
        assert "calendar_add" in str(error)
    else:
        raise AssertionError("validate() accepted an action with two owners")


def test_validate_refuses_a_route_that_would_never_run(monkeypatch):
    """F041: only KEYWORD routes are dispatched; another stage would be skipped without a word."""
    import pytest
    from app.core.skills.api import Route, Stage
    stray = Skill(id="stray", name="x", description="x", handler="x",
                  routes=(Route(Stage.FALLBACK, 1, lambda turn: None, lambda turn, match: None),))
    monkeypatch.setattr(registry, "SKILLS", (*registry.SKILLS, stray))
    monkeypatch.setattr(registry, "BY_ID", {**registry.BY_ID, "stray": stray})
    with pytest.raises(registry.RegistryError, match="FALLBACK"):
        registry.validate()
    with pytest.raises(TypeError):
        Route(Stage.KEYWORD, 1, lambda turn: None)  # respond is required


def test_intent_accepts_only_declared_actions():
    import pytest
    from pydantic import ValidationError
    from app.core.tasks.intent_schema import Intent
    assert Intent(action="calendar_add").action == "calendar_add"
    with pytest.raises(ValidationError):
        Intent(action="send_money")


def test_prompt_action_block_is_assembled_from_every_skill():
    text = registry.intent_action_text()
    for skill in registry.SKILLS:
        for line in skill.intent_lines:
            assert line.text in text
    assert text.splitlines()[0].startswith("advisory:")


def test_every_skill_is_described_in_its_skill_md(tmp_path, monkeypatch):
    for skill in registry.SKILLS:
        assert registry.read_entry(registry.folder_of(skill.id))["id"] == skill.id
        assert skill.name and skill.summary and "\n" not in skill.summary
        if skill.model_invocable:
            assert "\nDùng khi:" in skill.description and "\nKhông dùng khi:" in skill.description, skill.id
    # A missing SKILL.md, a wrong id, an old dung_khi field or a description without its cases stops the app.
    first = registry.SKILLS[0]
    monkeypatch.setattr(registry, "STORE", tmp_path)
    with pytest.raises(registry.RegistryError, match="missing"):
        registry._described((first,))
    folder = tmp_path / first.id.replace("-", "_")
    folder.mkdir()
    (folder / "SKILL.md").write_text("---\nid: other\nname: x\ndescription: x\n---\n", encoding="utf-8")
    with pytest.raises(registry.RegistryError, match="names id"):
        registry._described((first,))
    (folder / "SKILL.md").write_text(f"---\nid: {first.id}\nname: x\ndescription: x\ndung_khi: y\n---\n",
                                     encoding="utf-8")
    with pytest.raises(registry.RegistryError, match="dung_khi is gone"):
        registry._described((first,))
    (folder / "SKILL.md").write_text(f"---\nid: {first.id}\nname: x\ndescription: x\n---\n", encoding="utf-8")
    with pytest.raises(registry.RegistryError, match="Dùng khi"):
        registry._described((first,))


def test_the_intent_prompt_lists_every_skill_and_says_unmatched_means_a_question():
    from app.core.tasks import intents as task_intents
    prompt = (Path(task_intents.__file__).with_name("intent_prompt.txt")).read_text(encoding="utf-8")
    assert "{skills}" in prompt and "không thuộc skill nào thì đó là câu hỏi: action=advisory" in prompt
    text = registry.intent_skill_text()
    listed = [skill for skill in registry.SKILLS if skill.model_invocable]
    assert all(f"## {skill.name}" in text for skill in listed)
    assert text.count("Dùng khi:") == text.count("Không dùng khi:") == len(listed)
    # Command-only skills (/tkb, /tiendo) stay out of the prompt until a paid eval adds them.
    assert not any(f"## {skill.name}" in text for skill in registry.SKILLS if not skill.model_invocable)
    assert "“Nhắc tôi 2h đi ngủ”" in text  # examples reach the model


def test_every_pointer_to_another_skill_names_a_real_skill():
    # "… → Hỏi đáp sinh viên": the model follows these names, so each must be a listed skill's name.
    import re
    names = {skill.name for skill in registry.SKILLS}
    for skill in registry.SKILLS:
        cases = skill.description.splitlines() + registry._cases(registry.ENTRIES[skill.id], "vi_du_khong_dung")
        for case in cases:
            for target in re.findall(r"→ ([^;(\n]+?)(?=\s*(?:\(|;|$))", case):
                assert target.strip() in names, (skill.id, case)
