"""The skills and the tools agree (bước 5): ``scripts/lint_skills.py`` passes on the repo, ``SKILL_TOOL_MAP`` is
current, and the lint catches each kind of mistake on a small made-up repo."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

from mcp_servers.scripts import build_skill_map as skill_map

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("lint_skills", ROOT / "scripts" / "lint_skills.py")
lint_skills = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lint_skills)

ERRORS = "\n".join(["| error_code | Làm gì |", "|---|---|", *(f"| `{code}` | x |" for code in lint_skills.CODES)])


def test_the_repo_passes_the_lint() -> None:
    assert lint_skills.lint() == []


def test_the_map_is_current_and_names_every_skill_and_tool() -> None:
    assert skill_map.stale(skill_map.outputs()) == []
    data = json.loads(skill_map.OUT_JSON.read_text(encoding="utf-8"))
    assert set(data["tools"]) == {path.parent.name for path in skill_map.TOOLS.glob("*/*/tool.yaml")
                                  if not path.parent.parent.name.startswith("_")}
    assert {tool["full_name"] for tool in data["tools"].values()} == {
        f"mcp__{path.parent.parent.name}__{path.parent.name}" for path in skill_map.TOOLS.glob("*/*/tool.yaml")
        if not path.parent.parent.name.startswith("_")}
    assert len(data["skills"]) == len([path for path in skill_map.SKILLS.glob("*/SKILL.md")])
    assert data["shared"] == ["list_skills", "ping", "read_memory", "school_week"]


def skill_md(steps: str, extra: str = "", migration: str = "| `x.py` | `mcp__campus__look` |") -> str:
    return (f"---\nid: demo\nname: Demo\ndescription: Thử.\n---\n\n# Demo\n\n{skill_map.SECTION}\n\n"
            f"Gọi `mcp__system__ping` trước.\n\n| Bước | Tool | Tham số | Khi nào |\n|---|---|---|---|\n{steps}\n\n"
            f"{ERRORS}\n\n| Script cũ | Tool mới |\n|---|---|\n{migration}\n\n## Khi nào dùng\n\n{extra}\n")


@pytest.fixture
def repo(tmp_path):
    tools, skills = tmp_path / "tools", tmp_path / "skills"
    for server, name, owners, schema in (("system", "ping", [], {}),
                                         ("campus", "look", ["demo"], {"properties": {"q": {}, "n": {}}, "required": ["q"]})):
        (tools / server / name).mkdir(parents=True)
        (tools / server / name / "tool.yaml").write_text(
            yaml.safe_dump({"name": name, "skills": owners, "inputSchema": schema}), encoding="utf-8")
    (skills / "demo").mkdir(parents=True)

    def lint(text: str) -> list[str]:
        (skills / "demo" / "SKILL.md").write_text(text, encoding="utf-8")
        return lint_skills.lint(tools, skills, check_map=False)
    return lint, skills


def test_a_good_skill_passes(repo) -> None:
    lint, _ = repo
    assert lint(skill_md("| 1 | `mcp__campus__look` | `q`, `n` | Tìm |")) == []


@pytest.mark.parametrize("text, words", [
    (skill_md("| 1 | `mcp__campus__nope` | — | x |"), "không phải tool"),
    (skill_md("| 1 | `mcp__system__look` | `q` | x |"), "tool ở server con «campus»"),
    (skill_md("| 1 | `mcp__campus__look` | `q` | x |", "Gọi `mcp__mcp_servers__look`."), "mcp__mcp_servers__look"),
    (skill_md("| 1 | `mcp__campus__look` | `q`, `z` | x |"), "không có tham số z"),
    (skill_md("| 1 | `mcp__campus__look` | `n` | x |"), "thiếu tham số bắt buộc q"),
    (skill_md("| 1 | `mcp__system__ping` | — | x |"), "không có trong bảng các bước"),
    (skill_md("| 1 | `mcp__campus__look` | `q` | x |").replace("| `INTERNAL` | x |\n", ""), "thiếu INTERNAL"),
    (skill_md("| 1 | `mcp__campus__look` | `q` | x |").replace("Gọi `mcp__system__ping` trước.", ""), "ping"),
    (skill_md("| 1 | `mcp__campus__look` | `q` | x |", "Chạy `python skills/demo/scripts/a.py`."), "script cũ"),
    (skill_md("| 1 | `mcp__campus__look` | `q` | x |", "Xem `app/khong_co.py`."), "không tồn tại"),
    (skill_md("| 1 | `mcp__campus__look` | `q` | x |", migration=""), "thiếu bảng chuyển đổi"),
    ("---\nid: demo\nname: Demo\ndescription: Thử.\n---\n\n# Demo\n", "thiếu mục"),
    (skill_md("| 1 | `mcp__campus__look` | `q` | x |", "x" * 8000), "phải dưới 8000"),
])
def test_each_mistake_is_caught(repo, text, words) -> None:
    lint, _ = repo
    problems = lint(text)
    assert any(words in problem for problem in problems), problems


def test_old_scripts_in_the_migration_table_are_allowed_but_a_scripts_folder_is_not(repo) -> None:
    lint, skills = repo
    text = skill_md("| 1 | `mcp__campus__look` | `q` | x |",
                    migration="| `skills/demo/scripts/api_tools.py` | `mcp__campus__look` |")
    assert lint(text) == []
    (skills / "demo" / "scripts").mkdir()
    assert any("scripts/ còn tồn tại" in problem for problem in lint(text))
