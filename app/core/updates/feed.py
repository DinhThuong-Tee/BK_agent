"""What the owner offers now: ``latest.json`` on the project's download page, written by scripts/release/publish.py.

    {"signed": "<JSON text>", "signatures": ["<base64>"]}

The text inside is signed with Ed25519. The keys that may sign, the owner's and a spare one, came with the app in
release.json, beside the address of this file. So nothing on the way, the download page included, can offer what the owner
did not sign. Every app that is out there reads this file: add to it, never change what is in it.

The app asks for one public file and says nothing about the student.
"""
from __future__ import annotations

import base64
import json

from pydantic import BaseModel, Field, ValidationError

from app.core.paths import VERSION

MAX_BYTES = 100_000
SECONDS = 20


class Untrusted(ValueError):
    """Not signed by the owner, or not readable."""


class Offer(BaseModel):
    version: str = Field(pattern=f"^{VERSION.pattern}$")
    url: str
    size: int = Field(gt=0)
    sha256: str = Field(pattern="^[0-9a-f]{64}$")
    notes: str = Field(default="", max_length=4000)  # what is new, for the student
    needs_app: str = "0"  # regulations: the first version of the app that can read them


class Feed(BaseModel):
    app: Offer | None = None
    corpus: Offer | None = None


def _signed_by(key: str, signature: bytes, text: bytes) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(key)).verify(signature, text)
        return True
    except (InvalidSignature, ValueError):
        return False


def read(raw: bytes, keys: list[str]) -> Feed:
    """Nothing of the text is looked at before one of ``keys`` fits one of its signatures."""
    try:
        outer = json.loads(raw)
        text = outer["signed"].encode("utf-8")
        signatures = [base64.b64decode(signature) for signature in outer["signatures"]]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Untrusted("not a signed feed") from None
    if not any(_signed_by(key, signature, text) for key in keys for signature in signatures):
        raise Untrusted("no signature of the owner")
    try:
        return Feed.model_validate_json(text)
    except ValidationError as error:
        raise Untrusted(f"signed, but not as this version reads it: {error.error_count()} errors") from None


def fetch(url: str, keys: list[str]) -> Feed:
    """httpx.HTTPError when it cannot be reached now, Untrusted when what comes is not the owner's."""
    import httpx  # not needed to open the app

    with httpx.stream("GET", url, headers={"User-Agent": "BK-Agent"}, follow_redirects=True, timeout=SECONDS) as answer:
        if answer.status_code != 200:
            raise httpx.HTTPError(f"answered {answer.status_code}")
        raw = b""
        for chunk in answer.iter_bytes():
            raw += chunk
            if len(raw) > MAX_BYTES:
                raise Untrusted("far too long")
    return read(raw, keys)
