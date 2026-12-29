"""The packaged app: what goes into it and what never does (scripts/release/; docs/packaging_plan.md, 8b)."""
from __future__ import annotations

import ast
import base64
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from app.core import paths
from app.skill_runtime.custom_skills import libraries, sandbox
from scripts.release import build, common, corpus, licenses, scan

ROOT = common.ROOT
PINS = dict(re.findall(r"^([A-Za-z0-9_.-]+)==\S+ --hash=sha256:([0-9a-f]{64})$", (ROOT / "requirements-release.txt").read_text(encoding="utf-8"), re.M))
# Module → the package it comes from, where the names differ.
PACKAGE = {"PIL": "pillow", "opentelemetry": "opentelemetry-api", "yaml": "PyYAML", "webview": "pywebview",
           "dotenv": "python-dotenv", "clr": "pythonnet", "System": "pythonnet", "google": "google-auth"}
# Parts the packaged app leaves out: each is imported only when it is turned on (GraphRAG, Langfuse, PostgreSQL).
OPTIONAL = {"graphrag_llm", "lancedb", "pandas", "langfuse", "psycopg"}


@pytest.fixture(scope="module")
def shipped() -> list[str]:
    listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *build.OURS],
                            capture_output=True, check=True).stdout.decode("utf-8")
    return [name for name in listed.split("\0") if name and build.wanted(name) and (ROOT / name).is_file()]


def test_every_library_the_app_imports_is_in_the_release(shipped):
    own, known = {"app", "skills", "mcp_servers", "desktop", "bk_agent", "run_local"}, {name.lower().replace("-", "_") for name in PINS}
    missing = {}
    for name in (name for name in shipped if name.endswith(".py")):
        for node in ast.walk(ast.parse((ROOT / name).read_text(encoding="utf-8"))):
            modules = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                       else [node.module] if isinstance(node, ast.ImportFrom) and node.module and not node.level else [])
            for top in {module.split(".")[0] for module in modules}:
                assert top != "zoneinfo", f"{name}: Windows không có dữ liệu múi giờ, dùng app.core.clock"
                if top in own | OPTIONAL | sys.stdlib_module_names or PACKAGE.get(top, top).lower().replace("-", "_") in known:
                    continue
                missing.setdefault(top, []).append(name)
    assert missing == {}, "thêm vào requirements-release.txt hoặc bỏ import"


def test_our_part_holds_what_the_code_reads_and_no_developer_files(shipped):
    assert {"bk_agent.py", "run_local.py", "desktop/shell.py", "app/main.py", "mcp_servers/server.py", "mcp_servers/servers.yaml",
            "config/persona.yaml", "config/student_request_templates.yaml", "config/wayfinding/places.yaml"} <= set(shipped)
    assert not [name for name in shipped if "/tests/" in name or name.endswith(("conftest.py", ".tmpl", "PROGRESS.md", "DECISIONS.md"))]
    assert not [name for name in shipped if name.startswith(("data/", "mcp_servers/scripts/", "app/web/"))]
    named = set()  # every file or folder of config/ the code names
    for name in (name for name in shipped if name.endswith(".py")):
        named |= set(re.findall(r"PROGRAM / \"config\" / \"([^\"]+)\"", (ROOT / name).read_text(encoding="utf-8")))
    ours = {path.removeprefix("config/") for path in build.OURS if path.startswith("config/")}
    assert named - {Path(scan.CLIENT).name} == ours


def test_the_pins_are_whole_and_our_own_wheel_is_the_pinned_one():
    assert len(PINS) == 72 and len(PINS) == sum(1 for line in (ROOT / "requirements-release.txt").read_text(encoding="utf-8").splitlines()
                                                 if line and not line.startswith("#"))
    wheel, = (ROOT / "scripts" / "release" / "wheels").glob("*.whl")
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() == PINS["proxy_tools"]


def test_the_versions_are_ones_the_app_can_compare():
    versions = json.loads(build.VERSIONS.read_text(encoding="utf-8"))
    assert set(versions) == {"app", "corpus", "updates"} and all(paths.VERSION.fullmatch(versions[name]) for name in ("app", "corpus"))


def test_the_app_is_told_where_new_versions_are_and_who_may_sign_them():
    updates = json.loads(build.VERSIONS.read_text(encoding="utf-8"))["updates"]
    assert set(updates) == {"url", "keys"} and re.fullmatch(r"https://\S+/releases/download/[^/]+/latest\.json", updates["url"])
    assert len(updates["keys"]) in (0, 2)  # none before scripts/release/publish.py keys; then the main one and the spare
    assert all(len(base64.b64decode(key, validate=True)) == 32 for key in updates["keys"])


