"""Where the app and its MCP server listen (app/core/address.py; docs/packaging_plan.md, bước 8c)."""
from __future__ import annotations

import ast
import json
import re
import socket
from pathlib import Path

import pytest

from app.core import address
from app.core.mcp import remote_check
from app.core.oauth import handoff
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.student_requests import mail_providers
from mcp_servers.core import config as mcp_config

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def ports(monkeypatch, tmp_path):
    """A start of the packaged app on a data folder of its own: call it with the ports other programs hold."""
    monkeypatch.setattr(address, "PORTS_FILE", tmp_path / "data" / "ports.json")
    monkeypatch.setattr(address, "_ports", dict(address.USUAL))

    def start(*taken: int) -> tuple[int, int]:
        monkeypatch.setattr(address, "port_free", lambda port, host=address.HOST: port not in taken)
        address.choose(packaged=True)
        return address.app_port(), address.mcp_port()
    return start


def test_the_usual_ports_when_they_are_free(ports):
    assert ports() == (8000, 8001)
    assert address.app_url() == "http://127.0.0.1:8000" and address.mcp_url() == "http://127.0.0.1:8001"


def test_a_taken_port_is_replaced_and_the_new_one_kept(ports):
    app, mcp = ports(8000, 8001)
    assert len({app, mcp, 8000, 8001}) == 4 and min(app, mcp) >= 1024
    assert json.loads(address.PORTS_FILE.read_text(encoding="utf-8")) == {"app": app, "mcp": mcp}
    assert ports() == (app, mcp)  # the usual ones are free again: the window's own storage is filed under the old address
    again, _ = ports(app)
    assert again == 8000  # the port of last time is taken now: the usual one before a new one


def test_the_two_ports_never_meet(ports):
    address.PORTS_FILE.parent.mkdir(parents=True)
    address.PORTS_FILE.write_text(json.dumps({"app": 8001, "mcp": 8001}), encoding="utf-8")
    app, mcp = ports()
    assert app == 8001 and mcp != 8001


@pytest.mark.parametrize("text", ["", "[]", "{", '{"app": "8000", "mcp": true}', '{"app": 80, "mcp": 70000}'])
def test_a_broken_file_counts_as_no_file(ports, text):
    address.PORTS_FILE.parent.mkdir(parents=True)
    address.PORTS_FILE.write_text(text, encoding="utf-8")
    assert ports() == (8000, 8001)


def test_from_the_repo_the_ports_are_fixed(ports):
    app, _ = ports(8000)
    assert app != 8000
    address.choose(packaged=False)
    assert (address.app_port(), address.mcp_port()) == (8000, 8001)


def test_a_port_in_use_is_noticed():
    with socket.socket() as taken:
        taken.bind((address.HOST, 0))
        taken.listen()
        port = taken.getsockname()[1]
        assert address.port_free(port) is False
    assert address.port_free(port) is True


def test_everything_follows_the_chosen_ports(ports):
    app, mcp = ports(8000, 8001)
    base = f"http://127.0.0.1:{app}"
    assert google_calendar.redirect_uri() == f"{base}/v1/google/callback"
    assert mail_providers.PROVIDERS["gmail"].redirect_uri == f"{base}/v1/student-requests/mail/gmail/callback"
    assert handoff.browser_url("/x") == f"{base}/x"
    for port in (80, app, mcp):  # an MCP server outside the app may not point back at it
        assert remote_check.address_refusal("http", "127.0.0.1", port) == remote_check.OWN
        assert remote_check.address_refusal("http", "localhost", port) == remote_check.OWN
    assert remote_check.address_refusal("http", "127.0.0.1", 8000) is None  # another program's now


def test_the_mcp_server_gets_the_same_ports(ports, tmp_path):
    """From the app that starts it, in the environment; started by another program (stdio), from the file the app keeps."""
    app, mcp = ports(8000, 8001)
    program = tmp_path / "program"
    program.mkdir()
    assert mcp_config.find_ports(program, tmp_path, address.environment()) == (app, mcp)
    assert mcp_config.find_ports(program, tmp_path, {}) == (8000, 8001)  # from the repo: fixed, whatever a file says
    (program / "release.json").write_text("{}", encoding="utf-8")
    assert mcp_config.find_ports(program, tmp_path, {}) == (app, mcp)
    address.PORTS_FILE.write_text("{", encoding="utf-8")
    assert mcp_config.find_ports(program, tmp_path, {}) == (8000, 8001)


def _docstrings(tree: ast.AST) -> set[int]:
    return {id(node.body[0].value) for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}


def test_no_other_module_writes_the_ports_down():
    """An address in the code is wrong as soon as the packaged app takes another port."""
    keepers = {ROOT / "app" / "core" / "address.py", ROOT / "mcp_servers" / "core" / "config.py"}
    port_text = re.compile(r"(?:127\.0\.0\.1|localhost|::1\]):80(?:00|01)\b|cổng 800[01]\b", re.IGNORECASE)
    found = []
    files = [path for folder in ("app", "mcp_servers", "desktop") for path in (ROOT / folder).rglob("*.py")
             if not {"tests", "__pycache__"} & set(path.relative_to(ROOT).parts)]
    for path in {*files, ROOT / "bk_agent.py", ROOT / "run_local.py"} - keepers:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        prose = _docstrings(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and id(node) not in prose:
                if node.value == 8001 or isinstance(node.value, str) and port_text.search(node.value):
                    found.append(f"{path.relative_to(ROOT).as_posix()}:{node.lineno}")
            elif isinstance(node, ast.keyword) and "port" in (node.arg or "") and getattr(node.value, "value", None) == 8000:
                found.append(f"{path.relative_to(ROOT).as_posix()}:{node.value.lineno}")
    for path in (ROOT / "web" / "src").rglob("*.ts*"):
        if ".test." not in path.name:
            found += [f"{path.relative_to(ROOT).as_posix()}:{number}" for number, line
                      in enumerate(path.read_text(encoding="utf-8").splitlines(), 1) if port_text.search(line)]
    assert not found, "lấy địa chỉ từ app/core/address.py: " + ", ".join(sorted(found))
