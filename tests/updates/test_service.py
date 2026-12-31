"""Looking for a new version, fetching it and running its installer (app/core/updates/service.py), against a file server on this
machine. The installer is never run: ``ran`` keeps its command line."""
import hashlib
import io
import json
import os
import sqlite3
import time
import zipfile
from collections import namedtuple

import pytest

from app.core import backup, download, paths
from app.core.updates import feed, opening, regulations, service, setup_program
from scripts.release import publish
from tests.file_host import Host
from tests.updates.test_feed import KEYS, MAIN, OTHER

SETUP = os.urandom(600_000)


def package(**files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as out:
        for name, content in (files or {"input": "kb.md", "data": "source_registry.json", "config": "school_calendar.yaml"}).items():
            out.writestr(f"{name}/{content}", content)
    return buffer.getvalue()


class Process:
    """The installer: ``code`` when it ends by itself."""

    def __init__(self, code=0):
        self.code = code

    def wait(self):
        return self.code


@pytest.fixture
def host(home, monkeypatch):
    server = Host({"setup.exe": SETUP, "corpus.zip": package()})
    monkeypatch.setattr(service, "SOURCE", {"url": server.url("latest.json"), "keys": KEYS})
    monkeypatch.setattr(download, "WAITS", (0.05,))
    monkeypatch.setattr(service, "ROOM", 1)
    yield server
    service._stop.set()
    server.close()


@pytest.fixture
def ran(monkeypatch):
    calls = []

    def run(version, *switches):
        calls.append((version, *switches))
        return Process(calls.code)
    calls = type("Calls", (list,), {"code": 0})()
    monkeypatch.setattr(setup_program, "run", run)
    return calls


def offer(host, key=MAIN, corpus=None, app="1.1.0", **more):
    def one(name, version, **fields):
        data = host.content[name]
        return feed.Offer(**{"version": version, "url": host.url(name), "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), **fields})
    host.content["latest.json"] = publish.sign(feed.Feed(app=one("setup.exe", app, notes="- Nhanh hơn", **more) if app else None,
                                                         corpus=one("corpus.zip", *corpus) if corpus else None), key)


def wait_for(done, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = service.state()
        if done(found):
            return found
        time.sleep(0.01)
    raise AssertionError(f"still {service.state()}")


def look():
    service.look()
    return wait_for(lambda now: now.phase == "idle")


def asked(host, name="setup.exe"):
    return [start for asked, start in host.asked if asked == name]


# --- looking and fetching -------------------------------------------------------------------------------------------

def test_a_new_version_is_fetched_and_said_to_be_ready(host):
    offer(host)
    found = look()
    assert found.ready and found.version == "1.1.0" and found.notes == "- Nhanh hơn" and not found.trouble
    assert found.done_mb == found.total_mb and found.checked_at
    assert setup_program.file_of("1.1.0").read_bytes() == SETUP
    look()
    assert len(asked(host)) == 1  # it is here already


@pytest.mark.parametrize("version", ["1.0.0", "0.9.0"])
def test_the_same_or_an_older_version_is_never_taken(host, version):
    offer(host, app=version)
    found = look()
    assert found.version is None and not found.ready and asked(host) == []


def test_a_version_the_student_went_back_from_waits_for_the_next_one(host):
    opening.FILE.write_text(json.dumps({"version": "1.0.0", "refused": "1.1.0"}), encoding="utf-8")
    offer(host)
    assert look().version is None
    offer(host, app="1.1.1")
    assert look().ready


def test_a_feed_signed_by_someone_else_changes_nothing(host):
    offer(host, key=OTHER)
    found = look()
    assert "không có chữ ký hợp lệ" in found.trouble and found.version is None and asked(host) == []


def test_a_file_changed_on_the_way_is_not_kept(host):
    offer(host)
    host.content["setup.exe"] = SETUP[:-1] + bytes([SETUP[-1] ^ 1])
    found = look()
    assert "sai nội dung" in found.trouble and not found.ready
    assert not setup_program.file_of("1.1.0").exists()


def test_a_file_of_another_size_is_said_at_once_not_waited_for(host):
    offer(host)
    host.content["setup.exe"] = SETUP[:-1]
    assert "không khớp" in look().trouble
    assert len(asked(host)) == 1


def test_without_a_network_it_is_said_and_tried_again_within_the_day(host, monkeypatch):
    offer(host)
    host.away = True
    assert "không kết nối được" in look().trouble
    now = time.time()
    assert not service.due(now + service.AGAIN - 5) and service.due(now + service.AGAIN + 5)
    host.away = False
    assert look().ready and not service.state().trouble


def test_a_cut_download_goes_on_also_after_the_app_was_closed(host, monkeypatch):
    offer(host)
    host.cuts = [10**9, 200_000]  # latest.json whole, then the installer
    monkeypatch.setattr(download, "WAITS", (30,))
    service.look()
    found = wait_for(lambda now: now.phase == "waiting")
    assert "app tự tải tiếp" in found.message and not found.ready
    service._stop.set()  # the app is closed here
    wait_for(lambda now: now.phase == "idle")
    assert service.due()  # at the next opening, although today's look was done
    assert look().ready
    assert asked(host) == [None, "bytes=200000-"]


def test_a_look_a_day_and_none_when_it_is_turned_off(host):
    offer(host)
    assert service.due()
    service.run_due()
    wait_for(lambda now: now.ready and now.phase == "idle")
    now = time.time()
    assert not service.due(now) and not service.due(now + service.EVERY - 60) and service.due(now + service.EVERY + 60)
    assert service.due(now - 3600)  # the clock was set back
    service.set_auto(False)
    assert not service.state().auto and not service.due(now + service.EVERY + 60)


def test_not_in_the_first_minute(host, monkeypatch):
    monkeypatch.setattr(service, "_started", time.monotonic())
    assert not service.due()


def test_turned_off_it_stops_fetching_and_the_button_still_works(host):
    offer(host)
    host.gate.clear()
    service.look()
    service.set_auto(False)
    host.gate.set()
    wait_for(lambda now: now.phase == "idle")
    assert not service.state().ready
    assert look().ready


def test_a_full_disk_is_told(host, monkeypatch):
    offer(host)
    monkeypatch.setattr(download.shutil, "disk_usage", lambda path: namedtuple("usage", "total used free")(10**9, 10**9, 100_000))
    assert "Ổ đĩa chỉ còn 0 MB" in look().trouble and asked(host) == []


def test_from_the_repo_there_are_no_updates(home, monkeypatch):
    monkeypatch.setattr(service, "SOURCE", {})
    service.look()
    service.run_due()
    service.on_startup()
    service.install_when_quitting()
    assert not service.due() and not service.state().here and not service.FILE.exists()


# --- regulations ------------------------------------------------------------------------------------------------------

def test_newer_regulations_wait_for_the_next_start(host, home):
    offer(host, app=None, corpus=("2027.02.01",))
    assert look().next_corpus == "2027.02.01"
    assert (home / "corpus" / "2027.02.01" / "input" / "kb.md").is_file()
    assert [path.name for path in setup_program.FOLDER.iterdir()] == []  # the ZIP is gone
    assert paths.find_corpus(paths.PROGRAM, home) == home / "corpus" / "2027.02.01"
    look()
    assert len(asked(host, "corpus.zip")) == 1


def test_older_regulations_or_ones_for_a_later_app_are_left(host, home):
    offer(host, app=None, corpus=("2026.12.28",))
    look()
    host.content["latest.json"] = publish.sign(feed.Feed(corpus=feed.Offer(
        version="2027.02.01", url=host.url("corpus.zip"), size=1, sha256="0" * 64, needs_app="1.0.1")), MAIN)
    assert look().next_corpus is None and asked(host, "corpus.zip") == []


def test_a_zip_that_is_no_package_changes_nothing(host, home):
    host.content["corpus.zip"] = package(input="kb.md")
    offer(host, app=None, corpus=("2027.02.01",))
    assert "tự thử lại" in look().trouble
    assert list((home / "corpus").iterdir()) == []


def test_old_regulations_go_when_newer_ones_are_in_use(home, monkeypatch):
    for name in ("2026.12.01", "2027.02.01", "2027.03.01", ".2027.03.02"):
        (home / "corpus" / name).mkdir(parents=True)
    monkeypatch.setattr(paths, "CORPUS_VERSION", "2027.02.01")
    regulations.clean()
    assert sorted(path.name for path in (home / "corpus").iterdir()) == ["2027.02.01", "2027.03.01"]


# --- installing -------------------------------------------------------------------------------------------------------

@pytest.fixture
def ready(host, home, ran):
    offer(host)
    with sqlite3.connect(home / "data" / "chat.sqlite3") as conn:
        conn.execute("CREATE TABLE notes (text)")
    conn.close()
    assert look().ready
    return host


def test_the_button_keeps_a_copy_and_runs_the_installer(ready, ran):
    ran.code = setup_program.NOT_SWAPPED
    service.install()
    found = wait_for(lambda now: now.phase == "idle")
    assert ran == [("1.1.0", "/SILENT", "/OPEN=1")]
    copy, = backup.copies()
    assert backup.look_into(copy).why == "trước khi lên bản 1.1.0"
    assert "Bản đang dùng vẫn nguyên" in found.trouble and found.ready  # it can be pressed again
    assert not service._read()["installing"]


def test_pressed_twice_it_installs_once(ready, ran, monkeypatch):
    monkeypatch.setattr(Process, "wait", lambda self: time.sleep(0.2) or 0)
    service.install()
    service.install()
    assert service.state().phase == "installing"
    service.look()
    wait_for(lambda now: now.phase == "idle")
    assert len(ran) == 1


def test_a_file_changed_on_the_disk_is_never_run(ready, ran):
    file = setup_program.file_of("1.1.0")
    file.write_bytes(SETUP[:-1] + bytes([SETUP[-1] ^ 1]))
    service.install()
    found = wait_for(lambda now: now.phase == "idle")
    assert ran == [] and "đã bị thay đổi" in found.trouble and not found.ready and not file.exists()


def test_nothing_to_install_is_said_at_once(host, ran):
    with pytest.raises(download.Failed, match="Chưa có bản mới"):
        service.install()
    assert ran == []


def test_no_room_or_an_installer_windows_refuses_is_told(ready, ran, monkeypatch):
    monkeypatch.setattr(service, "ROOM", 10**18)
    service.install()
    assert "Ổ đĩa chỉ còn" in wait_for(lambda now: now.phase == "idle").trouble
    monkeypatch.setattr(service, "ROOM", 1)

    def refused(version, *switches):
        raise OSError(4551, "An Application Control policy has blocked this file")
    monkeypatch.setattr(setup_program, "run", refused)
    service.install()
    assert "Chưa chạy được bộ cài" in wait_for(lambda now: now.phase == "idle").trouble


def test_quitting_installs_unseen_and_only_when_it_may(ready, ran):
    service.set_auto(False)
    service.install_when_quitting()
    assert ran == []
    service.set_auto(True)
    service.install_when_quitting()
    assert ran == [("1.1.0", "/VERYSILENT", "/IFCLOSED=1")]


def test_the_next_opening_says_when_an_installation_did_not_come_through(ready, ran, monkeypatch):
    service._save(installing={"to": "1.1.0", "by_hand": True})
    service.on_startup()
    assert "Lần cài bản 1.1.0 vừa rồi chưa xong" in service.state().trouble
    service._now["trouble"] = ""
    service._save(installing={"to": "1.1.0", "by_hand": False})  # when quitting: it is tried again the next time
    service.on_startup()
    assert service.state().trouble == ""
    service._save(installing={"to": "1.1.0", "by_hand": True})
    monkeypatch.setattr(paths, "APP_VERSION", "1.1.0")
    service.on_startup()
    assert service.state().trouble == "" and service.state().version is None


def test_only_the_installers_that_are_of_use_stay(ready):
    opening.FILE.write_text(json.dumps({"version": "1.0.0", "before": "0.9.0"}), encoding="utf-8")
    for version in ("0.8.0", "0.9.0", "1.0.0"):
        setup_program.file_of(version).write_bytes(b"MZ")
    (setup_program.FOLDER / "BK-Agent-Setup-0.7.0.exe.part").write_bytes(b"MZ")
    (setup_program.FOLDER / "ghi-chu.txt").write_text("x")
    service.on_startup()
    assert sorted(path.name for path in setup_program.FOLDER.iterdir()) == [
        "BK-Agent-Setup-0.9.0.exe", "BK-Agent-Setup-1.0.0.exe", "BK-Agent-Setup-1.1.0.exe", "ghi-chu.txt"]


def test_from_the_tray_it_installs_without_a_window_and_opens_there_again(ready, ran):
    ran.code = setup_program.NOT_SWAPPED
    assert service.may_install_unseen()
    service.install(unseen=True)
    found = wait_for(lambda now: now.phase == "idle")
    assert ran == [("1.1.0", "/VERYSILENT", "/OPEN=tray")]
    assert found.trouble == "" and found.ready  # nobody asked for it: the button is still there
    assert not service._read()["installing"] and not service.installing_unseen()
    now = time.time()  # the app was not closed: again within the hour
    assert not service.may_install_unseen(now) and service.may_install_unseen(now + service.AGAIN + 5)


def test_a_version_that_closed_the_app_in_vain_waits_a_day(ready, ran, monkeypatch):
    monkeypatch.setattr(Process, "wait", lambda self: time.sleep(0.3) or 0)
    service.install(unseen=True)
    assert service.installing_unseen() and not service.may_install_unseen()
    kept = wait_for_kept("unseen")  # what the version that opens next finds
    wait_for(lambda now: now.phase == "idle")
    service._save(unseen=kept)
    assert not service.may_install_unseen(kept["at"] + service.UNSEEN_EVERY - 5)
    assert service.may_install_unseen(kept["at"] + service.UNSEEN_EVERY + 5)
    service._save(unseen={**kept, "to": "1.0.9"})  # another version
    assert service.may_install_unseen()


def wait_for_kept(name):
    for _ in range(100):
        found = service._read().get(name)
        if found:
            return found
        time.sleep(0.01)
    raise AssertionError(f"{name} was not kept")


def test_from_the_tray_only_what_has_arrived_and_only_when_it_may(host, ran, monkeypatch):
    assert not service.may_install_unseen()
    offer(host)
    look()
    assert service.may_install_unseen()
    service.set_auto(False)
    assert not service.may_install_unseen()
    service.set_auto(True)
    monkeypatch.setattr(service, "SOURCE", {})
    assert not service.may_install_unseen()
