"""The libraries a skill's script may use besides the standard library: PyYAML, beautifulsoup4, openpyxl and pypdf (owner, 2026-12-28).

Each file is pinned by version, URL and SHA-256. It is fetched from PyPI once, the first time a script that imports it is
allowed to run, checked before it is read, and only the ``.py`` files of its package are kept, in one folder under
``data/python-wasi/`` that the sandbox shows read-only at ``/site`` (the packaged app brings that folder). There is no pip here and a script installs nothing.
Only pure-Python packages work: the sandbox loads no compiled extension. A new one needs the owner's approval.
"""
from __future__ import annotations

import ast
import hashlib
import io
import shutil
import tarfile
import tempfile
import threading
import warnings
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.core.files import put_in_place
from app.skill_runtime.custom_skills import sandbox


@dataclass(frozen=True)
class Library:
    name: str
    version: str
    module: str  # what a script imports: a package folder or one .py file
    url: str
    sha256: str
    inside: str = ""  # the folder of the archive that holds the module
    zlib: bool = False  # offered only with the Python that has zlib (sandbox.has_zlib)


PINNED = (
    Library("PyYAML", "6.0.5", "yaml",
            "https://files.pythonhosted.org/packages/e8/84/61687654a726c5a28b92f74c70745ee9bf769167e0222135399fe183abbe/pyyaml-6.0.5.tar.gz",
            "0a4ff1cc504d5eb9d6b29df2b701379809d9a98a6d30c09a0ae135feb9b3b5f4", "pyyaml-6.0.5/lib/"),
    Library("beautifulsoup4", "4.15.0", "bs4",
            "https://files.pythonhosted.org/packages/88/c6/92fcd42f1ba33e1184263f25bfabf3d27c383410470f169e4b8163bf9c17/beautifulsoup4-4.15.0-py3-none-any.whl",
            "d6f88de62e1d4e38ecb1077eb9724cd0eff29d2a08ca16a401e9b9e93f117cf9"),
    # What beautifulsoup4 requires.
    Library("soupsieve", "4.1.6", "soupsieve",
            "https://files.pythonhosted.org/packages/68/61/738a07f9d9db838bb0b81d3c99f3e0c812cbff141863174fcd6d5dea5517/soupsieve-4.1.6-py3-none-any.whl",
            "85558f511c7d71e6695637939f3ff5997d54100abeca44df0d02903fe9368808"),
    Library("typing_extensions", "4.16.0", "typing_extensions",
            "https://files.pythonhosted.org/packages/49/d3/b8441a820a491ddfc024b0b0cf0393375b75ea13866d9c66727e54c2fc80/typing_extensions-4.16.0-py3-none-any.whl",
            "481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8"),
    Library("openpyxl", "3.1.5", "openpyxl",
            "https://files.pythonhosted.org/packages/c0/da/977ded879c29cbd04de313843e76868e6e13408a94ed6b987245dc7c8506/openpyxl-3.1.5-py2.py3-none-any.whl",
            "5282c12b107bffeef825f4617dc029afaf41d0ea60823bbb665ef3079dc79de2", zlib=True),
    # What openpyxl requires.
    Library("et_xmlfile", "2.0.0", "et_xmlfile",
            "https://files.pythonhosted.org/packages/c1/8b/5fe2cc11fee489817272089c4203e679c63b570a5aaeb18d852ae3cbba6a/et_xmlfile-2.0.0-py3-none-any.whl",
            "7a91720bc756843502c3b7504c77b8fe44217c85c537d85037f0f536151b2caa", zlib=True),
    # Requires nothing on this Python (typing_extensions only before 3.11); without its extras it reads no encrypted file.
    Library("pypdf", "7.4.2", "pypdf",
            "https://files.pythonhosted.org/packages/22/9e/d1dfa9f3fe72390050fff365c34137aab93f9d46771046fdd33ba0281ada/pypdf-7.4.2-py3-none-any.whl",
            "50c057d2928b337757944aff50d9da4f72666381f9f94f3684f490f1380bd3f7", zlib=True),
)
_lock = threading.Lock()  # one fetch at a time


def pinned() -> tuple[Library, ...]:
    """Those the Python in use can run: going back to the original also goes back to the libraries it had."""
    return tuple(library for library in PINNED if sandbox.has_zlib() or not library.zlib)


def modules() -> frozenset[str]:
    return frozenset(library.module for library in pinned())


def folder() -> Path:
    """Named after the pins, so changing one makes a new folder instead of reusing the old files."""
    pins = hashlib.sha256("".join(library.sha256 for library in pinned()).encode()).hexdigest()
    name = f"site-{pins[:12]}"
    shipped = sandbox.SHIPPED / name
    return shipped if shipped.is_dir() else sandbox.RUNTIME_ROOT / name


def wanted(files: dict[str, bytes]) -> bool:
    """Whether a Python file of the run imports one of the libraries anywhere, also in a function or with a fallback."""
    offered = modules()
    for name, content in files.items():
        if not name.endswith(".py"):
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(content)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        for node in ast.walk(tree):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else []
            if any(name.split(".")[0] in offered for name in names):
                return True
    return False


def _download(library: Library) -> bytes:
    import requests
    try:
        response = requests.get(library.url, timeout=(10, 60))
        response.raise_for_status()
        return response.content
    except requests.RequestException as error:
        raise sandbox.RuntimeMissing(f"Chưa tải được thư viện {library.name} cho script ({type(error).__name__}).") from None


def _sources(library: Library, archive: bytes) -> dict[str, bytes]:
    """The module's .py files, by their path in the site folder; the archive is not read before its hash matches."""
    digest = hashlib.sha256(archive).hexdigest()
    if digest != library.sha256:
        raise sandbox.RuntimeMissing(f"Thư viện {library.name} tải về có SHA-256 {digest[:12]}…, không khớp bản đã ghim.")
    if library.url.endswith(".whl"):
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            members = {name: bundle.read(name) for name in bundle.namelist() if name.endswith(".py")}
    else:
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            members = {member.name: bundle.extractfile(member).read() for member in bundle.getmembers()
                       if member.isfile() and member.name.endswith(".py")}
    found = {}
    for name, content in members.items():
        path = name.removeprefix(library.inside)
        if name.startswith(library.inside) and ".." not in PurePosixPath(path).parts and (
                path == f"{library.module}.py" or path.startswith(f"{library.module}/")):
            found[path] = content
    if not found:
        raise sandbox.RuntimeMissing(f"Gói của thư viện {library.name} không có mã Python cần dùng.")
    return found


def ensure(files: dict[str, bytes]) -> Path | None:
    """The folder to show at /site for a run of ``files``, fetched when it is missing; None when no file needs it."""
    if not wanted(files):
        return None
    target = folder()
    with _lock:
        if target.is_dir():
            return target
        sandbox.RUNTIME_ROOT.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix="site-", dir=sandbox.RUNTIME_ROOT))
        try:
            for library in pinned():
                for name, content in _sources(library, _download(library)).items():
                    path = staging.joinpath(*PurePosixPath(name).parts)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(content)
            put_in_place(staging, target)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    return target
