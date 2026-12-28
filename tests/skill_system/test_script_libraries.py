"""PyYAML and beautifulsoup4 for a skill's script: pinned, checked, read-only (libraries.py; owner, 2026-12-28)."""
import io
import tarfile
import zipfile
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import pytest

from app.skill_runtime.custom_skills import libraries, sandbox

INSTALLED = Path(__file__).resolve().parents[2] / "data" / "python-wasi"
USES = {"scripts/a.py": b"import yaml"}


@pytest.fixture
def installed(monkeypatch):
    """The real runtime and libraries of this computer; never fetched by a test."""
    monkeypatch.setattr(sandbox, "RUNTIME_ROOT", INSTALLED)
    if not (sandbox.runtime_ready() and libraries.folder().is_dir()):
        pytest.skip("the pinned runtime and libraries are not installed on this computer")


def run(source, **files):
    code = {"scripts/a.py": source.encode(), **files}
    return sandbox.run(code, "scripts/a.py", {"x": 1}, 20, site=libraries.ensure(code))


@pytest.mark.parametrize("source, expected", [
    ("import yaml", True), ("def f():\n    from bs4 import BeautifulSoup", True), ("try:\n    import yaml\nexcept ImportError:\n    yaml = None", True),
    ("import json", False), ("from .yaml import x", False), ("print('import yaml')", False), ("import yaml(", False),
])
def test_a_run_gets_the_libraries_only_when_its_code_imports_one(source, expected):
    assert libraries.wanted({"scripts/a.py": source.encode()}) is expected
    assert not libraries.wanted({"note.txt": source.encode()})


def test_nothing_is_fetched_for_a_script_that_needs_none():
    with patch.object(libraries, "_download") as download:
        assert libraries.ensure({"scripts/a.py": b"import json"}) is None
    download.assert_not_called()


def test_an_archive_with_another_hash_is_refused_and_leaves_nothing():
    with patch.object(libraries, "_download", return_value=b"other"), pytest.raises(sandbox.RuntimeMissing, match="PyYAML.*không khớp"):
        libraries.ensure(USES)
    assert not list(sandbox.RUNTIME_ROOT.glob("site-*"))


def archives():
    """Stand-ins for the pinned files, with members that must not be kept."""
    source, wheel = io.BytesIO(), io.BytesIO()
    with tarfile.open(fileobj=source, mode="w:gz") as bundle:
        for name in ("p/lib/yaml/__init__.py", "p/lib/yaml/../../../evil.py", "p/setup.py", "p/lib/other/x.py", "p/lib/yaml/_yaml.so"):
            member = tarfile.TarInfo(name)
            member.size = 1
            bundle.addfile(member, io.BytesIO(b"1"))
    with zipfile.ZipFile(wheel, "w") as bundle:
        for name in ("bs4/__init__.py", "bs4/../../evil.py", "bs4-1.dist-info/METADATA", "json.py"):
            bundle.writestr(name, "1")
    return source.getvalue(), wheel.getvalue()


def test_only_the_python_files_of_the_module_are_kept_and_fetched_once(monkeypatch):
    source, wheel = archives()
    monkeypatch.setattr(libraries, "PINNED", (
        replace(libraries.PINNED[0], sha256=sha256(source).hexdigest(), inside="p/lib/"),
        replace(libraries.PINNED[1], sha256=sha256(wheel).hexdigest())))
    with patch.object(libraries, "_download", side_effect=[source, wheel]) as download:
        site = libraries.ensure(USES)
        assert libraries.ensure(USES) == site
    assert download.call_count == 2
    assert {path.relative_to(site).as_posix() for path in site.rglob("*") if path.is_file()} == {"yaml/__init__.py", "bs4/__init__.py"}
    assert not list(sandbox.RUNTIME_ROOT.rglob("evil.py")) and [path.name for path in sandbox.RUNTIME_ROOT.iterdir()] == [site.name]


def test_every_pin_is_an_exact_file_of_pypi():
    for library in libraries.PINNED:
        assert library.url.startswith("https://files.pythonhosted.org/packages/") and library.version in library.url
        assert len(library.sha256) == 64


USE_BOTH = """import yaml
from bs4 import BeautifulSoup
print(yaml.safe_load("a: [1, 2]"), yaml.safe_dump({"tên": "Bách khoa"}, allow_unicode=True).strip())
print(BeautifulSoup("<p class=x>Điểm <b>A</b></p>", "html.parser").select_one("p.x").get_text())
"""


def test_the_libraries_work_in_a_script(installed):
    result = run(USE_BOTH)
    assert result.status == "ok" and result.stdout.splitlines() == ["{'a': [1, 2]} tên: Bách khoa", "Điểm A"], result


@pytest.mark.parametrize("source", [
    "open('/site/yaml/__init__.py', 'a').write('x')", "open('/site/new.py', 'w').write('x')", "import os; os.remove('/site/typing_extensions.py')",
    "import socket; socket.create_connection(('pypi.org', 443))", "import subprocess, sys; subprocess.run([sys.executable, '-m', 'pip'])",
    "yaml.unsafe_load('!!python/object/apply:os.system [dir]')", "import yaml._yaml",
])
def test_a_script_with_libraries_gains_nothing_else(installed, source):
    before = {path: path.stat().st_mtime_ns for path in libraries.folder().rglob("*")}
    result = run(f"import yaml\n{source}\nprint('REACHED')")
    assert result.status == "error" and "REACHED" not in result.stdout, result
    assert {path: path.stat().st_mtime_ns for path in libraries.folder().rglob("*")} == before


def test_a_module_of_the_skill_wins_over_the_library(installed):
    result = run("import sys\nsys.path.insert(0, '/work/scripts')\nimport yaml\nprint(yaml.NAME)", **{"scripts/yaml.py": b"NAME = 'cua skill'"})
    assert result.stdout.strip() == "cua skill", result
