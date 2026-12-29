"""Build the packaged app: one folder that runs on a Windows x64 computer with nothing installed (docs/packaging_plan.md,
8b; how to release: docs/release.md).

    .venv\\Scripts\\python.exe -X utf8 scripts/release/build.py                 # from the commit you are on
    .venv\\Scripts\\python.exe -X utf8 scripts/release/build.py --dirty         # a trial, with what is not committed yet
        --originals FOLDER   where the originals of the sources are, when they are not in this checkout
        --folder-only        without the installer (installer.py)

Free: nothing is indexed and no model is called. The result, .release/build/BK-Agent/ and its installer:

    python/             Python of python.org (embeddable, signed) and the packages of requirements-release.txt
    app/ skills/ mcp_servers/ desktop/ config/ bk_agent.py run_local.py
    python-wasi/        the script sandbox's Python and libraries
    corpus/             the regulations package (corpus.py)
    webview2/           Microsoft's installer of WebView2, for a computer without it (desktop/webview2.py)
    licenses/           licenses.py
    release.json        the versions (version.json) and the commit; this file is what makes it the packaged app

Our own files come out of the commit, never out of the working folder, so data/, .env and other things beside them cannot
come along; what git does not hold is named here one by one. scan.py looks at the result. The list of files with their
hashes goes to .release/build/files.txt: two builds of one commit give the same list.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.release import corpus, installer, licenses, scan  # noqa: E402
from scripts.release.common import CACHE, PRIVATE, ROOT, WORK, Stop, commit_to_build, fetch, say, sha256, take  # noqa: E402

BUILD = WORK / "build"
PROGRAM = BUILD / "BK-Agent"
VERSIONS = ROOT / "scripts" / "release" / "version.json"

PYTHON = "3.14.11"
PYTHON_ZIP = (f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embeddable-amd64.zip",
              "516a66eb4ac3e0ae7d3ec16ae637f7857b4e7e50bfd7655a66a3c483cfbc8c47")
# Only the app's own folder, never another Python of the computer: no "import site", no PYTHONPATH.
PTH = "python314.zip\n.\nLib\\site-packages\n..\n"
# onnxruntime needs two DLLs of the Visual C++ runtime that neither it nor Python brings, and a clean Windows lacks them.
# Same version as the vcruntime140.dll of Python; signed by Microsoft (checked below).
MSVC = ("https://files.pythonhosted.org/packages/57/99/0571bb13baed5596b7b941254a51ed1bb70fa81e6f8d2bac25b104a84aa3/"
        "msvc_runtime-14.51.36231-cp314-cp314-win_amd64.whl",
        "55a017355394fa78f87dbab6967cf2131398671ca0a77f8c97dadfc6c6f3de38")
DLLS = ("msvcp140.dll", "msvcp140_1.dll")
# Microsoft changes this file now and then, so its signature is checked and not a hash.
WEBVIEW2 = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"

OURS = ("app", "skills", "mcp_servers", "desktop", "config/persona.yaml", "config/student_request_templates.yaml",
        "config/wayfinding", "bk_agent.py", "run_local.py")
WEB = ("web",)
DIST = "app/web/dist"
GOOGLE_CLIENT = PRIVATE / "google-client.json"


def wanted(name: str) -> bool:
    """Our files the installed app has no use for: tests, notes for developers, the tool template and its scripts."""
    parts = name.split("/")
    if "tests" in parts or parts[-1] == "conftest.py":
        return False
    if parts[0] == "mcp_servers":
        return parts[1] != "scripts" and "_template" not in parts and not (len(parts) == 2 and parts[1].endswith((".md", "MAP.json")))
    return name != "skills/README.md"


def clean(folder: Path) -> None:
    """Only a folder this script made."""
    if folder.exists():
        if not folder.resolve().is_relative_to(BUILD.resolve()):
            raise Stop(f"không xóa {folder}: nằm ngoài {BUILD}")
        shutil.rmtree(folder)
    folder.mkdir(parents=True)


def web_pages(program: Path) -> None:
    npm = shutil.which("npm")
    if npm is None:
        raise Stop("không thấy npm; cài Node.js rồi chạy lại.")
    if not (ROOT / "web" / "node_modules").is_dir():
        subprocess.run([npm, "ci"], cwd=ROOT / "web", check=True)
    subprocess.run([npm, "run", "build"], cwd=ROOT / "web", check=True, stdout=subprocess.DEVNULL)
    shutil.copytree(ROOT / DIST, program / DIST)


def _signer(path: Path) -> str:
    script = "$s = Get-AuthenticodeSignature -LiteralPath $env:SIGNED; [Console]::Out.Write(\"$($s.Status)|$($s.SignerCertificate.Subject)\")"
    return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True,
                          env={**os.environ, "SIGNED": str(path)}, check=True).stdout


def by_microsoft(path: Path) -> None:
    if not _signer(path).startswith("Valid|CN=Microsoft "):
        raise Stop(f"{path.name} không có chữ ký hợp lệ của Microsoft. Xóa bản đã tải trong {CACHE} rồi dựng lại.")


def webview2(folder: Path) -> None:
    kept = CACHE / "webview2" / "MicrosoftEdgeWebview2Setup.exe"
    if not kept.is_file():
        say(f"  tải {kept.name}")
        kept.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(WEBVIEW2, timeout=60) as answer:
            kept.write_bytes(answer.read())
    by_microsoft(kept)
    folder.mkdir()
    shutil.copyfile(kept, folder / kept.name)


def python(folder: Path) -> None:
    with zipfile.ZipFile(fetch(*PYTHON_ZIP, folder=CACHE / "python")) as bundle:
        bundle.extractall(folder)
    (folder / "python314._pth").write_text(PTH, encoding="ascii", newline="\r\n")
    with zipfile.ZipFile(fetch(*MSVC, folder=CACHE / "msvc")) as bundle:
        for name in DLLS:
            inside = next(entry for entry in bundle.namelist() if entry.endswith(f".data/data/{name}"))
            (folder / name).write_bytes(bundle.read(inside))
            by_microsoft(folder / name)
    packages(folder / "Lib" / "site-packages")


def packages(site: Path) -> None:
    """requirements-release.txt, by hash, for the Python inside; then what only pip or a developer needs is taken out."""
    aim = ["--no-deps", "--only-binary=:all:", "--python-version", "3.14", "--implementation", "cp", "--platform", "win_amd64",
           "--abi", "cp314", "--abi", "abi3", "--abi", "none", "--require-hashes", "-r", str(ROOT / "requirements-release.txt"),
           "--find-links", str(ROOT / "scripts" / "release" / "wheels"), "--disable-pip-version-check", "-q"]
    wheels = CACHE / "wheels"
    subprocess.run([sys.executable, "-m", "pip", "download", *aim, "--dest", str(wheels), "--find-links", str(wheels)], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", *aim, "--no-index", "--find-links", str(wheels), "--no-compile",
                    "--target", str(site)], check=True)
    shutil.rmtree(site / "bin", ignore_errors=True)  # launchers with the path of this computer in them
    for folder in [path for path in site.rglob("tests") if path.is_dir()]:
        shutil.rmtree(folder, ignore_errors=True)
    for info in site.glob("*.dist-info"):
        for name in ("direct_url.json", "REQUESTED"):  # where the wheel lay on this computer
            (info / name).unlink(missing_ok=True)
        record = info / "RECORD"
        kept = [line for line in record.read_text(encoding="utf-8").splitlines()
                if (site / line.split(",")[0].strip('"')).exists() or line.startswith('"')]
        record.write_text("\n".join(kept) + "\n", encoding="utf-8", newline="\n")


def sandbox(folder: Path, texts: Path) -> list[str]:
    """The Python with zlib of the script sandbox and its libraries, where app/skill_runtime/custom_skills/sandbox.py looks
    first (SHIPPED). python-zlib.wasm has no download: scripts/build_sandbox_python.py builds it on the owner's computer."""
    from app.skill_runtime.custom_skills import libraries
    from app.skill_runtime.custom_skills import sandbox as runtime

    built = ROOT / "data" / "python-wasi" / runtime.VERSION / runtime.ZLIB_WASM
    if not built.is_file() or sha256(built) != runtime.ZLIB_WASM_SHA256:
        raise Stop(f"thiếu {built} hoặc không đúng bản đã ghim. Chạy scripts/build_sandbox_python.py.")
    target = folder / runtime.VERSION
    with zipfile.ZipFile(fetch(runtime.URL, runtime.SHA256, folder=CACHE / "python-wasi")) as bundle:
        for name in bundle.namelist():
            if name.startswith("lib/") and not name.endswith("/"):
                path = target / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(bundle.read(name))
        (texts / "python-wasi.txt").write_bytes(bundle.read("LICENSE"))
    shutil.copyfile(built, target / runtime.ZLIB_WASM)
    pins = "-".join(["site", _pins(libraries.PINNED)])
    lines = [f"- CPython {runtime.VERSION} cho WebAssembly (sandbox chạy script của skill): PSF-2.0", "- zlib 1.4 trong python-zlib.wasm: Zlib"]
    for library in libraries.PINNED:
        archive = fetch(library.url, library.sha256, folder=CACHE / "python-wasi").read_bytes()
        for name, content in libraries._sources(library, archive).items():  # noqa: SLF001 - the app's own reading of the archive
            path = folder / pins / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        (texts / f"python-wasi-{library.name}.txt").write_bytes(_licence_of(library.name, archive))
        lines.append(f"- {library.name} {library.version} (trong sandbox): xem python-wasi-{library.name}.txt")
    return lines


