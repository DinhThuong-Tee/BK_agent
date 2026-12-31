"""Keep the pytest suite off the owner's real data and paid models.

pytest imports this file before any test module, so the variable below is set before app.core.settings
loads .env (load_dotenv never overrides a variable that is already set). Without it, a .env that points
CHAT_DATABASE_URL at the real PostgreSQL chat store makes tests write there, or fail when it is down.

Every test also gets its own SQLite files for the chat store, the private graph, the local calendar
and the skill registry, and its own student-mail duplicate-guard file. The user-skill folder is an empty
temporary folder too, so the owner's installed skills are never listed and the user-skill selector
returns before calling the intent model: no test pays for a model call by accident. Token, client and
recipient files of Google Calendar and student mail point into the test's own folder,
so a test can neither read nor delete the owner's real sessions.
Tests that patch these paths themselves still win: their patch is applied on top of this one.

Sockets may only connect to loopback (asyncio on Windows needs a loopback socket pair): any other
connection raises, so a test that forgets a mock fails instead of calling a paid or real service.
"""
import os
import socket
from dataclasses import replace

os.environ["CHAT_DATABASE_URL"] = ""
# The local Langfuse listens on loopback, which the socket guard below allows: tests never send it traces
# (tests/core/test_tracing.py turns tracing on with its own in-memory exporter).
os.environ["LANGFUSE_ENABLED"] = "false"
# Tests run on the agent main path, like the app (docs/lich_su/legacy_chain_removal_plan.md R3).
# The memory's background work (compaction, review: docs/memory.md) calls a model after a turn; tests run it
# themselves, synchronously, with a fake model.
os.environ["MEMORY_BACKGROUND"] = "false"
# The agent finding MCP servers changes the prompt (the golden is the measured one) and asks a public registry; its own
# tests turn it on with a fake one (tests/agent/test_mcp_discovery.py).
os.environ["MCP_DISCOVERY"] = "false"
os.environ["SCHOOL_UPDATES_AUTO"] = "false"  # no daily fetch of the school's websites

import pytest

_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex


def _check_address(sock, address):
    if sock.family not in (socket.AF_INET, socket.AF_INET6):
        return
    host = str(address[0]) if isinstance(address, tuple) else str(address)
    if host == "localhost" or host == "::1" or host.startswith("127."):
        return
    raise RuntimeError(f"tests must not open network connections (tried {host}); mock the client instead")


def _guarded_connect(self, address):
    _check_address(self, address)
    return _real_connect(self, address)


def _guarded_connect_ex(self, address):
    _check_address(self, address)
    return _real_connect_ex(self, address)


socket.socket.connect = _guarded_connect
socket.socket.connect_ex = _guarded_connect_ex


@pytest.fixture(scope="session")
def _session_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("isolated")


class _LazyMcpServer:
    """The MCP server mcp_servers in this process (mcp_servers/core/in_process.py), built at the first call of a run:
    the agent loop's tools named mcp__<sub-server>__<tool> reach it through app/core/mcp/server_link.py, never the
    real 127.0.0.1:8001 nor the owner's app on 8000. It reads the sub-servers' switches from the test's own file
    (``server_link.SWITCHES``), as the app does, so a switch a test turns on counts on both sides."""

    def __init__(self, results_dir):
        self._results_dir, self._client = results_dir, None

    def _built(self):
        if self._client is None:
            from app.core.mcp import server_link
            from app.main import app
            from mcp_servers.core import in_process

            self._client = in_process.client(app, self._results_dir, server_link.KEY)
        from app.core.mcp import server_link

        executor = self._client.app.state.executor
        executor.config = replace(executor.config, switches_file=server_link.SWITCHES)
        return self._client

    def post(self, *args, **kwargs):
        kwargs.pop("timeout", None)  # a TestClient has no per-request timeout
        return self._built().post(*args, **kwargs)

    def get(self, *args, **kwargs):  # /readyz, for the MCP page's state of the server
        kwargs.pop("timeout", None)
        return self._built().get(*args, **kwargs)


