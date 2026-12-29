"""Only what the owner signed is offered (app/core/updates/feed.py), as scripts/release/publish.py writes it."""
import base64
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.core.updates import feed
from scripts.release import publish
from tests.file_host import Host

MAIN, SPARE, OTHER = (Ed25519PrivateKey.from_private_bytes(bytes([number]) * 32) for number in (1, 2, 3))
KEYS = [publish._public(MAIN), publish._public(SPARE)]
OFFERS = feed.Feed(app=feed.Offer(version="1.1.0", url="https://example.org/a.exe", size=5, sha256="a" * 64, notes="- Nhanh hơn"))


@pytest.mark.parametrize("key", [MAIN, SPARE], ids=["main", "spare"])
def test_what_either_key_signed_is_read(key):
    assert feed.read(publish.sign(OFFERS, key), KEYS) == OFFERS


def changed(**parts):
    return json.dumps({**json.loads(publish.sign(OFFERS, MAIN)), **parts}).encode()


@pytest.mark.parametrize("raw", [
    publish.sign(OFFERS, OTHER),
    changed(signed=OFFERS.model_dump_json().replace("1.1.0", "1.2.0")),
    changed(signed=OFFERS.model_dump_json().replace("example.org", "evil.example")),
    changed(signatures=[]), changed(signatures=["????"]), changed(signatures="x"), changed(signed=None),
    b"<html>Wi-Fi sign in</html>", b"[]", b"",
], ids=["another key", "version changed", "address changed", "no signature", "not base64", "not a list", "no text", "a page", "a list", "empty"])
def test_anything_else_is_refused(raw):
    with pytest.raises(feed.Untrusted):
        feed.read(raw, KEYS)


def test_without_keys_nothing_is_trusted():
    with pytest.raises(feed.Untrusted):
        feed.read(publish.sign(OFFERS, MAIN), [])


def test_every_byte_of_the_text_counts():
    raw = json.loads(publish.sign(OFFERS, MAIN))
    for place in range(0, len(raw["signed"]), 7):
        text = raw["signed"][:place] + chr(ord(raw["signed"][place]) ^ 1) + raw["signed"][place + 1:]
        with pytest.raises(feed.Untrusted):
            feed.read(json.dumps({**raw, "signed": text}).encode(), KEYS)


@pytest.mark.parametrize("version", ["1.1", "2026.12.29", "1.1.0"])
def test_versions_the_app_can_compare(version):
    feed.Offer(version=version, url="x", size=1, sha256="0" * 64)


@pytest.mark.parametrize("fields", [{"version": "1.1-beta"}, {"version": "../../x"}, {"version": "1.1\n"}, {"size": 0}, {"sha256": "A" * 64}])
def test_a_signed_text_that_names_no_file_is_refused(fields):
    """The version is part of a file name."""
    text = json.dumps({"app": {**OFFERS.app.model_dump(), **fields}})
    signature = base64.b64encode(MAIN.sign(text.encode())).decode()
    with pytest.raises(feed.Untrusted):
        feed.read(json.dumps({"signed": text, "signatures": [signature]}).encode(), KEYS)


def test_a_later_version_may_add_to_the_text():
    text = json.dumps({**OFFERS.model_dump(), "skills": {"version": "3"}})
    signature = base64.b64encode(MAIN.sign(text.encode())).decode()
    assert feed.read(json.dumps({"signed": text, "signatures": [signature]}).encode(), KEYS) == OFFERS


def test_it_is_fetched_whole_or_not_at_all():
    host = Host({"latest.json": publish.sign(OFFERS, MAIN), "huge": b" " * (feed.MAX_BYTES + 1)})
    try:
        assert feed.fetch(host.url("latest.json"), KEYS) == OFFERS
        with pytest.raises(feed.Untrusted):
            feed.fetch(host.url("huge"), KEYS)
    finally:
        host.close()
