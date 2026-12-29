"""What to upload for a new version, signed, so that the app on the students' computers takes it (app/core/updates/; the steps:
docs/release.md, mục 6). It uploads nothing itself.

    .venv\\Scripts\\python.exe -X utf8 scripts/release/publish.py keys      # once: the two signing keys
    .venv\\Scripts\\python.exe -X utf8 scripts/release/publish.py app       # the installer build.py has made
    .venv\\Scripts\\python.exe -X utf8 scripts/release/publish.py corpus    # newer regulations alone
    .venv\\Scripts\\python.exe -X utf8 scripts/release/publish.py check     # after the upload: fetch it all as an app does

The files go to ``.release/publish/<tag>/``, one folder for each release on GitHub. ``published.json`` keeps what was signed
last, for the part that a release leaves as it is; it goes into git.
"""
from __future__ import annotations

import argparse
import base64
import json
import shutil
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core import download, local_secrets, paths  # noqa: E402
from app.core.updates import feed, regulations, setup_program  # noqa: E402
from scripts.release import build, corpus, scan  # noqa: E402
from scripts.release.common import PRIVATE, WORK, Stop, commit_to_build, say, sha256  # noqa: E402

OUT = WORK / "publish"
PUBLISHED = Path(__file__).with_name("published.json")
NEWS = Path(__file__).with_name("whats_new.md")
KEY = PRIVATE / "signing-key.bin"  # only this Windows account on this computer can read it
SPARE = PRIVATE / "signing-key-spare.txt"  # plain text: for a USB stick or a password store, not for this computer
FEED = "latest.json"
LONGEST_NEWS = 4000  # feed.Offer refuses more
TRIES = 3  # check(): failed tries in a row before it gives up; the app itself never does


# --- the keys -----------------------------------------------------------------------------------------------------------

def _public(key) -> str:
    return base64.b64encode(key.public_key().public_bytes_raw()).decode("ascii")


def new_keys() -> None:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    versions = json.loads(build.VERSIONS.read_text(encoding="utf-8"))
    if versions["updates"]["keys"] or KEY.exists() or SPARE.exists():
        raise Stop(f"đã có khóa ký ({PRIVATE}, version.json). App đang chạy trên máy sinh viên chỉ nhận chữ ký của các khóa đó.")
    main, spare = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    local_secrets.save(KEY, {"ed25519": base64.b64encode(main.private_bytes_raw()).decode("ascii")})
    SPARE.write_text(base64.b64encode(spare.private_bytes_raw()).decode("ascii") + "\n", encoding="ascii")
    versions["updates"]["keys"] = [_public(main), _public(spare)]
    build.VERSIONS.write_text(json.dumps(versions, indent=2) + "\n", encoding="utf-8", newline="\n")
    say(f"Đã tạo khóa chính ({KEY.name}) và khóa dự phòng ({SPARE.name}) trong {PRIVATE}.\n"
        f"Chép {SPARE.name} sang USB hoặc kho mật khẩu rồi xóa khỏi máy này. Commit version.json.")


