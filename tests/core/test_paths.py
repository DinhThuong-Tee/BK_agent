"""The three folders every path starts from (app/core/paths.py; bước 8a of docs/packaging_plan.md): the repo keeps
everything where it was, the packaged app keeps the user's files out of the program."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.core import paths
from mcp_servers.core import config

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def packaged(tmp_path):
    """A program folder as the installer leaves it: ``release.json`` beside the code, its own regulations."""
    program = tmp_path / "Programs" / "BK-Agent"
    (program / "corpus").mkdir(parents=True)
    (program / "release.json").write_text(json.dumps({"version": "1.0.0", "corpus": "2026.12.29"}), encoding="utf-8")
    return program


def test_the_repo_keeps_everything_where_it_was():
    assert paths.PROGRAM == REPO and paths.PACKAGED is False
    assert paths.find_home(REPO, {}) == paths.find_corpus(REPO, REPO) == REPO


def test_the_packaged_app_keeps_the_users_files_out_of_the_program(packaged, tmp_path):
    assert paths.is_packaged(packaged)
    assert paths.find_home(packaged, {"LOCALAPPDATA": str(tmp_path / "Local")}) == tmp_path / "Local" / "BK-Agent"
    assert paths.find_home(packaged, {}) == Path.home() / "AppData" / "Local" / "BK-Agent"


def test_the_variable_moves_the_home_folder(packaged, tmp_path):
    env = {"BK_AGENT_HOME": f" {tmp_path / 'thử'} ", "LOCALAPPDATA": str(tmp_path / "Local")}
    assert paths.find_home(REPO, env) == paths.find_home(packaged, env) == (tmp_path / "thử").resolve()
    assert paths.find_home(REPO, {"BK_AGENT_HOME": "  "}) == REPO


@pytest.mark.parametrize("downloaded, expected", [
    ([], "program"),
    (["2026.9.30"], "program"),  # by number: as text "2026.9" would come after "2026.12"
    (["2026.9.30", "2027.1.15"], "2027.1.15"),
    (["2026.12.29"], "program"),
    (["2027.2.1.tmp", ".unpacking"], "program"),  # a download that is not finished
])
def test_the_packaged_app_reads_the_newest_regulations(packaged, tmp_path, downloaded, expected):
    home = tmp_path / "home"
    for name in downloaded:
        (home / "corpus" / name).mkdir(parents=True)
    assert paths.find_corpus(packaged, home) == (packaged / "corpus" if expected == "program" else home / "corpus" / expected)


def test_an_unreadable_release_file_still_means_packaged(packaged, tmp_path):
    (packaged / "release.json").write_text("{", encoding="utf-8")
    assert paths.is_packaged(packaged) and paths.find_corpus(packaged, tmp_path / "home") == packaged / "corpus"


def test_the_mcp_server_finds_the_same_home(packaged, tmp_path):
    """It does not import ``app``, so it has the rule a second time (mcp_servers/core/config.py)."""
    for program in (REPO, packaged):
        for env in ({}, {"BK_AGENT_HOME": str(tmp_path / "x")}, {"BK_AGENT_HOME": " "}, {"LOCALAPPDATA": str(tmp_path)}):
            assert config.find_home(program, env) == paths.find_home(program, env), (program, env)
    assert (config.PROGRAM, config.HOME) == (paths.PROGRAM, paths.HOME)


@pytest.mark.real_paths
def test_the_app_and_the_mcp_server_share_the_same_files():
    from app.core.mcp import server_link

    ours = config.Config()
    assert (server_link.SERVERS, server_link.SWITCHES, server_link.TOOLS_DIR) == (
        ours.servers_file, ours.switches_file, ours.tools_dir)


def test_the_packaged_app_reads_no_env_file_and_has_graphrag_off(packaged, tmp_path):
    """Its own copy of the two modules, in a fresh interpreter: the constants are set when they are imported."""
    for name in ("app/__init__.py", "app/core/__init__.py", "app/core/paths.py", "app/core/settings.py"):
        (packaged / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / name, packaged / name)
    (packaged / ".env").write_text("GRAPHRAG_ENABLED=true\nDEEPSEEK_MODEL=from-env-file\n", encoding="utf-8")
    code = ("import json; from app.core.settings import settings as s;"
            "print(json.dumps([str(s.root), str(s.input_dir), str(s.embedding_index_path), str(s.embedding_model_dir),"
            " s.graph_enabled, s.deepseek_model]))")
    env = {name: value for name, value in os.environ.items()
           if name not in ("GRAPHRAG_ENABLED", "DEEPSEEK_MODEL", "BK_AGENT_HOME", "PYTHONPATH")}
    result = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=packaged, capture_output=True, text=True,
                            encoding="utf-8", env={**env, "LOCALAPPDATA": str(tmp_path / "Local")})
    assert result.returncode == 0, result.stderr
    root, regulations, index, model, graph, deepseek = json.loads(result.stdout)
    assert Path(root) == packaged and Path(regulations) == packaged / "corpus" / "input"
    assert Path(index) == packaged / "corpus" / ".cache" / "embeddings" / "regulations.npz"
    assert Path(model).is_relative_to(tmp_path / "Local" / "BK-Agent" / ".cache")
    assert graph is False and deepseek != "from-env-file"


def test_the_app_tells_the_mcp_server_where_the_users_files_are(monkeypatch):
    """``.env`` may name another folder after app.core.paths was read: the server gets the one the app really uses."""
    from types import SimpleNamespace

    from app.core.mcp import server_link

    started = {}

    def popen(command, **options):
        started.update(options, command=command)
        return SimpleNamespace(pid=1, poll=lambda: 0)

    monkeypatch.setenv("BK_AGENT_HOME", "C:/another")
    monkeypatch.setattr(server_link.subprocess, "Popen", popen)
    monkeypatch.setattr(server_link.address, "port_free", lambda port: True)
    monkeypatch.setattr(server_link.win_job, "tie", lambda process, name: None)
    monkeypatch.setattr(server_link, "_state", {**server_link._state, "process": None})
    assert server_link.start() is True
    assert started["env"]["BK_AGENT_HOME"] == str(paths.HOME) and started["cwd"] == str(paths.PROGRAM)
    assert started["env"]["MCP_APP_KEY"] == server_link.KEY