@pytest.fixture(scope="session")
def _mcp_server(_session_dir):
    return _LazyMcpServer(_session_dir / "mcp-results")


def pytest_configure(config):
    config.addinivalue_line("markers", "real_paths: check the default data paths, so do not redirect them")


def _no_image_cleanup(now=None):
    """Stands in for image_cleanup.run_due in tests (one function, so the worker's job list does not grow)."""
    return 0


def _no_retention(now=None):
    """Stands in for retention.run_due in tests, like _no_image_cleanup."""
    return None


@pytest.fixture(autouse=True)
def _isolate_local_data(request, _session_dir, _mcp_server, tmp_path, monkeypatch):
    if request.node.get_closest_marker("real_paths"):
        return  # the test only reads the default paths; it opens nothing
    from app import chat_store
    from app.skill_runtime.connections import google_calendar
    from app.skill_runtime.custom_skills import skills
    from app.skill_runtime.personal_calendar import calendar_store
    from app.skill_runtime.student_requests import mail_providers, mail_send
    from mcp_servers.services.study_profile import private_graph

    # A subfolder, so tests that build their own tmp_path / "data" do not collide with it.
    base = tmp_path / "isolated-root"
    data = base / "data"
    data.mkdir(parents=True)
    skill_root = base / "user_skills"
    skill_root.mkdir()
    monkeypatch.setattr(skills, "SKILL_ROOT", skill_root)
    # Approving a skill asks the model about its words: it says yes here. tests/skill_system/test_skill_model_check.py
    # tests the question and the refusals.
    from app.skill_runtime.custom_skills import model_check
    monkeypatch.setattr(model_check, "ask", lambda *words: model_check.OK)
    # The script sandbox's runtime: never fetched in tests (tests/skill_system/test_skill_scripts.py uses the installed one).
    from app.skill_runtime.custom_skills import sandbox
    monkeypatch.setattr(sandbox, "RUNTIME_ROOT", data / "python-wasi")
    monkeypatch.setattr(mail_providers, "HOME", base)  # token and client files live in HOME / "data"
    from app.core.models import router as model_router
    # The owner's model settings and keys stay out of tests: the router is off until a test turns it on.
    for name in ("SETTINGS_FILE", "KEYS_FILE"):
        monkeypatch.setattr(model_router, name, data / getattr(model_router, name).name)
    from app.core.models import client as routed_client
    monkeypatch.setattr(routed_client, "_clients", {})
    from app.core.persona import personalization
    monkeypatch.setattr(personalization, "SETTINGS_FILE", data / "personalization.json")
    from app.core.agent import prompt_builder
    monkeypatch.setattr(prompt_builder, "SOUL_FILE", data / "SOUL.md")  # the owner's own «Danh tính» stays out
    from app.core.memory import store as memory_store
    monkeypatch.setattr(memory_store, "MEMORY_DIR", data / "memories")
    # refresh_snapshot sets the turn's snapshot; outside chat_api.one_turn nothing resets it, so it would reach the
    # next test's prompt (a golden prompt included).
    memory_store.prompt_snapshot.set(None)
    from app.core.mcp import approvals as mcp_approvals, catalog as mcp_catalog, old_places
    monkeypatch.setattr(mcp_catalog, "MCP_ROOT", base / "user_mcp")  # the owner's own servers stay out
    monkeypatch.setattr(old_places, "OLD_ROOT", base / "mcp_servers")  # and are never moved by a test
    from app.core.mcp import server_link
    monkeypatch.setitem(server_link._state, "client", _mcp_server)  # mcp_servers in this process
    # The «Cho agent ngoài gọi» switches: the test's own file, so every sub-server starts off whatever the owner turned
    # on, and the MCP page's switch in a test never turns a real one on.
    monkeypatch.setattr(server_link, "SWITCHES", data / "mcp-switches.json")
    # No background search ahead of the agent's first decision (goal 3b): it would load the real corpus and run on
    # after the test's patches are gone. tests/agent/test_agent_prefetch.py turns it on.
    from app.core.agent import tools as agent_tools
    monkeypatch.setattr(agent_tools, "prefetch", lambda text: None)
    mcp_approvals.clear()  # the owner's USER.md / MEMORY.md stay out
    # Tests run as MODEL_SOURCE=env (the developer's .env endpoints, patched per test): the router is off unless a
    # test turns it on. Ollama answers "ready" without touching the real one on 127.0.0.1:11434.
    monkeypatch.setattr(model_router, "dev_env_mode", lambda: True)
    monkeypatch.setattr(model_router, "ollama_state",
                        lambda refresh=False: {"state": "ready", "models": ["qwen2.5:7b"], "suggested_model": "qwen2.5:7b",
                                               "has_suggested_model": True})
    monkeypatch.setattr(google_calendar, "CLIENT_FILE", data / "google-calendar-client.json")
    monkeypatch.setattr(google_calendar, "TOKEN_FILE", data / "google-calendar-token.bin")
    monkeypatch.setattr(chat_store, "DB_PATH", tmp_path / "chat.sqlite3")
    monkeypatch.setattr(mail_send, "SENT_FILE", tmp_path / "student-mail-sent.json")
    monkeypatch.setattr(private_graph, "DB_PATH", tmp_path / "private_graph.sqlite3")
    # The owner's data/tkb files and the mark of the last one compared (timetable_lookup/task_compare.py) stay out.
    from mcp_servers.services.academic_registration import timetable
    from app.skill_runtime.timetable_lookup import task_compare
    monkeypatch.setattr(timetable, "FOLDER", data / "tkb")
    monkeypatch.setattr(task_compare, "SEEN_FILE", data / "timetable-compare-seen.json")
    monkeypatch.setattr(calendar_store, "DB_PATH", tmp_path / "telegram-calendar.sqlite3")
    # The documents the owner added («Văn bản mới») would join every search of a test.
    from app.skill_runtime.student_qa.school_updates import store as own_documents
    monkeypatch.setattr(own_documents, "FOLDER", data / "user_corpus")
    # The files of the computer are off, whatever the owner chose; switched on, a search starts nowhere unless a test says
    # where, and no file goes into the real Recycle Bin. A temp folder sits in AppData, which is closed:
    # tests/files/test_places.py checks the real rules.
    from app.core import file_changes, file_copies, recycle_bin
    from mcp_servers.services.computer_files import places
    monkeypatch.setattr(places, "SETTING", data / "computer-files.json")
    monkeypatch.setattr(places, "OLD_SETTING", data / "work-folder.json")
    monkeypatch.setattr(places, "closed", lambda: [])
    monkeypatch.setattr(places, "users", lambda: None)
    monkeypatch.setattr(places, "starts", lambda: [])
    monkeypatch.setattr(file_copies, "KEPT", data / "file-copies")
    monkeypatch.setattr(file_changes, "KEPT", data / "file-changes")
    monkeypatch.setattr(recycle_bin, "recycle", lambda path: False)  # then the file is just removed
    # Route images go to a temporary folder, and the app's start does not clean any folder: its thread could outlive
    # these patches. tests/wayfinding/test_image_cleanup.py runs the cleanup itself.
    from mcp_servers.services.wayfinding import render
    from app.skill_runtime.wayfinding import image_cleanup
    monkeypatch.setattr(render, "OUT", data / "wayfinding" / "out")
    monkeypatch.setattr(image_cleanup, "run_due", _no_image_cleanup)
    # Nor the rest of data/ and logs/ (app/core/retention.py): tests/core/test_retention.py runs it on a temp folder.
    from app.core import retention
    monkeypatch.setattr(retention, "run_due", _no_retention)
    monkeypatch.setattr(retention, "DATA_DIR", data)
    monkeypatch.setattr(retention, "LOG_DIR", base / "logs")
    monkeypatch.setattr(skills, "DB_PATH", tmp_path / "skills.sqlite3")
    # The audit log handler stays open for the whole run, so it lives in a directory that outlives each test.
    monkeypatch.setattr(skills, "LOG_PATH", _session_dir / "skills.log")
