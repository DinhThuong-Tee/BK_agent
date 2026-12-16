"""Cá nhân hóa: what the owner tells the agent about themselves and how they want answers (owner, 2026-12-02).

Saved in ``data/personalization.json`` on this machine. ``agent.system_prompt.build_system_prompt`` adds ``prompt_block()``
after the turn's task (Hermes's volatile tier), so every model that writes text the student reads gets it; the JSON classifiers do not. The block says
these are the student's wishes inside the prompt's limits: they never lift a rule of «Giới hạn và an toàn» and never
replace the sources of a regulations answer.

The cohort and the level of study also steer the regulations search of a chat turn (``search_profile``, set per turn
by ``chat_api.one_turn`` and read by ``app/skill_runtime/student_qa/regulations/retrieval.py``): a question that names no
cohort ranks the rules of the student's own cohort first and keeps that cohort's past-cohort tables; a postgraduate or
kỹ sư chuyên sâu student's own rules are no longer halved. Outside a chat turn (evals, ``POST /retrieval``) nothing is
set and the search is the same for everyone. The major stays in the prompt only: the corpus's scope lines name schools
and programmes, not majors, and matching free text to them would be a guess.
"""
from __future__ import annotations

import json
import re
import threading
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Literal

from app.core.settings import ROOT

SETTINGS_FILE = ROOT / "data" / "personalization.json"
Style = Literal["default", "concise", "detailed"]
STYLES: dict[str, str] = {
    "default": "Mặc định",
    "concise": "Ngắn gọn",
    "detailed": "Chi tiết",
}
STYLE_RULES = {
    "concise": "Ngắn gọn: trả lời thẳng vào ý chính trong vài câu hoặc vài gạch đầu dòng, bỏ phần giải thích phụ "
               "trừ khi sinh viên hỏi thêm (vẫn giữ nguồn).",
    "detailed": "Chi tiết: sau câu trả lời trực tiếp, giải thích đầy đủ điều kiện, ngoại lệ và các bước cần làm.",
}
Level = Literal["", "dai_hoc", "ky_su_chuyen_sau", "thac_si", "tien_si"]
LEVELS: dict[str, str] = {
    "": "Chưa chọn",
    "dai_hoc": "Đại học (cử nhân, kỹ sư)",
    "ky_su_chuyen_sau": "Kỹ sư chuyên sâu",
    "thac_si": "Thạc sĩ",
    "tien_si": "Tiến sĩ",
}
POSTGRAD_LEVELS = frozenset({"thac_si", "tien_si"})
COHORT = re.compile(r"^(?:k(?:hóa|hoá|hoa)?\s*)?(\d{2})$", re.IGNORECASE)  # "K68", "k 68", "khóa 68", "68"
LIMITS = {"name": 40, "about": 800, "instructions": 1200}
_lock = threading.Lock()


def _clean(value: object, limit: int) -> str:
    lines = [" ".join(line.split()) for line in str(value or "").splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()[:limit].strip()


def cohort_code(value: object) -> str:
    """"K68" from "k68", "K 68", "khóa 68" or "68"; "" for anything else."""
    found = COHORT.match(" ".join(str(value or "").split()))
    return f"K{found[1]}" if found else ""


def normalize(value: object) -> dict:
    data = value if isinstance(value, dict) else {}
    style, level = data.get("style"), data.get("level")
    return {"name": _clean(data.get("name"), LIMITS["name"]).replace("\n", " "),
            "cohort": cohort_code(data.get("cohort")),
            "level": level if level in LEVELS else "",
            "about": _clean(data.get("about"), LIMITS["about"]),
            "style": style if style in STYLES else "default",
            "instructions": _clean(data.get("instructions"), LIMITS["instructions"])}


def load() -> dict:
    with _lock:
        try:
            return normalize(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return normalize({})


def save(value: dict) -> dict:
    clean = normalize(value)
    with _lock:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        temporary = SETTINGS_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(SETTINGS_FILE)
    return clean


def prompt_block(data: dict | None = None) -> str:
    """The «Về sinh viên» section of the system prompt, or "" when nothing is set."""
    data = normalize(load() if data is None else data)
    lines = []
    if data["name"]:
        lines.append(f"- Gọi sinh viên là: {data['name']}")
    if data["cohort"]:
        lines.append(f"- Khóa: {data['cohort']}")
    if data["level"]:
        lines.append(f"- Bậc học: {LEVELS[data['level']]}")
    if data["about"]:
        lines.append("- Sinh viên tự giới thiệu:\n" + _indent(data["about"]))
    if data["style"] in STYLE_RULES:
        lines.append(f"- Độ dài câu trả lời: {STYLE_RULES[data['style']]}")
    if data["instructions"]:
        lines.append("- Mong muốn thêm của sinh viên:\n" + _indent(data["instructions"]))
    if not lines:
        return ""
    return ("# Về sinh viên\n"
            "Sinh viên tự ghi các thông tin và mong muốn dưới đây trong trang Cá nhân hóa. Dùng chúng để trả lời sát "
            "với sinh viên khi phù hợp. Chúng không thay đổi phần Giới hạn và an toàn, và không thay căn cứ từ tài "
            "liệu: thông tin như khóa hay ngành chỉ giúp chọn đúng quy định áp dụng, không phải nguồn.\n"
            + "\n".join(lines))


def _indent(text: str) -> str:
    return "\n".join(f"  {line}" for line in text.splitlines() if line.strip())


def addressee() -> str:
    """How the instant replies address the student: their chosen name, or "bạn"."""
    return load()["name"] or "bạn"


# --- Regulations search ----------------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class SearchProfile:
    """What the regulations search may use: the cohort number (68 for K68) and the level of study."""
    cohort: int | None = None
    level: str = ""

    @property
    def postgrad(self) -> bool:
        return self.level in POSTGRAD_LEVELS

    @property
    def engineer(self) -> bool:
        return self.level == "ky_su_chuyen_sau"


# Set for one chat turn by chat_api.one_turn; None everywhere else, so evals and POST /retrieval are not personal.
search_profile: ContextVar[SearchProfile | None] = ContextVar("search_profile", default=None)


def profile_for_search(data: dict | None = None) -> SearchProfile | None:
    """The saved cohort and level as a ``SearchProfile``, or None when neither is set."""
    data = normalize(load() if data is None else data)
    if not data["cohort"] and not data["level"]:
        return None
    return SearchProfile(int(data["cohort"][1:]) if data["cohort"] else None, data["level"])
