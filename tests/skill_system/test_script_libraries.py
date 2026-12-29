"""The approved libraries and the Python with zlib for a skill's script: pinned, checked, read-only (libraries.py,
scripts/build_sandbox_python.py; owner, 2026-12-28)."""
import base64
import io
import tarfile
import zipfile
import zlib
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import pytest

from app.skill_runtime.custom_skills import libraries, sandbox, script_scan

INSTALLED = Path(__file__).resolve().parents[2] / "data" / "python-wasi"
USES = {"scripts/a.py": b"import yaml"}
MAIN = "\nif __name__ == '__main__':\n    pass\n"


@pytest.fixture
def installed(monkeypatch):
    """The real runtime and libraries of this computer; never fetched by a test."""
    monkeypatch.setattr(sandbox, "RUNTIME_ROOT", INSTALLED)
    if not (sandbox.runtime_ready() and libraries.folder().is_dir()):
        pytest.skip("the pinned runtime and libraries are not installed on this computer")


def run(source, args=(), **files):
    code = {"scripts/a.py": source.encode(), **files}
    return sandbox.run(code, "scripts/a.py", {"x": 1}, 20, args=None if args is None else list(args), site=libraries.ensure(code))


def test_the_scan_lets_only_the_approved_libraries_through():
    def problem(line):
        return script_scan.scan({"scripts/a.py": line + MAIN})[0].problem
    assert problem("import yaml, bs4.element\nfrom soupsieve import select") is None
    assert problem("import yaml, requests, numpy") == "cần thư viện ngoài: numpy, requests"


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


@pytest.mark.parametrize("args", [(), None])  # a command line, and a script that reads input.json
def test_the_libraries_work_in_both_kinds_of_script(installed, args):
    result = run(USE_BOTH, args)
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
    result = run("import yaml\nprint(yaml.NAME)", **{"scripts/yaml.py": b"NAME = 'cua skill'"})
    assert result.stdout.strip() == "cua skill", result


# The Python with zlib ----------------------------------------------------------------------------------------------

@pytest.fixture
def with_zlib(installed):
    if not sandbox.has_zlib():
        pytest.skip("scripts/build_sandbox_python.py was not run on this computer")


def original(monkeypatch):
    monkeypatch.setattr(sandbox, "settings", replace(sandbox.settings, skill_sandbox_zlib=False))


def compressed_pdf(text):
    content = zlib.compress(f"BT /F1 12 Tf 10 100 Td ({text}) Tj ET".encode())
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
               b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
               b"<</Length %d/Filter/FlateDecode>>stream\n%s\nendstream" % (len(content), content),
               b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    pdf, offsets = b"%PDF-1.4\n", []
    for number, item in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj%sendobj\n" % (number, item)
    table = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return pdf + b"xref\n0 6\n0000000000 65535 f \n" + table + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % len(pdf)


def test_the_file_in_use_is_the_pinned_build(with_zlib):
    assert sha256((sandbox.runtime_dir() / sandbox.ZLIB_WASM).read_bytes()).hexdigest() == sandbox.ZLIB_WASM_SHA256


def test_a_script_compresses_and_reads_back_what_this_computer_reads(with_zlib):
    result = run("""import base64, gzip, io, zipfile, zlib
data = "Bách khoa ".encode() * 5000
assert gzip.decompress(gzip.compress(data)) == data and zlib.crc32(data) == __import__("binascii").crc32(data)
out = io.BytesIO()
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
    archive.writestr("a.txt", data)
print(base64.b64encode(out.getvalue()).decode())
""")
    assert result.status == "ok", result
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(result.stdout))) as archive:
        assert archive.read("a.txt").decode() == "Bách khoa " * 5000


def test_openpyxl_writes_and_reads_a_workbook(with_zlib):
    result = run("""import io, openpyxl
book, out = openpyxl.Workbook(), io.BytesIO()
book.active.append(["Điểm", 8.5])
book.save(out)
print([cell.value for cell in openpyxl.load_workbook(out).active[1]])
""")
    assert (result.status, result.stdout.strip()) == ("ok", "['Điểm', 8.5]"), result


