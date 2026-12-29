"""The student's MCP servers and switches that sat in the repo's mcp_servers/ move to their own folder when the app opens
(app/core/mcp/old_places.py; bước 8a of docs/packaging_plan.md)."""
from pathlib import Path

import pytest

from app.core.mcp import catalog, old_places, server_link

SERVERS = ("# Các MCP server con\r\n"
           "academic:\r\n  title: Điểm\r\n  description: Đọc điểm\r\n    của bạn.\r\n  external: false\r\n"
           "timetable:\r\n  title: Thời khóa biểu\r\n  description: Tra lớp.\r\n  external: true\r\n"
           "system:\r\n  title: Lõi\r\n  description: 'ping: luôn gọi được'\r\n  external: false\r\n")


@pytest.fixture
def old(monkeypatch):
    """The repo's folder as the app left it before: a server the student added, a switch they turned on, and the app's
    own folders, which are not theirs."""
    root = old_places.OLD_ROOT  # the test's own (tests/conftest.py)
    (root / "exchange_rates").mkdir(parents=True)
    (root / "exchange_rates" / "server.yaml").write_text("title: Tỉ giá\nurl: https://rates.example/mcp\noffer: [convert]\n",
                                                         encoding="utf-8")
    (root / "exchange_rates" / "remote_tools.yaml").write_text(
        "tools:\n- {name: convert, description: Đổi tiền, inputSchema: {type: object}}\n", encoding="utf-8")
    (root / "tools" / "system" / "ping").mkdir(parents=True)
    (root / "core").mkdir()
    (root / "servers.yaml").write_bytes(SERVERS.encode("utf-8"))
    monkeypatch.setattr(server_link, "SERVERS", root / "servers.yaml")
    return root


def test_a_server_and_a_switch_move_once_and_nothing_else_changes(old):
    old_places.move()
    [server] = catalog.list_servers()
    assert server["name"] == "exchange_rates" and server["remote_url"] == "https://rates.example/mcp"
    assert server["offer"] == ["convert"] and [tool["name"] for tool in server["remote_tools"]] == ["convert"]
    assert server["folder"] == "user_mcp/exchange_rates/"
    assert server_link.switches() == {"timetable": True}
    # The app's own folder keeps its folders and every line that is not a switch, with its line ends.
    assert sorted(path.name for path in old.iterdir()) == ["core", "servers.yaml", "tools"]
    left = [line for line in SERVERS.splitlines(keepends=True) if not line.startswith("  external:")]
    assert (old / "servers.yaml").read_bytes().decode("utf-8") == "".join(left)

    server_link.set_switch("timetable", False)
    before = (old / "servers.yaml").stat().st_mtime_ns
    old_places.move()  # the next start: nothing is left to move, and what the student chose since stays
    assert server_link.switch_on("timetable") is False and (old / "servers.yaml").stat().st_mtime_ns == before


def test_what_the_student_already_has_in_the_new_place_wins(old):
    server_link.set_switch("timetable", False)
    (catalog.MCP_ROOT / "exchange_rates").mkdir(parents=True)
    (catalog.MCP_ROOT / "exchange_rates" / "server.yaml").write_text("title: Của tôi\n", encoding="utf-8")
    old_places.move()
    assert server_link.switch_on("timetable") is False
    assert catalog.get_server("exchange_rates")["title"] == "Của tôi"
    assert (old / "exchange_rates" / "server.yaml").is_file()  # nothing is thrown away


def test_a_server_that_cannot_be_moved_stays_for_the_next_start(old, monkeypatch, caplog):
    def locked(self, target):
        raise PermissionError("in use")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", locked)
        old_places.move()  # the app still opens
    assert "could not be moved" in caplog.text and (old / "exchange_rates" / "server.yaml").is_file()
    assert server_link.switch_on("timetable") is True
    old_places.move()
    assert [server["name"] for server in catalog.list_servers()] == ["exchange_rates"]


def test_a_trial_on_another_folder_takes_nothing(old, tmp_path, monkeypatch):
    monkeypatch.setattr(old_places, "HOME", tmp_path / "trial")
    old_places.move()
    assert (old / "exchange_rates" / "server.yaml").is_file() and (old / "servers.yaml").read_bytes() == SERVERS.encode("utf-8")
    assert catalog.list_servers() == [] and server_link.switches() == {}


def test_nothing_to_move_is_not_an_error(monkeypatch, caplog):
    assert not old_places.OLD_ROOT.exists()  # the packaged app, or a repo already moved
    old_places.move()
    assert caplog.text == "" and server_link.switches() == {}