def _pins(pinned) -> str:
    import hashlib
    return hashlib.sha256("".join(library.sha256 for library in pinned).encode()).hexdigest()[:12]  # libraries.folder()


def _licence_of(name: str, archive: bytes) -> bytes:
    if zipfile.is_zipfile(io.BytesIO(archive)):
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            texts = [bundle.read(entry) for entry in sorted(bundle.namelist()) if licenses.LICENCE_FILE.search(entry.rsplit("/", 1)[-1])]
    else:
        import tarfile
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            texts = [bundle.extractfile(member).read() for member in bundle.getmembers()
                     if member.isfile() and member.name.count("/") == 1 and licenses.LICENCE_FILE.search(member.name)]
    if not texts:
        raise Stop(f"không thấy giấy phép trong gói {name}")
    return b"\n\n".join(texts)


def compile_all(program: Path) -> None:
    """Bytecode of every module, trusted without a look at the source: the installed app then starts fast the first time and
    writes nothing in its own folder. Every folder is compiled by the Python that will read it."""
    run = [str(program / "python" / "python.exe"), "-X", "utf8", "-m", "compileall", "-q", "-f", "--invalidation-mode", "unchecked-hash",
           "-s", str(program)]
    site = program / "python" / "Lib" / "site-packages"
    parts = [[str(program / name) for name in ("app", "skills", "mcp_servers", "desktop", "bk_agent.py", "run_local.py")]]
    heavy = sorted((path for path in site.iterdir() if path.suffix in ("", ".py") and path.name != "__pycache__"), key=lambda path: path.name)
    parts += [[str(path) for path in heavy[start::3]] for start in range(3)]
    # A package may carry a file for another Python version, which does not compile: it is never imported either.
    for process in [subprocess.Popen([*run, *part], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for part in parts if part]:
        process.wait()
    missing = [path for path in (program / "app").rglob("*.py") if not list((path.parent / "__pycache__").glob(f"{path.stem}.cpython-314.pyc"))]
    if missing:
        raise Stop(f"chưa biên dịch được {missing[0]} và {len(missing) - 1} tệp khác")


def build(dirty: bool, originals: Path) -> Path:
    started = time.monotonic()
    commit = commit_to_build((*OURS, *corpus.PATHS, *WEB, "requirements-release.txt", "scripts/release"), dirty)
    versions = json.loads(VERSIONS.read_text(encoding="utf-8"))
    say(f"BK-Agent {versions['app']}, quy chế {versions['corpus']}, commit {commit[:12]}")
    clean(PROGRAM)
    texts = PROGRAM / "licenses"
    texts.mkdir()

    say(f"  mã của app: {len(take(commit, OURS, PROGRAM, wanted))} tệp")
    if GOOGLE_CLIENT.is_file():
        shutil.copyfile(GOOGLE_CLIENT, PROGRAM / scan.CLIENT)
        say("  có client Google dùng chung")
    else:
        say(f"  CHƯA có client Google dùng chung ({GOOGLE_CLIENT}): sinh viên phải tự tạo client để nối Google Calendar")
    with ThreadPoolExecutor(5) as pool:  # parts that share no file
        parts = [pool.submit(web_pages, PROGRAM), pool.submit(python, PROGRAM / "python"), pool.submit(webview2, PROGRAM / "webview2"),
                 pool.submit(corpus.build, PROGRAM / "corpus", commit, originals)]
        extra = pool.submit(sandbox, PROGRAM / "python-wasi", texts).result()
        for part in parts:
            part.result()
    say(f"  giao diện, Python, thư viện, sandbox: xong sau {time.monotonic() - started:.0f} s")
    with zipfile.ZipFile(fetch(*MSVC, folder=CACHE / "msvc")) as bundle:
        (texts / "microsoft-visual-c++-runtime.txt").write_bytes(
            bundle.read(next(name for name in bundle.namelist() if name.endswith("licenses/LICENSE"))))
    licenses.write(PROGRAM, [f"- Python {PYTHON}: PSF-2.0 (python\\LICENSE.txt)", *extra,
                             f"- {', '.join(DLLS)} của Microsoft Visual C++ Runtime: xem microsoft-visual-c++-runtime.txt",
                             "- MicrosoftEdgeWebview2Setup.exe: bộ cài WebView2 của Microsoft, nguyên bản và còn chữ ký số",
                             "- Dữ liệu bản đồ khuôn viên (config\\wayfinding): © những người đóng góp OpenStreetMap, ODbL 1.0"])
    compile_all(PROGRAM)
    say(f"  biên dịch sẵn: xong sau {time.monotonic() - started:.0f} s")
    (PROGRAM / "release.json").write_text(json.dumps({**versions, "commit": commit}, indent=2) + "\n", encoding="utf-8", newline="\n")

    lines = scan.check(PROGRAM)
    say(f"  quét bí mật: {len(lines)} tệp, không có gì phải dừng")
    (BUILD / "files.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    size = sum(int(line.split()[1]) for line in lines)
    say(f"Xong: {PROGRAM}, {size / 1e6:.0f} MB, {time.monotonic() - started:.0f} s")
    return PROGRAM


def main() -> None:
    parser = argparse.ArgumentParser(description="Dựng thư mục cài của BK-Agent.")
    parser.add_argument("--dirty", action="store_true", help="dựng thử cả phần chưa commit")
    parser.add_argument("--originals", type=Path, default=ROOT / corpus.SOURCES, help="thư mục có tệp gốc của các nguồn quy chế")
    parser.add_argument("--folder-only", action="store_true", help="chỉ dựng thư mục, không đóng thành bộ cài")
    args = parser.parse_args()
    if os.name != "nt":
        raise Stop("chỉ dựng được trên Windows")
    program = build(args.dirty, args.originals)
    if not args.folder_only:
        installer.pack(program, f"BK-Agent-Setup-{json.loads(VERSIONS.read_text(encoding='utf-8'))['app']}-thu" if args.dirty else "")


if __name__ == "__main__":
    main()
