"""Files and folders that hold keys or passwords: the agent never lists, reads or changes them, whatever the folder."""
from __future__ import annotations

import re
import unicodedata

_FOLDERS = {".git", ".ssh", ".aws", ".gnupg", ".azure", ".kube", ".docker", ".gcloud", ".password-store"}
_DATA = r"json|ya?ml|toml|ini|txt|csv|xlsx?|docx?|bin|db|xml|properties|cfg|conf|bak"
_FILE = re.compile(
    r"\.env(?:\..+)?|.+\.env"
    r"|.+\.(?:pem|key|pfx|p12|p8|ppk|kdbx?|jks|keystore|ovpn|rdp|gpg)"
    r"|id_(?:rsa|dsa|ecdsa|ed25519)(?:[._-].*)?"
    r"|[._]netrc|\.npmrc|\.pypirc|\.pgpass|\.git-credentials|\.htpasswd|known_hosts|authorized_keys"
    r"|(?:credentials?|client_secrets?|service[_-]?account|secrets?|tokens?|passwords?|passwd|m[aậ]t[ _-]?kh[aẩ]u)"
    rf"(?:(?:[._ -].*)?\.(?:{_DATA}))?", re.IGNORECASE)
_SAMPLE = re.compile(r"\.env\.(?:example|sample|template|dist)", re.IGNORECASE)
_KEY_TEXT = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY")


def folder(name: str) -> bool:
    return name.lower() in _FOLDERS


def file(name: str) -> bool:
    name = unicodedata.normalize("NFC", name)  # a Mac writes "ậ" as three characters
    return bool(_FILE.fullmatch(name)) and not _SAMPLE.fullmatch(name)


def text(content: str) -> bool:
    """The text has a private key in it, whatever the file is called."""
    return bool(_KEY_TEXT.search(content))
