"""The student's data in one ZIP: written while the app works, put back or deleted when it opens again (app/core/backup.py)."""
import json
import sqlite3
import zipfile
from pathlib import PurePosixPath

import pytest

from app.core import backup, paths

MINE = {"data/chat.sqlite3": None, "data/personalization.json": "{}", "data/memories/MEMORY.md": "thích ăn phở", "data/tkb/20261.json": "[]",
        "user_skills/a/SKILL.md": "# a", "user_mcp/b/server.yaml": "url: x"}
NOT_MINE = ("data/google-calendar-token.bin", "data/model-keys.bin", "data/google-calendar-client.json", "data/opening.json", "data/updates.json",
            "data/ports.json", "data/desktop-state.json", "data/welcomed", "data/webview/EBWebView/Cookies", "data/ollama/ollama.exe",
            "data/ollama/models/x.bin", "data/python-wasi/x.wasm", "data/hust-browser/Default/Cookies", "data/wayfinding/out/a.png",
            "data/chat.sqlite3-wal", "logs/app.log", ".cache/embeddings/model.onnx", "updates/BK-Agent-Setup-1.0.0.exe", "corpus/2027.02.01/input/a.md")


def write_all(home, rows=3):
    for name in (*MINE, *NOT_MINE):
        (home / name).parent.mkdir(parents=True, exist_ok=True)
        if name != "data/chat.sqlite3":
            (home / name).write_text(MINE.get(name) or name, encoding="utf-8")
    (home / "data" / "chat.sqlite3-wal").unlink()
    with sqlite3.connect(home / "data" / "chat.sqlite3") as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS messages (text)")
        conn.executemany("INSERT INTO messages VALUES (?)", [("câu hỏi",)] * rows)
    conn.close()


def everything(home, folder=""):
    return {path.relative_to(home).as_posix() for path in (home / folder).rglob("*") if path.is_file()}


def messages(path):
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT count(*) FROM messages").fetchone()[0]
    finally:
        conn.close()


def test_a_copy_holds_what_is_the_students_and_no_key(home, tmp_path):
    write_all(home)
    backup.write(tmp_path / "Sao lưu của tôi.zip")
    with zipfile.ZipFile(tmp_path / "Sao lưu của tôi.zip") as package:
        assert set(package.namelist()) == {*MINE, backup.MANIFEST}
    assert list(tmp_path.glob("*.part")) == []


def test_it_is_written_while_the_app_works(home, tmp_path):
    write_all(home)
    open_one = sqlite3.connect(home / "data" / "chat.sqlite3")
    open_one.execute("PRAGMA journal_mode=WAL")
    open_one.execute("INSERT INTO messages VALUES ('đã ghi')")
    open_one.commit()
    open_one.execute("INSERT INTO messages VALUES ('chưa ghi xong')")
    backup.write(tmp_path / "a.zip")
    open_one.close()
    with zipfile.ZipFile(tmp_path / "a.zip") as package:
        package.extract("data/chat.sqlite3", tmp_path / "out")
    assert messages(tmp_path / "out" / "data" / "chat.sqlite3") == 4


def test_the_app_keeps_the_last_three(home):
    write_all(home)
    made = [backup.keep_copy(str(number)) for number in range(4)]  # within one second
    assert [backup.look_into(copy).why for copy in backup.copies()] == ["3", "2", "1"]
    backup.keep_copy("4", needed=made[1])
    assert [backup.look_into(copy).why for copy in backup.copies()] == ["4", "3", "2", "1"]


def test_put_back_it_is_as_it_was_and_the_keys_stay(home):
    write_all(home)
    copy = backup.keep_copy("trước")
    with sqlite3.connect(home / "data" / "chat.sqlite3") as conn:
        conn.execute("DELETE FROM messages")
    conn.close()
    (home / "data" / "memories" / "MEMORY.md").write_text("khác", encoding="utf-8")
    (home / "user_skills" / "moi").mkdir()
    (home / "user_skills" / "moi" / "SKILL.md").write_text("cài sau đó", encoding="utf-8")
    keys = {name: (home / name).read_text(encoding="utf-8") for name in everything(home) if name.endswith(".bin")}

    backup.ask_for("restore", copy.name)
    assert (home / "user_skills" / "moi").exists()  # nothing happens before the app opens again
    assert backup.do_what_was_asked() == ""
    assert messages(home / "data" / "chat.sqlite3") == 3
    assert (home / "data" / "memories" / "MEMORY.md").read_text(encoding="utf-8") == "thích ăn phở"
    assert not (home / "user_skills" / "moi" / "SKILL.md").exists()
    assert keys and keys == {name: (home / name).read_text(encoding="utf-8") for name in keys}
    assert backup.do_what_was_asked() == "" and not (home / ".restore").exists()
    with zipfile.ZipFile(backup.copies()[0]) as package:  # what was here before is a copy of its own
        assert "user_skills/moi/SKILL.md" in package.namelist()


