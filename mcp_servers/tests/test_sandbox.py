"""Path arguments stay inside the allowed folders: no ``..``, no symlink out."""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.core.sandbox import resolve


@pytest.fixture
def root(tmp_path):
    folder = tmp_path / "data"
    (folder / "sub").mkdir(parents=True)
    (folder / "sub" / "a.txt").write_text("x", encoding="utf-8")
    return folder


def test_inside_paths(root) -> None:
    assert resolve("sub/a.txt", [root]) == (root / "sub" / "a.txt").resolve()
    assert resolve(str(root / "sub" / "a.txt"), [root]) == (root / "sub" / "a.txt").resolve()


@pytest.mark.parametrize("path, code", [
    ("../secret.txt", ErrorCode.PERMISSION_DENIED),
    ("sub/../../secret.txt", ErrorCode.PERMISSION_DENIED),
    ("", ErrorCode.INVALID_INPUT),
    ("a\x00b", ErrorCode.INVALID_INPUT),
    (5, ErrorCode.INVALID_INPUT),
])
def test_refused_paths(root, path, code) -> None:
    with pytest.raises(ToolError) as raised:
        resolve(path, [root])
    assert raised.value.code is code


def test_absolute_path_outside(root, tmp_path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("x", encoding="utf-8")
    with pytest.raises(ToolError) as raised:
        resolve(str(outside), [root])
    assert raised.value.code is ErrorCode.PERMISSION_DENIED


def test_symlink_out_is_refused(root, tmp_path) -> None:
    target = tmp_path / "outside"
    target.mkdir()
    try:
        os.symlink(target, root / "link", target_is_directory=True)
    except (OSError, NotImplementedError):
        if sys.platform != "win32":
            raise
        # Windows without developer mode: a directory junction needs no privilege and escapes the same way.
        subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "link"), str(target)], check=True, capture_output=True)
    with pytest.raises(ToolError) as raised:
        resolve("link/x.txt", [root])
    assert raised.value.code is ErrorCode.PERMISSION_DENIED
