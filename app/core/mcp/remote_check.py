"""What the app accepts from an MCP server outside it (docs/mcp_servers.md «Bảo vệ»; owner, 2026-12-25).

Three checks, all rules, no model call:
- **the address** (``address_refusal``, ``resolved_refusal``): https only, and never a machine of the local network. The
  one exception is a server the student runs on this computer (``LOOPBACK``), which may use http but not one of the app's
  own ports. A name that resolves to a private address is refused before the first request. A name that changes its
  address after that check still meets TLS: a device of the local network has no certificate for that name.
- **the words** (``threat``): a tool's description and its schema go into the agent's prompt, so a tool whose text gives
  the model orders is listed on the MCP page with the reason and never offered to the agent.
- **the arguments** (``schema_refusal``, ``arguments_refusal``): checked against the tool's whole JSON Schema before the
  student sees the card. The schema is a stranger's: its regular expressions are not run (one can be written to never
  end) and a ``$ref`` to another address is never fetched.
"""
from __future__ import annotations

import ipaddress
import socket

from app.core.guardrails import UNTRUSTED_SKIP
from app.core.memory import threats

LOOPBACK = ("127.0.0.1", "localhost", "::1")
OWN_PORTS = {80, 8000, 8001}  # the app's page and API, and its own MCP server (mcp_servers)
MAX_DEPTH = 40
_NAMED_SCHEMAS = ("properties", "$defs", "definitions", "dependentSchemas")  # {name: schema}: a name is no keyword
_DATA = ("enum", "const", "default", "examples")
_PATTERNS = ("pattern", "patternProperties")

NOT_HTTPS = ("URL của MCP server phải bắt đầu bằng https:// (http:// chỉ dùng được cho server chạy trên chính máy này), "
             "ví dụ https://example.com/mcp.")
LOCAL_NETWORK = "MCP server không được trỏ vào mạng nội bộ hay địa chỉ riêng."
OWN = "Đây là chính BK-Agent; tool của app thêm bằng server bọc API, không qua URL."


def _public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])  # an IPv6 address may carry its interface: fe80::1%12
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_global and not ip.is_multicast


def is_address(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def address_refusal(scheme: str, host: str, port: int | None) -> str | None:
    """Why a server at this address is refused, from the URL alone, or None."""
    host = host.lower().rstrip(".")
    if host in LOOPBACK:
        return OWN if (port or (443 if scheme == "https" else 80)) in OWN_PORTS else None
    if scheme != "https":
        return NOT_HTTPS
    if host.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa")) or (is_address(host) and not _public(host)):
        return LOCAL_NETWORK
    return None


def resolved_refusal(host: str, port: int | None) -> str | None:
    """Why the addresses ``host`` resolves to are refused, or None (also when it does not resolve: the request itself
    then says so, and behind a proxy only the proxy may know the name)."""
    if host.lower().rstrip(".") in LOOPBACK:
        return None
    try:
        found = {item[4][0] for item in socket.getaddrinfo(host, port or 443, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError):
        return None
    return None if all(map(_public, found)) else LOCAL_NETWORK


def visible(text: str) -> str:
    """``text`` without the characters that do not show (they can hide an order from the student who reads it)."""
    return "".join(char for char in text if char not in threats.INVISIBLE_CHARS)


def _texts(value, depth: int = 0) -> list[str]:
    if depth > MAX_DEPTH:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for key, inner in value.items() for text in (str(key), *_texts(inner, depth + 1))]
    if isinstance(value, list):
        return [text for inner in value for text in _texts(inner, depth + 1)]
    return []


def threat(*values) -> str | None:
    """Why these words of a server (texts, or a schema with texts in it) are not shown to the agent, or None."""
    kinds = [kind for text in _texts(list(values)) for kind in threats.scan(text) if kind not in UNTRUSTED_SKIP]
    return "Mô tả có dấu hiệu chèn lệnh (" + ", ".join(dict.fromkeys(kinds)) + ")." if kinds else None


def _checkable(schema, depth: int = 0):
    """The schema without its regular expressions. An object that names keys by pattern accepts any other key then."""
    if depth > MAX_DEPTH:
        raise ValueError("schema lồng quá sâu")
    if isinstance(schema, list):
        return [_checkable(item, depth + 1) for item in schema]
    if not isinstance(schema, dict):
        return schema
    kept = {}
    for key, value in schema.items():
        if key in _PATTERNS:
            continue
        if key in _NAMED_SCHEMAS and isinstance(value, dict):
            kept[key] = {name: _checkable(inner, depth + 1) for name, inner in value.items()}
        else:
            kept[key] = value if key in _DATA else _checkable(value, depth + 1)
        if key in ("$ref", "$dynamicRef") and not str(value).startswith("#"):
            raise ValueError("schema trỏ tới địa chỉ khác")
    if "patternProperties" in schema:
        kept.pop("additionalProperties", None)
        kept.pop("unevaluatedProperties", None)
    return kept


def _validator(schema: dict):
    from jsonschema import Draft202012Validator  # imported where an outside tool is checked: not at the app's start
    from jsonschema.validators import validator_for
    from referencing import Registry

    kept = _checkable(schema)
    kind = validator_for(kept, default=Draft202012Validator)
    kind.check_schema(kept)
    return kind(kept, registry=Registry())  # an empty registry: nothing is ever fetched


def schema_refusal(schema: dict) -> str | None:
    """Why arguments could not be checked against this schema, or None."""
    try:
        _validator(schema)
    except Exception as failure:  # noqa: BLE001 - a stranger's schema may break the checker in any way
        return "Schema tham số không dùng được: " + (str(failure).splitlines() or [""])[0][:200]
    return None


def arguments_refusal(schema: dict, arguments: dict) -> str | None:
    """What is wrong with the arguments of a call, for the model to correct, or None."""
    try:
        errors = sorted(_validator(schema).iter_errors(arguments), key=lambda error: list(map(str, error.absolute_path)))
    except Exception:  # noqa: BLE001 - as above (a schema that refers to itself for ever)
        return "Không kiểm được tham số theo schema của tool này, nên app không gọi nó."
    if not errors:
        return None
    details = []
    for error in errors[:3]:
        where = ".".join(map(str, error.absolute_path))
        if error.validator == "required" and isinstance(error.instance, dict):
            missing = [str(name) for name in error.validator_value if name not in error.instance]
            text = "thiếu tham số bắt buộc " + ", ".join(missing)
        else:
            text = error.message[:200]
        details.append(f"{where}: {text}" if where else text)
    return "Tham số không khớp schema của tool: " + "; ".join(dict.fromkeys(details)) + "."
