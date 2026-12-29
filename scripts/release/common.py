"""What the release scripts share: the folders, pinned downloads and reading files out of a commit."""
from __future__ import annotations

import hashlib
import io
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # the scripts run as files, and import the app's own code
    sys.path.insert(0, str(ROOT))

WORK = ROOT / ".release"  # downloads and builds; not in git
CACHE = WORK / "cache"
# The owner's own files, never in the repo: the shared Google client, the words that must not leave this computer, the
# signing key (docs/release.md).
PRIVATE = Path.home() / ".bk-agent" / "release"


class Stop(SystemExit):
    """The build stops: what is wrong and what to do, in Vietnamese."""

    def __init__(self, why: str):
        super().__init__(f"\nDỪNG: {why}")


def say(text: str) -> None:
    print(text, flush=True)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch(url: str, digest: str, folder: Path = CACHE) -> Path:
    """The pinned file, downloaded once; never used when its hash is another one."""
    target = folder / url.rsplit("/", 1)[1]
    if not target.is_file():
        folder.mkdir(parents=True, exist_ok=True)
        say(f"  tải {target.name}")
        partial = target.with_name(target.name + ".part")
        with urllib.request.urlopen(url, timeout=60) as answer, partial.open("wb") as out:
            while chunk := answer.read(1 << 20):
                out.write(chunk)
        partial.replace(target)
    if sha256(target) != digest:
        raise Stop(f"{target} có SHA-256 khác bản đã ghim. Xóa tệp đó rồi chạy lại; vẫn khác thì đừng dùng.")
    return target


def git(*arguments: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *arguments], capture_output=True, check=True).stdout


def commit_to_build(paths: tuple[str, ...], dirty: bool) -> str:
    """The commit the files come from: HEAD, which must hold everything of ``paths``. With ``dirty`` the working tree as
    it is, kept in a commit of its own that no branch or stash names (new files only when ``git add`` knows them)."""
    head = git("rev-parse", "HEAD").decode().strip()
    changed = git("status", "--porcelain", "--untracked-files=all", "--", *paths).decode("utf-8").splitlines()
    if not changed:
        return head
    if not dirty:
        raise Stop("có thay đổi chưa commit trong phần được đóng gói; commit trước, hoặc thêm --dirty để dựng thử:\n  "
                   + "\n  ".join(changed[:10]))
    return git("stash", "create").decode().strip() or head


def take(commit: str, paths: tuple[str, ...], target: Path, wanted: Callable[[str], bool]) -> list[str]:
    """Write the files of ``commit`` under ``paths`` that ``wanted`` lets through into ``target``, byte for byte as git keeps
    them (no CRLF of this computer's checkout). Returns their names."""
    names = []
    archive = git("-c", "core.autocrlf=false", "archive", "--format=tar", commit, "--", *paths)
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        for member in bundle.getmembers():
            if not member.isfile() or not wanted(member.name):
                continue
            path = target / member.name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(bundle.extractfile(member).read())
            names.append(member.name)
    return names