def test_the_sandbox_folder_is_the_one_the_app_looks_for(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox, "SHIPPED", tmp_path)
    (tmp_path / sandbox.VERSION).mkdir()
    (tmp_path / sandbox.VERSION / sandbox.ZLIB_WASM).write_bytes(b"")
    assert libraries.folder().name == f"site-{build._pins(libraries.PINNED)}"


def test_the_regulations_say_what_kind_their_originals_were(tmp_path):
    for source, original in (("qd-a", "source.pdf"), ("hd-b", "source.html"), ("hd-c", None)):
        copy, full = tmp_path / "corpus" / corpus.SOURCES / source, tmp_path / "full" / source
        copy.mkdir(parents=True)
        full.mkdir(parents=True)
        (copy / "meta.json").write_text(json.dumps({"url": "https://ctt.hust.edu.vn/", "title": "Quy định"}), encoding="utf-8")
        if original:
            (full / original).write_bytes(b"x")
    assert corpus.add_originals(tmp_path / "corpus", tmp_path / "full") == {"pdf": 1, "html": 1, "không có": 1}
    kept = {path.parent.name: json.loads(path.read_text(encoding="utf-8")) for path in (tmp_path / "corpus").rglob("meta.json")}
    assert [kept[name].get("original") for name in ("qd-a", "hd-b", "hd-c")] == ["pdf", "html", None]
    assert all(meta["title"] == "Quy định" for meta in kept.values())
    with pytest.raises(common.Stop, match="--originals"):
        corpus.add_originals(tmp_path / "corpus", tmp_path / "nowhere")
    assert corpus.wanted("input/kb_01.md") and corpus.wanted("data/corpus_sources/qd-a/extracted.txt")
    assert not corpus.wanted("data/corpus_sources/qd-a/verify.md")


@pytest.fixture
def package(tmp_path) -> Path:
    root = tmp_path / "BK-Agent"
    for name in ("app/main.py", "config/persona.yaml", "python/python.exe", "release.json"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("x = 1\n", encoding="utf-8")
    return root


# Put together here: a whole key in this file would be found by the scan of the repo itself.
@pytest.mark.parametrize("name, content, why", [
    ("app/a.py", "KEY = 'sk-" + "a1" * 16 + "'", "khóa OpenAI"),
    ("config/x.yaml", "AIza" + "b" * 35, "khóa Google"),
    ("corpus/a.md", "GOCSPX-" + "c" * 24, "client secret"),
    ("skills/a.md", "-----BEGIN PRIVATE KEY-----\n" + "M" * 40, "khóa riêng"),
    ("app/.env", "A=1", "loại tệp"),
    ("app/chat.sqlite3", "", "loại tệp"),
    ("config/google-calendar-token.bin", "", "loại tệp"),
    ("python/Lib/a.py", "Sinh viên: SV0001@Example.edu.vn", "danh sách cấm"),
    ("data/personalization.json", "{}", "không thuộc bản phát hành: data"),
], ids=lambda value: value if value.isascii() and "/" in value and " " not in value else "")
def test_the_scan_stops_a_release_with_something_private(package, name, content, why):
    assert scan.look(package, [b"sv0001@example.edu.vn"])[0] == []
    (package / name).parent.mkdir(parents=True, exist_ok=True)
    (package / name).write_text(content, encoding="utf-8")
    found, _ = scan.look(package, [b"sv0001@example.edu.vn"])
    assert found and why in " ".join(found)
    assert not content or content not in " ".join(found)  # the message never repeats the key


def test_the_scan_leaves_the_shared_client_and_the_examples_of_others(package):
    (package / scan.CLIENT).write_text("GOCSPX-" + "c" * 24, encoding="utf-8")
    (package / "python" / "doc.txt").write_text("sk-" + "a1" * 16, encoding="utf-8")
    problems, files = scan.look(package, [])
    assert problems == [] and len(files) == 6 and all(re.fullmatch(r"[0-9a-f]{64} +\d+ \S+", line) for line in files)


def test_a_build_needs_the_owners_list_of_words(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "FORBIDDEN", tmp_path / "forbidden.txt")
    with pytest.raises(common.Stop, match="forbidden.txt"):
        scan.forbidden_words()
    (tmp_path / "forbidden.txt").write_text("# ghi chú\n\nSV0001@Example.edu.vn \n", encoding="utf-8")
    assert scan.forbidden_words() == [b"sv0001@example.edu.vn"]


def test_only_the_build_folder_is_ever_emptied(tmp_path):
    (tmp_path / "a.txt").write_text("a")
    with pytest.raises(common.Stop, match="không xóa"):
        build.clean(tmp_path)
    assert (tmp_path / "a.txt").is_file()


def test_every_package_without_a_licence_has_one_here():
    assert all((licenses.TEXTS / name).is_file() for name in licenses.MISSING.values())
