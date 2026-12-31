"""The digest that ties a student's confirmation to the draft they saw (app/agent/confirmations.py). No I/O."""
from __future__ import annotations

import hashlib
import json


def hash_payload(payload: dict) -> str:
    """Return a stable digest for the exact action payload shown for approval."""
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()
