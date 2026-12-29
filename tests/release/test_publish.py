"""Signing a new version and looking at it after the upload (scripts/release/publish.py). Keys, builds and uploads are all in the
test's own folder, the download page is a file server on this machine."""
import base64
import json
import os
import subprocess
import sys

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.core import download, local_secrets, paths
from app.core.updates import feed, regulations
from scripts.release import build, common, corpus, publish, scan
from tests.file_host import Host

SETUP = b"MZ" + bytes(range(256)) * 40
PAGE = "/releases/download/"


class Owner:
    """The owner's computer: ``versions`` in version.json, a finished build, no keys yet."""

    def __init__(self, folder, host):
        self.folder, self.host, self.out = folder, host, folder / "work" / "publish"
        self.program = folder / "work" / "build" / "BK-Agent"
        self.write({"app": "1.1.0", "corpus": "2027.01.10",
                    "updates": {"url": host.url("").rstrip("/") + PAGE + "cap-nhat/latest.json", "keys": []}})

    @property
    def versions(self):
        return json.loads(build.VERSIONS.read_text(encoding="utf-8"))

    def write(self, versions):
        build.VERSIONS.write_text(json.dumps(versions), encoding="utf-8")

    def built(self, setup=SETUP):
        """What build.py leaves behind."""
        versions = self.versions
        self.program.mkdir(parents=True, exist_ok=True)
        (self.program / paths.RELEASE).write_text(json.dumps({**versions, "commit": "abc"}), encoding="utf-8")
        exe = self.program.parent / f"BK-Agent-Setup-{versions['app']}.exe"
        exe.write_bytes(setup)
        exe.with_name(exe.name + ".sha256").write_text(f"{common.sha256(exe)}  {exe.name}\n", encoding="ascii")
        return exe

    def publish(self, *arguments):
        """The command line, then what the app reads out of the signed file."""
        self.run(*arguments)
        return feed.read((self.out / "cap-nhat" / "latest.json").read_bytes(), self.versions["updates"]["keys"])

    def run(self, *arguments):
        before, sys.argv = sys.argv, ["publish.py", *map(str, arguments)]
        try:
            publish.main()
        finally:
            sys.argv = before

    def upload(self):
        self.host.content = {file.name: file.read_bytes() for file in self.out.rglob("*") if file.is_file()}


def fake_corpus(target, commit, originals):
    for name, text in {"input/kb_01.md": "# Quy chế", "data/source_registry.json": "{}", "config/school_calendar.yaml": "a: 1",
                       ".cache/embeddings/regulations.npz": "x"}.items():
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_text(text, encoding="utf-8")


@pytest.fixture
def owner(tmp_path, monkeypatch):
    work, private = tmp_path / "work", tmp_path / "private"
    work.mkdir()
    private.mkdir()
    (private / "forbidden.txt").write_text("sv0001@example.edu.vn\n", encoding="utf-8")
    (tmp_path / "whats_new.md").write_text("# Có gì mới\n\nLời dẫn.\n\n## 1.1.0\n\n- Nhanh hơn\n- Sửa lịch\n\n## 1.0.0\n\n- Bản đầu\n", encoding="utf-8")
    for module, name, value in (
            (publish, "WORK", work), (publish, "OUT", work / "publish"), (publish, "PUBLISHED", tmp_path / "published.json"),
            (publish, "NEWS", tmp_path / "whats_new.md"), (publish, "PRIVATE", private), (publish, "KEY", private / "signing-key.bin"),
            (publish, "SPARE", private / "signing-key-spare.txt"), (build, "BUILD", work / "build"), (build, "PROGRAM", work / "build" / "BK-Agent"),
            (build, "VERSIONS", tmp_path / "version.json"), (scan, "FORBIDDEN", private / "forbidden.txt"),
            (publish, "commit_to_build", lambda paths, dirty: "abc"), (corpus, "build", fake_corpus), (download, "WAITS", (0,))):
        monkeypatch.setattr(module, name, value)
    host = Host({})
    yield Owner(tmp_path, host)
    host.close()


