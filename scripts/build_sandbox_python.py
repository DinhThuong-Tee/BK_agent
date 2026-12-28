"""Build python-zlib.wasm: the script sandbox's Python (app/skill_runtime/custom_skills/sandbox.py) with zlib in it.

The published CPython WASI builds have no zlib, and python.wasm loads no extension at run time, so the file is linked again:
CPython's own objects of the same release (``_build-python-…zip``: libpython, config.c), plus ``Modules/zlibmodule.c`` and
zlib, compiled with the wasi-sdk that release used. Every download is pinned by SHA-256, and so is the result
(``sandbox.ZLIB_WASM_SHA256``): the build gives the same bytes each time. The original python.wasm is not touched;
SKILL_SANDBOX_ZLIB=false in .env goes back to it. Free, Windows x64 only; downloads about 720 MB once.

    .venv\\Scripts\\python.exe -X utf8 scripts/build_sandbox_python.py [--work FOLDER]

``--work`` keeps the downloads and the objects in that folder; without it they go to a temporary one, removed at the end.
A new version (Python, zlib, wasi-sdk): change the pins here and in sandbox.py, run, and put the SHA-256 it prints in
sandbox.ZLIB_WASM_SHA256 once the tests of tests/skill_system pass on it.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.skill_runtime.custom_skills import sandbox  # noqa: E402

PYTHON = "3.15.2"  # the version of sandbox.VERSION
ZLIB = "1.4"
SDK = "wasi-sdk-33.0-x86_64-windows"
# file: (address, SHA-256)
DOWNLOADS = {
    f"{SDK}.tar.gz": (f"https://github.com/WebAssembly/wasi-sdk/releases/download/wasi-sdk-33/{SDK}.tar.gz",
                      "df14ca2a2127c2d6b6be07e6f5549b3af9c1b3c0112430c200a4749970c59f06"),
    f"_build-python-{PYTHON}-wasi_sdk-33.zip": (
        f"https://github.com/brettcannon/cpython-wasi-build/releases/download/v{PYTHON}/_build-python-{PYTHON}-wasi_sdk-33.zip",
        "ad47177fb168b2acd527464c2cff7fd2b215a539fabbf4aca0f158f6e2dde629"),
    f"Python-{PYTHON}.tgz": (f"https://www.python.org/ftp/python/{PYTHON}/Python-{PYTHON}.tgz",
                             "f74e1db0eabd651cd01e4e2a00201bd41866abe74869ab716f9bf33cbbaa0943"),
    f"zlib-{ZLIB}.tar.gz": (f"https://github.com/madler/zlib/releases/download/v{ZLIB}/zlib-{ZLIB}.tar.gz",
                            "02dd159783677a749c04adbdd02b55b8a2bcc7e054f51b76b549199a916ad584"),
}
ZLIB_SOURCES = ("adler32", "crc32", "deflate", "infback", "inffast", "inflate", "inftrees", "trees", "zutil", "compress", "uncompr")
# From the Makefile of the release (CONFIGURE_LDFLAGS_NODIST, LIBS); -DHAVE_UNISTD_H gives zlib the 64-bit off_t CPython expects.
ZLIB_FLAGS = ["-O2", "-DNDEBUG", "-DHAVE_UNISTD_H=1", "-DHAVE_STDARG_H=1"]
PYTHON_FLAGS = ["-O3", "-DNDEBUG", "-std=c11", "-fno-strict-overflow", "-Wno-int-conversion", "-fvisibility=hidden",
                "-D_WASI_EMULATED_SIGNAL", "-D_WASI_EMULATED_GETPID", "-D_WASI_EMULATED_PROCESS_CLOCKS"]
LINK_FLAGS = ["-z", "stack-size=16777216", "-Wl,--stack-first", "-Wl,--initial-memory=41943040", "-Wl,--fatal-warnings"]
LIBRARIES = ["-ldl", "-lwasi-emulated-signal", "-lwasi-emulated-getpid", "-lwasi-emulated-process-clocks", "-lpthread", "-lm"]


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(work: Path) -> None:
    for name, (url, pinned) in DOWNLOADS.items():
        path = work / name
        if not path.is_file():
            print(f"Tải {name}…", flush=True)
            part = path.with_name(name + ".part")
            with urllib.request.urlopen(url, timeout=60) as response, part.open("wb") as out:
                shutil.copyfileobj(response, out, 1 << 20)
            part.replace(path)
        if (found := sha256(path)) != pinned:
            raise SystemExit(f"{name} có SHA-256 {found}, không khớp bản đã ghim. Không dựng.")


def _needed(name: str) -> bool:
    """The parts of the SDK this build reads (the whole one unpacks to several GB)."""
    inner = name.partition("/")[2]
    return (inner.startswith(("lib/clang/", "share/wasi-sysroot/include/wasm32-wasip1/", "share/wasi-sysroot/lib/wasm32-wasip1/"))
            or inner in {"bin/clang.exe", "bin/wasm-ld.exe"} or inner.startswith("bin/") and inner.endswith((".dll", ".cfg")))


def unpack(work: Path) -> None:
    print("Giải nén…", flush=True)
    for name, wanted in ((f"{SDK}.tar.gz", _needed), (f"zlib-{ZLIB}.tar.gz", lambda _: True),
                         (f"Python-{PYTHON}.tgz", lambda path: path.startswith((f"Python-{PYTHON}/Include/", f"Python-{PYTHON}/Modules/")))):
        with tarfile.open(work / name) as archive:
            for member in archive:
                if wanted(member.name):
                    archive.extract(member, work, filter="data")
    with zipfile.ZipFile(work / f"_build-python-{PYTHON}-wasi_sdk-33.zip") as archive:
        archive.extractall(work / "python-build")


def _once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise SystemExit(f"config.c của bản Python này khác bản script biết: không thấy đúng một chỗ {old!r}.")
    return text.replace(old, new)


def build(work: Path) -> Path:
    """Every path given to the compiler is relative to ``work``, so the bytes do not depend on where it is."""
    print("Biên dịch và liên kết…", flush=True)
    objects = work / "objects"
    shutil.rmtree(objects, ignore_errors=True)
    objects.mkdir()
    config = (work / "python-build/Modules/config.c").read_text(encoding="utf-8")
    config = _once(config, "extern PyObject* PyInit_binascii(void);", "extern PyObject* PyInit_binascii(void);\nextern PyObject* PyInit_zlib(void);")
    config = _once(config, '{"binascii", PyInit_binascii},', '{"binascii", PyInit_binascii},\n    {"zlib", PyInit_zlib},')
    (objects / "config.c").write_text(config, encoding="utf-8", newline="\n")
    clang = str(work / SDK / "bin/clang.exe")
    source = f"Python-{PYTHON}"

    def run(*arguments: str) -> None:
        subprocess.run([clang, "--target=wasm32-wasip1", f"--sysroot={SDK}/share/wasi-sysroot", *arguments], cwd=work, check=True)

    for name in ZLIB_SOURCES:
        run(*ZLIB_FLAGS, "-c", f"zlib-{ZLIB}/{name}.c", "-o", f"objects/z_{name}.o")
    includes = [f"-I{folder}" for folder in ("python-build", f"{source}/Include", f"{source}/Include/internal",
                                            f"{source}/Include/internal/mimalloc", f"{source}/Modules", f"zlib-{ZLIB}")]
    run(*PYTHON_FLAGS, "-DPy_BUILD_CORE_BUILTIN", *includes, "-c", f"{source}/Modules/zlibmodule.c", "-o", "objects/zlibmodule.o")
    run(*PYTHON_FLAGS, "-DPy_BUILD_CORE", *includes, "-c", "objects/config.c", "-o", "objects/config.o")
    archives = [path.relative_to(work).as_posix() for pattern in ("_hacl/*.a", "expat/*.a")
                for path in sorted((work / "python-build/Modules").glob(pattern))]
    run(*LINK_FLAGS, "-o", sandbox.ZLIB_WASM, "python-build/Programs/python.o", "objects/config.o", "objects/zlibmodule.o",
        *(f"objects/z_{name}.o" for name in ZLIB_SOURCES), "python-build/libpython3.15.a", *archives, *LIBRARIES)
    return work / sandbox.ZLIB_WASM


def install(built: Path) -> None:
    """Next to the original, whose lib/ both use."""
    found = sha256(built)
    print(f"SHA-256: {found}")
    if found != sandbox.ZLIB_WASM_SHA256:
        raise SystemExit("Khác hash đã ghim ở sandbox.ZLIB_WASM_SHA256 nên không đưa vào app.")
    folder = sandbox.ensure_runtime()
    for cached in folder.glob(f"{Path(sandbox.ZLIB_WASM).stem}-wasmtime-*.cwasm"):
        cached.unlink()
    staged = folder / (sandbox.ZLIB_WASM + ".part")
    shutil.copyfile(built, staged)
    os.replace(staged, folder / sandbox.ZLIB_WASM)
    print(f"Đã đặt vào {folder / sandbox.ZLIB_WASM}; bản gốc python.wasm giữ nguyên. Khởi động lại app để dùng.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Dựng Python WebAssembly có zlib cho sandbox của skill.")
    parser.add_argument("--work", type=Path, help="thư mục giữ tệp tải về và tệp dựng (mặc định: thư mục tạm, xóa khi xong)")
    options = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("Script này dùng wasi-sdk cho Windows x64.")
    if sandbox.VERSION != PYTHON:
        raise SystemExit(f"sandbox.VERSION là {sandbox.VERSION}, các gói ghim ở đây là {PYTHON}: cập nhật chúng trước.")
    if options.work:
        options.work.mkdir(parents=True, exist_ok=True)
    work = options.work.resolve() if options.work else Path(tempfile.mkdtemp(prefix="sandbox-python-"))
    try:
        download(work)
        unpack(work)
        install(build(work))
    finally:
        if not options.work:
            shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
