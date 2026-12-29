"""No path the model writes leaves the work folder or reaches a secret file (services/work_folder/inside.py)."""
from __future__ import annotations

import _winapi
import ctypes
import os

import pytest

from mcp_servers.services.work_folder import inside, reading, secrets_kept


@pytest.fixture
def root(tmp_path):
    place = tmp_path / "bai-tap"
    (place / "tuan 1").mkdir(parents=True)
    (place / "tuan 1" / "bài1.md").write_text("xin chào", encoding="utf-8")
    (place / ".env").write_text("KEY=1", encoding="utf-8")
    (tmp_path / "ngoai.txt").write_text("bên ngoài", encoding="utf-8")
    (tmp_path / "bai-tap-2").mkdir()
    (tmp_path / "bai-tap-2" / "a.txt").write_text("thư mục bên cạnh", encoding="utf-8")
    return place


def test_plain_relative_paths(root):
    for text in ("tuan 1/bài1.md", "tuan 1\\bài1.md", "./tuan 1//bài1.md", "TUAN 1/BÀI1.MD"):
        place = inside.locate(root, text)
        assert place.exists and place.shown == "tuan 1/bài1.md"
    assert inside.locate(root, "").shown == "" and inside.locate(root, ".").exists
    new = inside.locate(root, "moi/tuan-2/a.txt")
    assert not new.exists and new.shown == "moi/tuan-2/a.txt" and new.path.startswith("\\\\?\\")


@pytest.mark.parametrize("path", [
    "..", "../ngoai.txt", "tuan 1/../../ngoai.txt", "..\\ngoai.txt", "../bai-tap-2/a.txt", "tuan 1/..", ".. /ngoai.txt", "... /x", ".../x",
    "C:\\Windows\\win.ini", "C:win.ini", "c:/Windows/win.ini", "/Windows/win.ini", "\\Windows\\win.ini", " /Windows/win.ini",
    "\\\\localhost\\c$\\Windows\\win.ini", "//localhost/c$/x", "\\\\?\\C:\\Windows\\win.ini", "\\\\.\\C:", "\\??\\C:\\x", "\\\\.\\pipe\\x",
    "CON", "con.txt", "NUL", "tuan 1/nul", "aux.md", "COM1", "com1.txt", "LPT9", "COM¹", "CONIN$", "conout$.txt", "PRN .txt", "NUL ",
    "tuan 1/bài1.md:an", "bài1.md::$DATA", "tuan 1::$INDEX_ALLOCATION/bài1.md", ".env::$DATA",
    "tuan 1/bài1.md.", "tuan 1/bài1.md ./x", "tuan 1./bài1.md", ".env.", ".env ./x",
    "a\x00b", "a\nb", "a*b", "a?b", "a<b", 'a"b', "a|b", "x" * 1001])
def test_paths_that_are_refused(root, path):
    with pytest.raises(inside.Refused):
        place = inside.locate(root, path)
        assert not place.exists, f"{path!r} opened {place}"
        raise AssertionError(f"{path!r} is taken as {place}")


def test_links_are_not_followed(root, tmp_path):
    _winapi.CreateJunction(str(tmp_path), str(root / "ra-ngoai"))
    _winapi.CreateJunction(str(root / "tuan 1"), str(root / "vao-trong"))
    for path in ("ra-ngoai", "ra-ngoai/ngoai.txt", "ra-ngoai/moi.txt", "vao-trong/bài1.md"):
        with pytest.raises(inside.Refused, match="liên kết"):
            inside.locate(root, path)
    try:
        os.symlink(tmp_path / "ngoai.txt", root / "tep-link.txt")
    except OSError:
        pass  # needs Developer Mode
    else:
        with pytest.raises(inside.Refused, match="liên kết"):
            inside.locate(root, "tep-link.txt")
    listed = [entry["path"] for entry in reading.list_files(root, deep=True)["entries"]]
    assert listed == ["tuan 1/", "tuan 1/bài1.md"]
    assert reading.search_files(root, "ngoài")["lines"] == []


