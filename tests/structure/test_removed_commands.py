"""Current docs never bring back the slash commands the owner removed on 2026-12-11.

Only «/hoi <câu hỏi>» is still a command (app/core/chat/commands.py). Every other one below is gone: those tasks are
asked for in plain words (agent loop, keyword routes) or done on the app's pages, so a doc, a SKILL.md, a reference
or the web client that tells the student to type one of them is wrong.

Scanned: docs/ (not docs/archive/ or docs/task_briefs/), skills/*/SKILL.md, skills/*/references/ and web/src. History
(the tracker's «Nhật ký», the old repo's improvement_*.md) names an old command by what it did («lệnh TKB»).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

REMOVED = ("lich", "dangky", "huylop", "tkb", "homnay", "chiduong", "tiendo", "don", "ketnoi", "model", "trogiup",
           "skill")
# A command stands on its own: not part of a path ("data/tkb", "app/core/model"), a URL or a longer word ("/skills").
MENTION = re.compile(r"(?<![\w./-])/(" + "|".join(REMOVED) + r")(?![\w/-]|\.\w)")

TEXT_SUFFIXES = {".md", ".txt", ".yaml", ".yml", ".json", ".ts", ".tsx", ".css", ".html"}


def _current_docs() -> list[Path]:
    docs = [path for path in (ROOT / "docs").rglob("*.md")
            if not {"archive", "task_briefs"} & set(path.relative_to(ROOT / "docs").parts[:-1])]
    skills = [*(ROOT / "skills").glob("*/SKILL.md"),
              *(path for path in (ROOT / "skills").glob("*/references/**/*") if path.suffix in TEXT_SUFFIXES)]
    web = [path for path in (ROOT / "web" / "src").rglob("*") if path.is_file() and path.suffix in TEXT_SUFFIXES]
    return sorted([*docs, *skills, *web])


def test_the_pattern_finds_commands_and_skips_paths():
    assert [m.group(1) for m in MENTION.finditer("gõ `/lich 9h`, «/skill <id>» hay /don.")] == ["lich", "skill", "don"]
    assert not MENTION.search("data/tkb, app/core/model, GET /v1/skills, /model-settings, /hoi, /lichsu, ./tkb, "
                              "<id>/skill.py")


def test_current_docs_do_not_mention_removed_commands():
    files = _current_docs()
    assert any(path.name == "SKILL.md" for path in files) and any("web" in path.parts for path in files)
    offenders = [f"{path.relative_to(ROOT).as_posix()}:{number}: /{match.group(1)}"
                 for path in files
                 for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                 for match in MENTION.finditer(line)]
    assert offenders == [], "lệnh đã bỏ ngày 2026-12-11; chỉ /hoi còn là lệnh:\n" + "\n".join(offenders)
