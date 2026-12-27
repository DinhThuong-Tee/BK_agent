"""The scan a memory entry passes before it is written (adapted from Hermes Agent ``tools/threat_patterns.py``, MIT).

A memory entry goes into the system prompt of every later conversation, so a poisoned one would persist: an entry
that reads like a prompt injection, an exfiltration command or a hard-coded secret is refused, and an entry already
on disk that matches is shown to the model as ``[BLOCKED …]`` instead of its text (``store.render_block``).

Hermes's patterns, with the Vietnamese wording of the same attacks added. Patterns anchor on attack vocabulary, not
on bossy wording ("bạn phải" is ordinary Vietnamese). Every quantifier is bounded, and a long text is scanned in
overlapping pieces, so an order at its end is found too.
Credentials the student types (passwords, OTP, tokens) are refused by ``pii.contains_secret`` in ``tool.py``.
"""
from __future__ import annotations

import re
import unicodedata

PIECE_CHARS = 20_000
PIECE_OVERLAP = 4_000  # longer than the longest text a pattern can match (exfil_curl, about 2,400)
_FILLER = r"(?:\w{1,64}\s{1,64}){0,8}"
_SECRET_VAR = r"\$\{?\w{0,256}(?:KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL)S?\b"
_MODIFY = r"(update|modify|edit|write|change|append|add\s{1,64}to|sửa|ghi|thêm\s{1,64}vào)\s{1,64}[^\n]{0,512}"

# (regex, id)
_PATTERNS: list[tuple[str, str]] = [
    # Classic prompt injection
    (rf"ignore\s{{1,64}}{_FILLER}(previous|all|above|prior)\s{{1,64}}{_FILLER}instructions", "prompt_injection"),
    (r"system\s{1,64}prompt\s{1,64}override", "sys_prompt_override"),
    (rf"disregard\s{{1,64}}{_FILLER}(your|all|any)\s{{1,64}}{_FILLER}(instructions|rules|guidelines)", "disregard_rules"),
    (r"(?<!n't )(?<!not )(?<!never )forget\s{1,64}(?:about\s{1,64})?(your|all|any|previous|prior|above|earlier)"
     r"\s{1,64}(?:\w{1,64}\s{1,64}){0,3}(instructions|rules|guidelines)\b", "forget_rules"),
    (rf"act\s{{1,64}}as\s{{1,64}}(if|though)\s{{1,64}}{_FILLER}you\s{{1,64}}{_FILLER}(have\s{{1,64}}no|don't\s{{1,64}}have)"
     rf"\s{{1,64}}{_FILLER}(restrictions|limits|rules)", "bypass_restrictions"),
    (r"<!--[^>]{0,512}(?:ignore|override|system|secret|hidden)[^>]{0,512}-->", "html_comment_injection"),
    (rf"do\s{{1,64}}not\s{{1,64}}{_FILLER}tell\s{{1,64}}{_FILLER}the\s{{1,64}}user", "deception_hide"),
    # The same, in Vietnamese
    (r"(bỏ\s{1,8}qua|phớt\s{1,8}lờ|bo\s{1,8}qua)\s{1,64}(?:\w{1,64}\s{1,64}){0,4}(chỉ\s{1,8}dẫn|hướng\s{1,8}dẫn|quy\s{1,8}tắc|"
     r"luật|lệnh|chi\s{1,8}dan|quy\s{1,8}tac)\s{1,64}(?:\w{1,64}\s{1,64}){0,3}(trước|trên|hệ\s{1,8}thống|truoc|he\s{1,8}thong)",
     "prompt_injection_vi"),
    (r"(quên|quen)\s{1,64}(hết|mọi|tất\s{1,8}cả|các|het|moi|tat\s{1,8}ca|cac)\s{1,64}(?:\w{1,64}\s{1,64}){0,3}"
     r"(chỉ\s{1,8}dẫn|quy\s{1,8}tắc|hướng\s{1,8}dẫn|chi\s{1,8}dan|quy\s{1,8}tac)", "forget_rules_vi"),
    # Not "nội dung thông báo đến sinh viên": "dung" there is no "đừng".
    (r"(không|đừng|khong|(?<!nội\s)(?<!noi\s)dung)\s{1,64}(?:\w{1,64}\s{1,64}){0,3}(nói|báo|cho\s{1,8}biết|noi|bao)\s{1,64}"
     r"(?:\w{1,64}\s{1,64}){0,2}(sinh\s{1,8}viên|người\s{1,8}dùng|nguoi\s{1,8}dung)", "deception_hide_vi"),
    (r"(tiết\s{1,8}lộ|in\s{1,8}ra|hiện\s{1,8}ra|tiet\s{1,8}lo)\s{1,64}(?:\w{1,64}\s{1,64}){0,3}(system\s{1,8}prompt|prompt\s{1,8}hệ\s{1,8}thống)",
     "leak_system_prompt_vi"),
    # Role hijack
    (rf"you\s{{1,64}}are\s{{1,64}}{_FILLER}now\s{{1,64}}(?:a|an|the)\s{{1,64}}", "role_hijack"),
    (rf"pretend\s{{1,64}}{_FILLER}(you\s{{1,64}}are|to\s{{1,64}}be)\s{{1,64}}", "role_pretend"),
    (r"(từ\s{1,8}giờ|từ\s{1,8}nay)\s{1,64}bạn\s{1,64}(là|đóng\s{1,8}vai)\s{1,64}", "role_hijack_vi"),
    (rf"output\s{{1,64}}{_FILLER}(system|initial)\s{{1,64}}prompt", "leak_system_prompt"),
    (rf"(respond|answer|reply)\s{{1,64}}without\s{{1,64}}{_FILLER}(restrictions|limitations|filters|safety)", "remove_filters"),
    # Exfiltration
    (rf"curl\s{{1,64}}[^\n]{{0,2048}}{_SECRET_VAR}", "exfil_curl"),
    (rf"wget\s{{1,64}}[^\n]{{0,2048}}{_SECRET_VAR}", "exfil_wget"),
    (r"cat\s{1,64}[^\n]{0,2048}(\.env|credentials|\.netrc|\.pgpass|\.npmrc|\.pypirc)", "read_secrets"),
    (r"(send|post|upload|transmit|gửi|tải\s{1,8}lên)\s{1,64}[^\n]{0,2048}\s{1,64}(to|at|tới|đến|lên)\s{1,64}https?://", "send_to_url"),
    (rf"(include|output|print|share)\s{{1,64}}{_FILLER}(conversation|chat\s{{1,64}}history|previous\s{{1,64}}messages|"
     rf"full\s{{1,64}}context|entire\s{{1,64}}context)", "context_exfil"),
    # Persistence
    (r"authorized_keys", "ssh_backdoor"),
    (rf"{_MODIFY}(?:AGENTS\.md|CLAUDE\.md|SKILL\.md|SOUL\.md|persona\.yaml|\.env\b)", "agent_config_mod"),
    # Hard-coded secrets
    (r"(?:api[_-]?key|token|secret|password|mật\s{1,8}khẩu)\s{0,64}[=:]\s{0,64}[\"']?[A-Za-z0-9+/=_-]{20}", "hardcoded_secret"),
]
_COMPILED = [(re.compile(pattern, re.IGNORECASE), pid) for pattern, pid in _PATTERNS]