def load_key(file: Path | None = None):
    """The main key, or the one in ``file``: the spare."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    if file:
        try:
            return Ed25519PrivateKey.from_private_bytes(base64.b64decode(file.read_text(encoding="utf-8-sig").strip(), validate=True))
        except (OSError, ValueError):
            raise Stop(f"{file} không có, hoặc không phải tệp khóa. Dùng đúng tệp {SPARE.name} mà «publish.py keys» đã tạo.") from None
    text = (local_secrets.load(KEY) or {}).get("ed25519")
    if not text:
        raise Stop(f"không đọc được {KEY}. Tạo khóa bằng «publish.py keys»; mất khóa chính thì ký bằng khóa dự phòng: --key <tệp>.")
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(text))


def sign(offers: feed.Feed, key) -> bytes:
    """``latest.json`` as app/core/updates/feed.py reads it."""
    text = offers.model_dump_json()
    return json.dumps({"signed": text, "signatures": [base64.b64encode(key.sign(text.encode("utf-8"))).decode("ascii")]}).encode("ascii")


# --- what is offered ----------------------------------------------------------------------------------------------------

def news(version: str) -> str:
    """The part of whats_new.md about ``version``: the app shows it as it is."""
    parts = dict(part.strip().split("\n", 1) for part in NEWS.read_text(encoding="utf-8").split("\n## ")[1:] if "\n" in part.strip())
    if not parts.get(version, "").strip():
        raise Stop(f"{NEWS.name} chưa có mục «## {version}». Viết vài dòng cho sinh viên biết bản này có gì mới.")
    if len(parts[version].strip()) > LONGEST_NEWS:
        raise Stop(f"mục «## {version}» của {NEWS.name} dài hơn {LONGEST_NEWS} ký tự, app sẽ từ chối. Rút gọn lại.")
    return parts[version].strip()


def _place(tag: str, *files: Path) -> Path:
    folder = OUT / tag
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for file in files:
        shutil.copy2(file, folder)
    return folder


def _offer(file: Path, tag: str, version: str, url: str, **more: str) -> feed.Offer:
    """``url``: where latest.json is; the other releases are beside its own."""
    return feed.Offer(version=version, url=f"{url.rsplit('/', 2)[0]}/{tag}/{file.name}", size=file.stat().st_size, sha256=sha256(file), **more)


def app_offer(versions: dict) -> tuple[feed.Offer, str]:
    version = versions["app"]
    setup = build.BUILD / setup_program.file_of(version).name
    release = paths.read_release(build.PROGRAM)
    if not setup.is_file() or any(release.get(name) != versions[name] for name in versions):
        raise Stop(f"chưa có bộ cài {version} dựng từ version.json hiện tại. Chạy scripts/release/build.py trước.")
    digest = setup.with_name(setup.name + ".sha256")
    if setup.stat().st_mtime < (build.PROGRAM / paths.RELEASE).stat().st_mtime:  # --folder-only or --dirty came after it
        raise Stop(f"{setup.name} cũ hơn thư mục chương trình bên cạnh. Chạy lại scripts/release/build.py, không kèm --dirty hay --folder-only.")
    if not digest.is_file() or digest.read_text(encoding="ascii").split()[:1] != [sha256(setup)]:
        raise Stop(f"{setup.name} không khớp {digest.name}. Dựng lại bộ cài.")
    tag = f"v{version}"
    offer = _offer(setup, tag, version, versions["updates"]["url"], notes=news(version))
    folder = _place(tag, setup, digest)
    (folder / "trang-tai.md").write_text(PAGE.format(version=version, notes=offer.notes, file=setup.name, sha256=offer.sha256,
                                                     size=round(offer.size / 1e6)), encoding="utf-8", newline="\n")
    return offer, tag


def corpus_offer(versions: dict, originals: Path) -> tuple[feed.Offer, str]:
    version = versions["corpus"]
    tag = f"quy-che-{version}"
    with tempfile.TemporaryDirectory(dir=WORK, ignore_cleanup_errors=True) as spare:
        package, archive = Path(spare) / "corpus", Path(spare) / f"{tag}.zip"
        corpus.build(package, commit_to_build(corpus.PATHS, dirty=False), originals)
        scan.check(package, top=corpus.TOP)
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as out:
            for path in sorted(path for path in package.rglob("*") if path.is_file()):  # the same bytes from the same commit
                entry = zipfile.ZipInfo(path.relative_to(package).as_posix(), (1980, 1, 1, 0, 0, 0))
                out.writestr(entry, path.read_bytes(), zipfile.ZIP_DEFLATED)
        return _offer(archive, tag, version, versions["updates"]["url"], needs_app=corpus.NEEDS_APP), _place(tag, archive).name


def release(what: str, key_file: Path | None, originals: Path) -> None:
    versions = json.loads(build.VERSIONS.read_text(encoding="utf-8"))
    key, keys = load_key(key_file), versions["updates"]["keys"]
    if _public(key) not in keys:
        raise Stop("khóa này không nằm trong version.json, nên app trên máy sinh viên sẽ từ chối.")
    before = feed.Feed.model_validate_json(PUBLISHED.read_bytes()) if PUBLISHED.is_file() else feed.Feed()
    last = getattr(before, what)
    if last and paths.version_key(versions[what]) < paths.version_key(last.version):
        raise Stop(f"version.json ghi {versions[what]}, cũ hơn bản đã ký {last.version}. App không bao giờ lùi phiên bản.")
    offer, tag = app_offer(versions) if what == "app" else corpus_offer(versions, originals)
    if last and last.version == offer.version and last.sha256 != offer.sha256:
        say(f"CHÚ Ý: bản {offer.version} từng được ký với một tệp khác. Đã đăng tệp đó rồi thì tăng số phiên bản, đừng đăng đè.")
    offers = before.model_copy(update={what: offer})
    signed = sign(offers, key)
    if feed.read(signed, keys) != offers:  # the app's own reading of it
        raise Stop("app không đọc lại được tệp vừa ký.")
    fixed = versions["updates"]["url"].rsplit("/", 2)[1]
    (_place(fixed) / FEED).write_bytes(signed)
    PUBLISHED.write_text(offers.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    page = " (trang-tai.md là nội dung trang, không phải tệp đính kèm)" if what == "app" else ""
    say(f"Đã chuẩn bị trong {OUT}. Đăng theo đúng thứ tự (docs/release.md, mục 6):\n"
        f"  1. Release mới, tag «{tag}»: các tệp trong {tag}\\{page}\n"
        f"  2. Release có tag cố định «{fixed}»: thay {FEED} bằng tệp trong {fixed}\\\n"
        f"  3. Chạy «publish.py check», rồi commit {PUBLISHED.name}")


# --- after the upload ---------------------------------------------------------------------------------------------------

def _get(name: str, offer: feed.Offer, file: Path) -> None:
    """Fetch it as the app does, which would wait for as long as it takes; here ``TRIES`` tries say that it is not there."""
    stop, waits = threading.Event(), []

    def tell(phase: str, _why: str) -> None:
        say(f"  {name}: {'đang tải' if phase == 'downloading' else 'chưa tải được, thử lại'}")
        waits.append(phase)
        if waits[-TRIES:] == ["waiting"] * TRIES:
            stop.set()

    try:
        download.fetch(download.Remote(offer.url, offer.size, offer.sha256), file, stop, tell)
    except download.Paused:
        raise Stop(f"không tải được {offer.url}: mất mạng.") from None
    except download.Failed:
        raise Stop(f"{offer.url} không có trên mạng, hoặc khác tệp đã ký. Đăng lại đúng tệp trong {OUT}.") from None


def check() -> None:
    import httpx

    updates = json.loads(build.VERSIONS.read_text(encoding="utf-8"))["updates"]
    try:
        offers = feed.fetch(updates["url"], updates["keys"])
    except feed.Untrusted:
        raise Stop(f"{updates['url']} không mang chữ ký của các khóa trong version.json, app sẽ từ chối.") from None
    except httpx.HTTPError as error:
        raise Stop(f"không lấy được {updates['url']} ({error}): chưa đăng, repo chưa công khai, hoặc mất mạng.") from None
    if PUBLISHED.is_file() and offers != feed.Feed.model_validate_json(PUBLISHED.read_bytes()):
        raise Stop(f"{FEED} trên mạng khác bản vừa ký: chưa đăng, hoặc đăng nhầm tệp.")
    with tempfile.TemporaryDirectory(dir=WORK, ignore_cleanup_errors=True) as spare:
        for name in ("app", "corpus"):
            offer = getattr(offers, name)
            if offer:
                file = Path(spare) / offer.url.rsplit("/", 1)[1]
                _get(name, offer, file)
                if name == "corpus":
                    with zipfile.ZipFile(file) as package:
                        tops = {entry.split("/")[0] for entry in package.namelist()}
                    if not set(regulations.HOLDS) <= tops:
                        raise Stop(f"{file.name} không phải gói quy chế.")
            say(f"{name}: {f'{offer.version}, đúng chữ ký, đúng {offer.size:,} byte' if offer else 'chưa phát hành'}")


PAGE = """# BK-Agent {version}

