"""A new version that does not open offers the one before (app/core/updates/opening.py)."""
import json
import subprocess
import sys

import pytest

from app.core import paths
from app.core.updates import opening, setup_program


@pytest.fixture
def ran(home, monkeypatch):
    """The installers that were run; the one of 0.9.0 is there."""
    calls = []
    monkeypatch.setattr(setup_program, "run", lambda version, *switches: calls.append((version, *switches)))
    setup_program.FOLDER.mkdir()
    setup_program.file_of("0.9.0").write_bytes(b"MZ")
    return calls


def before(version="0.9.0", **more):
    opening.FILE.write_text(json.dumps({"version": version, "before": None, "failed": 0, **more}), encoding="utf-8")


def fail(times, ask=lambda text: False):
    return [opening.begin(ask) for _ in range(times)]


def test_after_two_failures_the_version_before_is_offered_and_put_back(ran):
    before()
    asked = []
    assert fail(2, ask=asked.append) == [False, False] and not asked
    assert opening.begin(lambda text: asked.append(text) or True)
    assert "1.0.0 không mở được 2 lần liền" in asked[0] and "quay lại bản 0.9.0" in asked[0]
    assert ran == [("0.9.0", "/SILENT", "/OPEN=1")]
    assert opening.read()["refused"] == "1.0.0"  # so service.py does not offer it again


def test_a_start_that_worked_ends_the_count(ran):
    before()
    fail(2)
    opening.opened()
    assert opening.read()["failed"] == 0
    assert fail(2, ask=pytest.fail) == [False, False]


def test_no_offer_without_an_installer_an_older_version_or_a_yes(ran):
    before("1.1.0")  # installed over a newer one by hand
    assert fail(3, ask=pytest.fail) == [False] * 3
    before()
    fail(2)
    assert opening.begin(lambda text: False) is False and ran == []
    setup_program.file_of("0.9.0").unlink()
    assert fail(1, ask=pytest.fail) == [False]


def test_the_first_version_on_a_computer_has_nothing_before_it(ran):
    assert fail(4, ask=pytest.fail) == [False] * 4


def test_an_installer_that_windows_refuses_lets_this_version_try_again(ran, monkeypatch):
    before()
    fail(2)

    def refused(version, *switches):
        raise PermissionError(5, "Access is denied")
    monkeypatch.setattr(setup_program, "run", refused)
    assert opening.begin(lambda text: True) is False
    assert opening.read()["version"] == "1.0.0" and opening.read().get("refused") is None


def test_the_window_that_says_the_app_did_not_start_can_go_back(ran, monkeypatch):
    before("1.0.0", before="0.9.0", failed=1)
    assert opening.version_before() == "0.9.0"
    assert opening.go_back() and ran == [("0.9.0", "/SILENT", "/OPEN=1")]
    assert opening.read()["refused"] == "1.0.0" and opening.read()["version"] == "0.9.0"
    before("1.0.0", before="1.1.0")  # nothing older
    assert opening.version_before() is None and not opening.go_back() and len(ran) == 1
    before("1.0.0", before="0.9.0")
    monkeypatch.setattr(paths, "PACKAGED", False)  # from the repo there is no installer to run
    assert opening.version_before() is None and not opening.go_back() and len(ran) == 1


def test_only_the_process_that_counted_ends_the_count(ran, monkeypatch):
    """A second start while the first one hangs: it finds the app open and ends at once."""
    before()
    fail(1)
    monkeypatch.setattr(opening, "_trying", False)
    opening.opened()
    assert opening.read()["failed"] == 1


def test_from_the_repo_nothing_is_counted(home, monkeypatch):
    monkeypatch.setattr(paths, "PACKAGED", False)
    assert opening.begin(pytest.fail) is False
    opening.opened()
    assert not opening.FILE.exists()


def test_a_file_that_cannot_be_read_or_written_does_not_stop_the_app(home):
    opening.FILE.write_text("[1, 2", encoding="utf-8")
    assert opening.begin(pytest.fail) is False
    opening.FILE.unlink()
    opening.FILE.mkdir()
    assert opening.begin(pytest.fail) is False


def test_it_needs_nothing_of_the_app_but_the_paths_and_the_rename():
    """bk_agent.py asks it first, when anything else may be what is broken."""
    code = ("import sys; before = set(sys.modules); import app.core.updates.opening; import desktop.single_instance; "
            "print(*sorted(name for name in set(sys.modules) - before if name.split('.')[0] not in sys.stdlib_module_names))")
    done = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=paths.PROGRAM, capture_output=True, text=True, check=True)
    assert done.stdout.split() == ["app", "app.core", "app.core.files", "app.core.paths", "app.core.updates", "app.core.updates.opening",
                                   "app.core.updates.setup_program", "desktop", "desktop.single_instance"]