def test_pypdf_reads_a_compressed_pdf(with_zlib):
    pdf = base64.b64encode(compressed_pdf("Xin chao")).decode()
    result = run(f"import base64, io, pypdf\nprint(pypdf.PdfReader(io.BytesIO(base64.b64decode({pdf!r}))).pages[0].extract_text())")
    assert (result.status, result.stdout.strip()) == ("ok", "Xin chao"), result


def test_a_small_file_that_unpacks_to_a_gigabyte_stops_at_the_memory_limit(with_zlib):
    result = run("""import zlib
pack = zlib.compressobj()
data = b"".join(pack.compress(bytes(1 << 20)) for _ in range(1024)) + pack.flush()
print(len(zlib.decompress(data)))
""")
    assert result.status == "memory" and result.stdout == "", result


def test_the_original_python_comes_back_with_the_libraries_it_had(installed, monkeypatch):
    original(monkeypatch)
    assert not sandbox.has_zlib() and libraries.modules() == {"yaml", "bs4", "soupsieve", "typing_extensions"}
    assert run("import json\nprint('ok')").stdout.strip() == "ok"
    refused = run("import zlib")
    assert refused.status == "error" and "zlib" in refused.stderr
    assert libraries.ensure({"scripts/a.py": b"import openpyxl"}) is None


def test_a_computer_without_the_build_uses_the_original():
    (sandbox.runtime_dir() / "lib").mkdir(parents=True)
    (sandbox.runtime_dir() / "python.wasm").write_bytes(b"")
    before = libraries.folder()
    assert sandbox.runtime_ready() and not sandbox.has_zlib()
    (sandbox.runtime_dir() / sandbox.ZLIB_WASM).write_bytes(b"")
    assert sandbox.has_zlib() and {"openpyxl", "et_xmlfile", "pypdf"} <= libraries.modules() and libraries.folder() != before


def test_the_packaged_app_uses_the_python_and_libraries_it_came_with(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "SHIPPED", tmp_path / "python-wasi")
    assert not sandbox.runtime_ready()
    (tmp_path / "python-wasi" / sandbox.VERSION / "lib").mkdir(parents=True)
    (sandbox.SHIPPED / sandbox.VERSION / sandbox.ZLIB_WASM).write_bytes(b"")
    assert sandbox.has_zlib() and sandbox.ensure_runtime() == sandbox.SHIPPED / sandbox.VERSION  # nothing to fetch
    name = libraries.folder().name
    assert libraries.folder().parent == sandbox.RUNTIME_ROOT
    (sandbox.SHIPPED / name).mkdir()
    assert libraries.ensure(USES) == sandbox.SHIPPED / name


def test_a_run_writes_nothing_beside_the_python_the_app_came_with(installed, tmp_path, monkeypatch):
    before = {path: path.stat().st_mtime_ns for path in INSTALLED.rglob("*")}
    monkeypatch.setattr(sandbox, "SHIPPED", INSTALLED)
    monkeypatch.setattr(sandbox, "RUNTIME_ROOT", tmp_path / "home")
    assert run("import yaml\nprint(yaml.safe_load('[1, 2]'))").stdout.strip() == "[1, 2]"
    assert [path.suffix for path in (tmp_path / "home" / sandbox.VERSION).iterdir()] == [".cwasm"]  # compiled once, kept in HOME
    assert {path: path.stat().st_mtime_ns for path in INSTALLED.rglob("*")} == before


def test_the_build_script_pins_what_it_downloads_and_installs_only_the_pinned_result(tmp_path):
    from scripts import build_sandbox_python as builder
    assert builder.PYTHON == sandbox.VERSION
    assert all(url.startswith("https://") and len(pinned) == 64 for url, pinned in builder.DOWNLOADS.values())
    (tmp_path / next(iter(builder.DOWNLOADS))).write_bytes(b"other")
    with pytest.raises(SystemExit, match="không khớp"):
        builder.download(tmp_path)
    (tmp_path / "x.wasm").write_bytes(b"other")
    with pytest.raises(SystemExit, match="không đưa vào app"):
        builder.install(tmp_path / "x.wasm")