@pytest.fixture
def ready(owner):
    """With keys and a build."""
    owner.run("keys")
    owner.built()
    return owner


def private_keys():
    return local_secrets.load(publish.KEY)["ed25519"], publish.SPARE.read_text(encoding="ascii").strip()


# --- the keys -----------------------------------------------------------------------------------------------------------

def test_the_keys_are_made_once_and_never_shown(owner, capsys):
    owner.run("keys")
    main, spare = private_keys()
    public = [publish._public(Ed25519PrivateKey.from_private_bytes(base64.b64decode(key))) for key in (main, spare)]
    assert owner.versions["updates"]["keys"] == public and len(set(public)) == 2
    assert owner.versions["app"] == "1.1.0" and owner.versions["updates"]["url"].endswith("/cap-nhat/latest.json")
    assert os.name != "nt" or main.encode() not in publish.KEY.read_bytes()  # encrypted for this Windows account
    with pytest.raises(common.Stop, match="đã có khóa ký"):
        owner.run("keys")
    assert private_keys() == (main, spare)
    owner.built()
    owner.publish("app")
    shown = "".join(capsys.readouterr())
    assert "signing-key-spare.txt" in shown and main not in shown and spare not in shown
    for file in [*owner.out.rglob("*"), publish.PUBLISHED, build.VERSIONS]:
        assert not file.is_file() or not any(key.encode() in file.read_bytes() for key in (main, spare)), file.name


def test_keys_lost_from_the_folder_are_not_replaced_while_apps_expect_them(ready):
    publish.KEY.unlink()
    publish.SPARE.unlink()
    with pytest.raises(common.Stop, match="đã có khóa ký"):
        ready.run("keys")
    with pytest.raises(common.Stop, match="--key"):
        ready.run("app")


def test_the_spare_key_signs_what_the_app_takes(ready, tmp_path):
    kept = tmp_path / "usb.txt"  # as Notepad saves it
    kept.write_text(publish.SPARE.read_text(encoding="ascii"), encoding="utf-8-sig")
    publish.KEY.unlink()
    assert ready.publish("app", "--key", kept).app.version == "1.1.0"


@pytest.mark.parametrize("content, why", [
    (base64.b64encode(b"\7" * 32).decode(), "không nằm trong version.json"), ("không phải khóa", "không phải tệp khóa"),
    (base64.b64encode(b"\7" * 31).decode(), "không phải tệp khóa"), ("", "không phải tệp khóa"), (None, "không phải tệp khóa")],
    ids=["another key", "not base64", "too short", "empty", "no file"])
def test_a_key_the_app_does_not_know_signs_nothing(ready, tmp_path, content, why):
    if content is not None:
        (tmp_path / "key.txt").write_text(content, encoding="utf-8")
    with pytest.raises(common.Stop, match=why) as stopped:
        ready.run("app", "--key", tmp_path / "key.txt")
    assert not content or content not in str(stopped.value)
    assert not ready.out.exists() and not publish.PUBLISHED.exists()


# --- a new version of the app ---------------------------------------------------------------------------------------------

def test_an_app_is_offered_with_its_notes_and_its_page(ready):
    offer = ready.publish("app").app
    folder, name = ready.out / "v1.1.0", "BK-Agent-Setup-1.1.0.exe"
    assert offer.url == ready.versions["updates"]["url"].replace("cap-nhat/latest.json", f"v1.1.0/{name}")
    assert (offer.size, offer.sha256, offer.notes) == (len(SETUP), common.sha256(folder / name), "- Nhanh hơn\n- Sửa lịch")
    assert {file.name for file in folder.iterdir()} == {name, f"{name}.sha256", "trang-tai.md"}
    page = (folder / "trang-tai.md").read_text(encoding="utf-8")
    assert offer.sha256 in page and "- Sửa lịch" in page and f"Get-FileHash .\\{name}" in page and "{" not in page
    assert feed.Feed.model_validate_json(publish.PUBLISHED.read_bytes()).app == offer