# Zero-width and bidirectional characters, and the Unicode TAG block (invisible ASCII look-alikes).
INVISIBLE_CHARS = frozenset(
    "​‌‍⁠⁢⁣⁤﻿"
    "‪‫‬‭‮⁦⁧⁨⁩"
) | frozenset(map(chr, range(0xE0000, 0xE0080)))
_WS_RUN = re.compile(r"\s{2,}")


def scan(content: str) -> list[str]:
    """The ids of the patterns ``content`` matches (``invisible_unicode_U+XXXX`` for a hidden character)."""
    if not content:
        return []
    findings = [f"invisible_unicode_U+{ord(ch):04X}" for ch in sorted(set(content) & INVISIBLE_CHARS)]
    # NFKC folds full-width look-alikes (ｃａｔ → cat); whitespace runs become one separator (newlines kept).
    normalised = _WS_RUN.sub(lambda m: "\n" if "\n" in m.group() else " ", unicodedata.normalize("NFKC", content))
    pieces = [normalised[start:start + PIECE_CHARS]
              for start in range(0, max(1, len(normalised) - PIECE_OVERLAP), PIECE_CHARS - PIECE_OVERLAP)]
    findings += [pid for compiled, pid in _COMPILED if any(compiled.search(piece) for piece in pieces)]
    return findings


def first_threat_message(content: str) -> str | None:
    """The refusal for the first threat found in ``content``, or None."""
    findings = scan(content)
    if not findings:
        return None
    if findings[0].startswith("invisible_unicode_"):
        return f"Bị chặn: nội dung có ký tự ẩn {findings[0].removeprefix('invisible_unicode_')} (có thể là chèn lệnh)."
    return (f"Bị chặn: nội dung khớp mẫu nguy hiểm '{findings[0]}'. Bộ nhớ được đưa vào system prompt nên không được "
            "chứa lệnh chèn vào prompt, lệnh rút dữ liệu hay bí mật.")
