"""OAuth client settings (client id and secret) that the student adds from the app instead of copying files by hand.

Google Calendar and Gmail each need an OAuth client the student creates once in Google Cloud Console. The
setup pages upload it here: the content is checked (type, id, secret, the exact redirect URI this app uses), only the
fields the app needs are kept, and they are saved encrypted for the current Windows user (``local_secrets``, DPAPI)
next to the old plain file: ``data/google-calendar-client.json`` -> ``data/google-calendar-client.bin``.

Reading prefers the encrypted file and still accepts the plain JSON file written by hand (docs/google_calendar.md,
docs/student_mail.md). Saving an upload renames a plain file to ``*.json.old`` so only one source remains.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.core import local_secrets

MAX_CONFIG_CHARS = 20_000
GOOGLE_CLIENT_ID = re.compile(r"[A-Za-z0-9._-]{1,200}\.apps\.googleusercontent\.com")
SECRET = re.compile(r"[\x21-\x7e]{1,300}")  # printable, no spaces


class ClientConfigError(ValueError):
    """A Vietnamese message that tells the student what to fix."""


def encrypted_path(path: Path) -> Path:
    return path.with_suffix(".bin")


def exists(path: Path) -> bool:
    return encrypted_path(path).is_file() or path.is_file()


def load(path: Path) -> dict | None:
    """The saved settings: the encrypted upload first, else the plain JSON file; None when neither is readable."""
    if encrypted_path(path).is_file():
        value = local_secrets.load(encrypted_path(path))
        if isinstance(value, dict):
            return value
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def save(path: Path, value: dict) -> None:
    """Store encrypted; a hand-written plain file is kept as ``*.json.old`` so it no longer competes."""
    local_secrets.save(encrypted_path(path), value)
    if path.is_file():
        path.replace(path.with_name(path.name + ".old"))


def _size_ok(config: object) -> dict:
    if not isinstance(config, dict):
        raise ClientConfigError("Tệp không đúng định dạng: cần tệp JSON của OAuth client.")
    if len(json.dumps(config, ensure_ascii=False)) > MAX_CONFIG_CHARS:
        raise ClientConfigError("Tệp quá lớn so với một tệp OAuth client.")
    return config


def _secret(value: object, where: str) -> str:
    if not isinstance(value, str) or not SECRET.fullmatch(value.strip()):
        raise ClientConfigError(f"Thiếu client secret hợp lệ trong {where}.")
    return value.strip()


def google_client(config: object, redirect_uri: str, *, allow_installed: bool = False) -> dict:
    """Check a client JSON downloaded from Google Cloud Console; returns ``{"web"|"installed": {id, secret}}``."""
    config = _size_ok(config)
    kind = "web" if isinstance(config.get("web"), dict) else "installed" if isinstance(config.get("installed"), dict) else ""
    if not kind:
        raise ClientConfigError("Đây không phải tệp OAuth client của Google. Trong Google Cloud Console, mở Clients, "
                                "chọn client rồi bấm Download JSON.")
    if kind == "installed" and not allow_installed:
        raise ClientConfigError("Tệp này là client loại Desktop app. Hãy tạo OAuth client loại Web application "
                                f"với Authorized redirect URI {redirect_uri} rồi tải lại JSON.")
    client = config[kind]
    client_id = client.get("client_id")
    if not isinstance(client_id, str) or not GOOGLE_CLIENT_ID.fullmatch(client_id.strip()):
        raise ClientConfigError("Client ID trong tệp không đúng dạng của Google (…apps.googleusercontent.com).")
    secret = _secret(client.get("client_secret"), "tệp của Google")
    if kind == "web":
        uris = client.get("redirect_uris")
        if not isinstance(uris, list) or redirect_uri not in [str(uri).strip() for uri in uris]:
            raise ClientConfigError(f"Client này chưa có Authorized redirect URI {redirect_uri}. Thêm đúng địa chỉ đó "
                                    "trong Google Cloud Console, lưu, rồi tải lại tệp JSON.")
    return {kind: {"client_id": client_id.strip(), "client_secret": secret}}