def test_whoever_changes_the_signed_file_is_refused(ready):
    ready.publish("app")
    raw = json.loads((ready.out / "cap-nhat" / "latest.json").read_bytes())
    for changed in ({**raw, "signed": raw["signed"].replace("1.1.0", "1.2.0")}, {**raw, "signatures": [base64.b64encode(b"x" * 64).decode()]}):
        with pytest.raises(feed.Untrusted):
            feed.read(json.dumps(changed).encode(), ready.versions["updates"]["keys"])


def spoil(owner, what):
    exe = owner.program.parent / "BK-Agent-Setup-1.1.0.exe"
    if what == "no installer":
        exe.unlink()
    elif what == "other keys inside":
        owner.write({**owner.versions, "updates": {**owner.versions["updates"], "keys": owner.versions["updates"]["keys"][::-1]}})
    elif what == "folder built later":
        os.utime(exe, (1, 1))
    elif what == "changed since":
        exe.write_bytes(SETUP + b"x")
    elif what == "no digest":
        exe.with_name(exe.name + ".sha256").unlink()
    elif what == "no notes":
        publish.NEWS.write_text("# Có gì mới\n\n## 1.0.0\n\n- Bản đầu\n", encoding="utf-8")
    elif what == "empty notes":
        publish.NEWS.write_text("# Có gì mới\n\n## 1.1.0\n\n## 1.0.0\n\n- Bản đầu\n", encoding="utf-8")
    elif what == "long notes":
        publish.NEWS.write_text("# Có gì mới\n\n## 1.1.0\n\n" + "a" * 4001 + "\n", encoding="utf-8")


@pytest.mark.parametrize("what, why", [
    ("no installer", "chưa có bộ cài 1.1.0"), ("other keys inside", "chưa có bộ cài 1.1.0"), ("folder built later", "cũ hơn thư mục"),
    ("changed since", "không khớp"), ("no digest", "không khớp"), ("no notes", "chưa có mục «## 1.1.0»"),
    ("empty notes", "chưa có mục «## 1.1.0»"), ("long notes", "dài hơn 4000")])
def test_a_build_that_is_not_the_one_to_publish_stops(ready, what, why):
    spoil(ready, what)
    with pytest.raises(common.Stop, match=why):
        ready.run("app")
    assert not ready.out.exists() and not publish.PUBLISHED.exists()


def test_the_length_of_the_notes_is_the_one_the_app_takes():
    feed.Offer(version="1", url="x", size=1, sha256="0" * 64, notes="a" * publish.LONGEST_NEWS)
    with pytest.raises(ValueError):
        feed.Offer(version="1", url="x", size=1, sha256="0" * 64, notes="a" * (publish.LONGEST_NEWS + 1))


def test_versions_only_go_up(ready, capsys):
    ready.publish("app")
    ready.write({**ready.versions, "app": "1.0.0"})
    ready.built()
    with pytest.raises(common.Stop, match="không bao giờ lùi"):
        ready.run("app")
    ready.write({**ready.versions, "app": "1.1.0"})
    ready.built(SETUP + b"2")
    capsys.readouterr()
    assert ready.publish("app").app.size == len(SETUP) + 1  # not uploaded yet, perhaps: allowed, but said
    assert "từng được ký với một tệp khác" in capsys.readouterr().out


def test_the_notes_of_this_version_can_be_read():
    assert publish.news("0.1.0").startswith("- ") and "##" not in publish.news("0.1.0")


# --- the regulations ------------------------------------------------------------------------------------------------------

