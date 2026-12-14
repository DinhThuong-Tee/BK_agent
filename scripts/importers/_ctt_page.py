"""Shared helpers for importers of ctt.hust.edu.vn article pages (DisplayBaiViet).

Pages are fetched by scripts/fetch_ctt_pages.py. These pages carry no posting date, so every
import is validity "chua_xac_nhan_hieu_luc", issued_on null, and the year in the source_id is
the year the page was retrieved (stated in scope and verify.md). Section bodies are cut
verbatim from extracted.txt between two marker lines, so the clean text cannot drift from
the page.
"""

from pathlib import Path
import re
from urllib.parse import quote

from scripts.importers._vn_pdf import load_meta

ROOT = Path(__file__).resolve().parents[2]


def page_lines(source_id: str) -> list[str]:
    text = (ROOT / "data/corpus_sources" / source_id / "extracted.txt").read_text(encoding="utf-8")
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def cut(lines: list[str], first: str, last: str) -> list[str]:
    """Lines from the one starting with `first` through the one starting with `last` (verbatim)."""
    starts = [i for i, line in enumerate(lines) if line.startswith(first)]
    assert len(starts) == 1, (first, starts)
    ends = [i for i, line in enumerate(lines) if line.startswith(last) and i >= starts[0]]
    assert ends, last
    return lines[starts[0]:ends[0] + 1]


def join_parens(lines: list[str]) -> list[str]:
    """Re-join link fragments split by the HTML: "…vào điểm sai", "(", "Biểu mẫu xem tại đây", ")"."""
    out = []
    for line in lines:
        if out and (line in ("(", ")") or out[-1].endswith("(")):
            out[-1] = (out[-1] + (" " if line == "(" else "") + line).replace("( ", "(")
        else:
            out.append(line)
    return out


def tidy(lines: list[str]) -> list[str]:
    """Join fragments the HTML split into separate lines: a line that is only an opening mark
    ("“", "1-", "2 -", "(") is joined to the next; a line starting with ":", "”" or ")" — or a
    bare URL after an opening quote — is joined to the previous one. Words are not changed."""
    out, carry = [], ""
    for line in lines:
        if re.fullmatch(r"“|\(|\d\s*-", line):
            carry += line + " "
            continue
        line = (carry + line).replace("“ ", "“").replace("( ", "(")
        carry = ""
        if out and (line[0] in ":”)" or out[-1].endswith("“")):
            out[-1] = (out[-1] + ("" if line[0] in ":”)" or out[-1].endswith("“") else " ") + line)
        else:
            out.append(line)
    return out


def join_bare_links(lines: list[str]) -> list[str]:
    """Join a line that is only a URL or e-mail address to the previous line, and a following
    "-->" menu path to it ("Sinh viên đăng nhập trang", "https://…", "--> Kết quả…"). Words unchanged."""
    out = []
    for line in lines:
        bare = re.fullmatch(r"(?:https?://\S+|[\w.]+@[\w.]+)", line)
        if out and (bare or line.startswith("-->")):
            out[-1] = out[-1].rstrip() + " " + line
        else:
            out.append(line)
    return out


def section(heading: str, label: str, lines: list[str], note: str) -> str:
    # A line without closing punctuation (a title such as "Hướng dẫn thủ tục …") is followed by a
    # blank line so it reads as its own paragraph, not as a PDF line wrapped into the next one.
    body = "".join(line + ("\n" if re.search(r"[.:;!?)”]$", line) or line.startswith(("-", "+", "|")) else "\n\n")
                   for line in lines).strip()
    return f"## {heading} — {label}\n\n{body}\n\nGhi chú biên tập: {note}"


def url(href: str) -> str:
    """Percent-encode spaces etc. so Markdown links stay valid; keeps existing %XX escapes."""
    return quote(href, safe=":/?#[]@!$&'()*+,;=%-._~")


def link_rows(meta: dict, wanted: list[str]) -> list[list[str]]:
    """[link text, url] for each wanted link text (first match on the page)."""
    rows = []
    for text in wanted:
        hits = [l["href"] for l in meta["links"] if l["text"] == text]
        assert hits, text
        rows.append([text, url(hits[0])])
    return rows


def front(source_id: str, meta: dict, title: str, cohorts, programs, scope: str,
          verification: str = "trang_web", doc_type: str = "huong_dan") -> dict:
    return {
        "source_id": source_id,
        "title": title,
        "doc_type": doc_type,
        "decision_number": None,
        "issued_on": None,
        "effective_from": None,
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc"], "cohorts": cohorts, "programs": programs},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": verification,
        "scope": scope + " Trang không ghi ngày đăng; năm 2026 trong source_id là năm truy cập.",
    }


def load(source_id: str):
    meta, _ = load_meta(source_id)  # checks sha256 of source.html
    return meta, page_lines(source_id)


UNDATED = "trang ctt.hust.edu.vn không ghi ngày đăng, chưa xác nhận còn hiệu lực năm 2026"


def check_numbers(sections: list[str], lines: list[str]) -> None:
    """Every number in the section bodies (outside headings and editorial notes) is on the page."""
    page = " ".join(lines)
    for text in sections:
        for line in text.splitlines():
            if line.startswith(("## ", "Ghi chú biên tập:", "|")):
                continue
            for number in re.findall(r"\d+(?:[./]\d+)*", line):
                assert number in page, (number, line)