def test_a_short_name_is_the_file_it_stands_for(root):
    buffer = ctypes.create_unicode_buffer(500)
    ctypes.windll.kernel32.GetShortPathNameW(str(root / ".env"), buffer, 500)
    short = os.path.basename(buffer.value)
    if short.lower() == ".env":
        pytest.skip("this drive keeps no short names")
    with pytest.raises(inside.Refused, match="khóa hoặc mật khẩu"):
        inside.locate(root, short)


def test_a_new_file_under_the_short_name_of_a_closed_folder(root):
    """``GIT~1/hooks/pre-commit`` is a program git runs: the folder's true name is looked at when the file is not there yet."""
    (root / ".git" / "hooks").mkdir(parents=True)
    (root / "tuan mot rat dai").mkdir()

    def short(folder):
        buffer = ctypes.create_unicode_buffer(500)
        ctypes.windll.kernel32.GetShortPathNameW(str(root / folder), buffer, 500)
        return os.path.basename(buffer.value)
    if "~" not in short(".git"):
        pytest.skip("this drive keeps no short names")
    for path in ("hooks/pre-commit", "moi/a.txt", "a.txt"):
        with pytest.raises(inside.Refused, match="khóa hoặc mật khẩu"):
            inside.locate(root, f"{short('.git')}/{path}")
    place = inside.locate(root, f"{short('tuan mot rat dai')}/moi/a.txt")
    assert place.shown == "tuan mot rat dai/moi/a.txt" and not place.exists  # the card names the true folder


@pytest.mark.parametrize("name", [
    ".env", ".ENV", ".env.local", "prod.env", "server.pem", "Server.KEY", "id_rsa", "id_ed25519.pub", ".netrc", ".npmrc", ".pypirc",
    ".git-credentials", "credentials.json", "credentials", "client_secret_123.apps.googleusercontent.com.json", "token.json",
    "secrets.yaml", "passwords.txt", "Mật khẩu.docx", "mat khau wifi.txt", "vault.kdbx", "a.pfx"])
def test_secret_files(root, name):
    assert secrets_kept.file(name)
    for path in (name, f"tuan 1/{name}"):
        with pytest.raises(inside.Refused):
            inside.locate(root, path)


@pytest.mark.parametrize("name", [".env.example", "env.py", "token.py", "tokenizer.json", "keyboard.md", "secret_santa.py", "khoa-luan.docx",
                                  "monkey.txt", "bài tập.md", "Mật mã học.pdf"])
def test_ordinary_files_with_a_similar_name(name):
    assert not secrets_kept.file(name)


def test_secret_folders_and_content(root):
    for folder in (".git", ".ssh", ".aws"):
        (root / folder).mkdir()
        (root / folder / "config").write_text("mật", encoding="utf-8")
        with pytest.raises(inside.Refused):
            inside.locate(root, f"{folder}/config")
    (root / "ghi-chu.txt").write_text("a\n-----BEGIN RSA PRIVATE KEY-----\nAAA\n", encoding="utf-8")
    with pytest.raises(inside.Refused):
        reading.read_file(root, "ghi-chu.txt")
    assert reading.search_files(root, "BEGIN RSA")["lines"] == [] and reading.search_files(root, "mật")["lines"] == []
    listed = reading.list_files(root)
    assert "4 mục" in listed["note"] and not any(".env" in entry["path"] or ".git" in entry["path"] for entry in listed["entries"])
    (root / "secrets").mkdir()  # a folder's name is no file's name
    assert inside.locate(root, "secrets").exists


def test_a_path_longer_than_260_characters(root):
    path = "/".join(["thu-muc-rat-dai-" + "x" * 40] * 6) + "/a.txt"
    place = inside.locate(root, path)
    assert len(place.path) > 300 and not place.exists
    os.makedirs(os.path.dirname(place.path))
    with open(place.path, "w", encoding="utf-8") as file:
        file.write("sâu")
    assert reading.read_file(root, path)["text"] == "sâu"
    assert reading.search_files(root, "sâu")["lines"][0]["path"] == path