def test_regulations_go_out_alone_and_the_app_stays_offered(ready, tmp_path, monkeypatch):
    app = ready.publish("app").app
    offers = ready.publish("corpus")
    archive = ready.out / "quy-che-2027.01.10" / "quy-che-2027.01.10.zip"
    assert offers.app == app and (offers.corpus.version, offers.corpus.needs_app) == ("2027.01.10", corpus.NEEDS_APP)
    assert offers.corpus.url.endswith(f"{PAGE}quy-che-2027.01.10/{archive.name}") and offers.corpus.sha256 == common.sha256(archive)
    first = archive.read_bytes()
    assert ready.publish("corpus") == offers and archive.read_bytes() == first
    monkeypatch.setattr(regulations, "FOLDER", tmp_path / "home" / "corpus")
    regulations.unpack(archive, offers.corpus.version)
    assert (regulations.FOLDER / "2027.01.10" / ".cache" / "embeddings" / "regulations.npz").is_file()


@pytest.mark.parametrize("name, text", [("input/kb_02.md", "SV0001@example.edu.vn"), ("app/main.py", "x = 1")])
def test_regulations_are_looked_at_before_they_are_packed(ready, monkeypatch, name, text):
    def build_more(target, commit, originals):
        fake_corpus(target, commit, originals)
        (target / name).parent.mkdir(exist_ok=True)
        (target / name).write_text(text, encoding="utf-8")

    monkeypatch.setattr(corpus, "build", build_more)
    with pytest.raises(common.Stop, match="không được phát hành"):
        ready.run("corpus")
    assert not ready.out.exists()


# --- after the upload -----------------------------------------------------------------------------------------------------

def test_the_check_fetches_everything_as_an_app_does(ready, capsys):
    ready.publish("app")
    ready.upload()
    ready.run("check")
    assert "corpus: chưa phát hành" in capsys.readouterr().out
    ready.publish("corpus")
    ready.upload()
    ready.run("check")
    assert "corpus: 2027.01.10, đúng chữ ký" in capsys.readouterr().out


def wrong(owner, what):
    name, content = "BK-Agent-Setup-1.1.0.exe", owner.host.content
    if what == "nothing there":
        content.clear()
    elif what == "a page instead":
        content["latest.json"] = b"<html>404</html>"
    elif what == "the feed of before":
        owner.publish("corpus")
    elif what == "installer missing":
        del content[name]
    elif what == "another installer":
        content[name] = SETUP[::-1]
    elif what == "an installer of another size":
        content[name] = SETUP[:-1]


@pytest.mark.parametrize("what, why", [
    ("nothing there", "chưa đăng"), ("a page instead", "không mang chữ ký"), ("the feed of before", "khác bản vừa ký"),
    ("installer missing", "không có trên mạng"), ("another installer", "khác tệp đã ký"), ("an installer of another size", "khác tệp đã ký")])
def test_the_check_says_what_was_uploaded_wrong(ready, what, why):
    ready.publish("app")
    ready.upload()
    wrong(ready, what)
    with pytest.raises(common.Stop, match=why):
        ready.run("check")


def test_the_check_goes_on_after_a_short_cut(ready):
    ready.publish("app")
    ready.upload()
    ready.host.cuts = [10**9, 3000, 3000]
    ready.run("check")


def test_the_check_refuses_an_archive_that_holds_no_regulations(ready, monkeypatch):
    def almost(target, commit, originals):
        (target / "input").mkdir(parents=True)
        (target / "input" / "a.md").write_text("a", encoding="utf-8")

    monkeypatch.setattr(corpus, "build", almost)
    with pytest.raises(common.Stop, match="không phải gói quy chế"):
        ready.publish("corpus")
        ready.upload()
        ready.run("check")


def test_it_starts_from_the_command_line():
    done = subprocess.run([sys.executable, "-X", "utf8", str(common.ROOT / "scripts" / "release" / "publish.py"), "--help"],
                          capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0 and "--key" in done.stdout