def test_cut_off_in_the_middle_it_is_done_again_from_the_start(home, monkeypatch):
    write_all(home)
    copy = backup.keep_copy("trước")
    (home / "data" / "sau.txt").write_text("x", encoding="utf-8")
    backup.ask_for("restore", copy.name)
    put, count = backup.put_in_place, []

    def power_cut(source, target, wait=None):
        if ".restore" in str(source):
            count.append(target)
            if len(count) == 3:
                raise KeyboardInterrupt
        put(source, target) if wait is None else put(source, target, wait)
    monkeypatch.setattr(backup, "put_in_place", power_cut)
    with pytest.raises(KeyboardInterrupt):
        backup.do_what_was_asked()
    monkeypatch.setattr(backup, "put_in_place", put)
    assert backup.do_what_was_asked() == ""
    assert set(MINE) <= everything(home) and "data/sau.txt" not in everything(home)
    kept = [copy for copy in backup.copies() if backup.look_into(copy).why.startswith("trước khi khôi phục")]
    assert len(kept) == 1
    with zipfile.ZipFile(kept[0]) as package:
        assert "data/sau.txt" in package.namelist()  # the whole of what was there, not the half that was left


def archive(path, names, manifest=None):
    with zipfile.ZipFile(path, "w") as package:
        for name in names:
            package.writestr(name, "x")
        if manifest is not False:
            package.writestr(backup.MANIFEST, json.dumps(manifest or {"format": 1, "made_at": "2026-12-29T08:00:00+07:00", "app": "1.0.0",
                                                                      "why": "", "files": len(names)}))
    return path


@pytest.mark.parametrize("names, manifest", [
    (["../../evil.exe"], None), (["data/../../evil.exe"], None), (["C:/Windows/evil.exe"], None), (["app/main.py"], None),
    (["data/model-keys.bin"], None), (["data/webview/x"], None), (["updates/BK-Agent-Setup-9.9.9.exe"], None), (["asked.json"], None),
    (["data/a.json"], False), (["data/a.json"], {"format": 2}), (["data/a.json"], {"format": 1}),
], ids=lambda value: str(value)[:40])
def test_a_zip_from_elsewhere_is_refused(home, tmp_path, names, manifest):
    with pytest.raises(backup.Refused, match="không phải bản sao lưu"):
        backup.look_into(archive(tmp_path / "a.zip", names, manifest))


def test_a_broken_file_or_one_of_a_newer_app_is_refused(home, tmp_path):
    (tmp_path / "a.zip").write_bytes(b"PK\x03\x04 broken")
    with pytest.raises(backup.Refused):
        backup.look_into(tmp_path / "a.zip")
    newer = {"format": 1, "made_at": "2026-12-29T08:00:00+07:00", "app": "1.1.0", "why": "", "files": 1}
    with pytest.raises(backup.Refused, match="mới hơn bản đang dùng"):
        backup.look_into(archive(tmp_path / "b.zip", ["data/a.json"], newer))


def test_a_copy_that_is_gone_or_broken_costs_nothing(home):
    write_all(home)
    before = everything(home)
    backup.ask_for("restore", "khong-co.zip")
    assert "không phải bản sao lưu" in backup.do_what_was_asked()
    assert everything(home) == before


def test_a_file_held_by_another_program_is_told(home, monkeypatch):
    write_all(home)
    monkeypatch.setattr(backup, "WAIT", 0.2)
    backup.ask_for("erase")
    with (home / "data" / "personalization.json").open("rb"):
        trouble = backup.do_what_was_asked()
    assert "chương trình khác giữ" in trouble
    assert backup.do_what_was_asked() == ""  # it is not tried at every opening


def test_deleting_leaves_only_what_was_downloaded(home):
    write_all(home)
    backup.keep_copy("trước")
    backup.ask_for("erase")
    assert backup.do_what_was_asked() == ""
    assert everything(home) == {"data/ollama/ollama.exe", "data/ollama/models/x.bin", "data/python-wasi/x.wasm", "data/opening.json", "data/updates.json",
                                ".cache/embeddings/model.onnx", "updates/BK-Agent-Setup-1.0.0.exe", "corpus/2027.02.01/input/a.md"}


def test_every_byte_of_the_folder_is_counted_once(home):
    write_all(home)
    found = backup.sizes()
    assert sum(found.values()) == sum(path.stat().st_size for path in home.rglob("*") if path.is_file())
    assert all(found[name] for name in ("yours", "ollama", "search_model", "browsers", "updates", "other")) and found["backups"] == 0


@pytest.mark.parametrize("name", ["data/ports.json", "logs/app.log", "data", "user_skills/../data/x", "data/x.sqlite3-shm"])
def test_what_never_belongs_in_a_copy(name):
    assert not backup.belongs(PurePosixPath(name))


def test_every_secret_file_of_the_app_is_left_out():
    """The places the app writes keys and sign-ins to, found in the code."""
    import re
    named = set()
    for folder in ("app", "desktop", "mcp_servers"):
        for path in (paths.PROGRAM / folder).rglob("*.py"):
            named |= set(re.findall(r'"((?:data/)?[A-Za-z0-9_.-]+(?:\.bin|-client\.json|-token\.json))"', path.read_text(encoding="utf-8")))
    assert {"google-calendar-token.bin", "google-calendar-client.json"} <= {name.removeprefix("data/") for name in named}
    assert [name for name in named if backup.belongs(PurePosixPath("data") / name.removeprefix("data/"))] == []