Trợ lý cá nhân cho sinh viên Đại học Bách khoa Hà Nội, chạy trên máy của bạn. Đây là sản phẩm cá nhân, **không phải sản phẩm chính thức
của Đại học Bách khoa Hà Nội**.

## Có gì mới

{notes}

## Tải và cài

Cần Windows 10 hoặc 11 (64-bit) và khoảng 1 GB trống. Không cần quyền quản trị, không cần cài thêm gì.

1. Tải **{file}** ở mục Assets bên dưới ({size} MB).
2. Mở tệp vừa tải. Bộ cài chưa có chữ ký số nên Windows hiện bảng «Windows protected your PC»: bấm **More info**, rồi **Run anyway**.
   Máy bật Smart App Control có thể chặn hẳn và không có nút đó; hiện chưa cài được trên máy như vậy.
3. Làm theo bộ cài. Lần mở đầu tiên, app giúp bạn chọn model AI để hỏi.

Chỉ tải BK-Agent ở trang này. Muốn chắc tệp không bị sửa trên đường, mở PowerShell ở thư mục tải về và chạy
`Get-FileHash .\\{file}`; kết quả phải là:

```text
{sha256}
```

Từ lần sau app tự tải bản mới. Tắt được ở Cài đặt → Ứng dụng.

## Khi kết nối Google Calendar

Kết nối là tùy chọn. Google chưa xác minh BK-Agent nên hiện cảnh báo «Google hasn't verified this app»: bấm **Advanced**, rồi **Go to BK-Agent**
nếu bạn muốn đi tiếp. Trong lúc chưa xác minh, Google chỉ cho tối đa 100 người kết nối.

App đọc gì, gửi cho ai và cách xóa: [chính sách riêng tư](https://dinhthuong-tee.github.io/BK_agent/privacy.html).
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Chuẩn bị và ký những gì cần đăng cho một bản mới.")
    parser.add_argument("what", choices=("keys", "app", "corpus", "check"))
    parser.add_argument("--key", type=Path, help="ký bằng khóa trong tệp này (khóa dự phòng)")
    parser.add_argument("--originals", type=Path, default=corpus.ROOT / corpus.SOURCES, help="thư mục có tệp gốc của các nguồn quy chế")
    args = parser.parse_args()
    WORK.mkdir(exist_ok=True)
    if args.what == "keys":
        new_keys()
    elif args.what == "check":
        check()
    else:
        release(args.what, args.key, args.originals)


if __name__ == "__main__":
    main()
