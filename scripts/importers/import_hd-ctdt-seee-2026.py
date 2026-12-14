"""Import the undergraduate programmes of Trường Điện - Điện tử from its programme pages (fetch_seee_ctdt.py).

Per programme: an overview section (code, name, the khoa whose page links the programme, description, start year,
duration, credits, version, accreditation, PLOs in Vietnamese), then one table per knowledge block or
specialisation module: course code, name (English name in brackets), credit load as printed ("4(3-2-0-8)") and the
standard semester, read from the cells the page colours (class "g on"). Text is taken from the page markup; every
number in a section is asserted to be on that page.
"""

from pathlib import Path
import re
import sys
import unicodedata

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.fetch_seee_ctdt import KHOA, PROGRAMMES, SID
import hashlib
import json

from scripts.importers._vn_pdf import md_table, write_update

ROOT = Path(__file__).resolve().parents[2]
FILES = ROOT / "data/corpus_sources" / SID / "files"
LABEL = "Chương trình đào tạo Trường Điện - Điện tử (seee.hust.edu.vn)"


def page(name):
    soup = BeautifulSoup((FILES / f"{name}.html").read_bytes().decode("utf-8"), "html.parser")
    return soup.select_one("main#main")


def text(node):
    return unicodedata.normalize("NFC", " ".join(node.get_text(" ").split())) if node else ""


def khoa_of():
    owners = {}
    for slug in KHOA:
        box = page(f"khoa-{slug}")
        name = text(box.select_one("h1"))
        for a in box.find_all("a", href=True):
            m = re.fullmatch(r"/vi/dao-tao/([a-z0-9-]+)/", a["href"])
            if m and m[1] in PROGRAMMES:
                owners.setdefault(m[1], [])
                if name not in owners[m[1]]:
                    owners[m[1]].append(name)
    return owners


def course_row(tr):
    code = text(tr.select_one("td.t-ma"))
    cell = tr.select_one("td.t-ten")
    load = text(cell.select_one(".tc-tag"))
    english = text(cell.select_one(".t-en"))
    for span in cell.select(".tc-tag, .t-en"):
        span.extract()
    name = text(cell)
    if english:
        name += f" ({english})"
    terms = [str(i) for i, td in enumerate(tr.select("td.g"), 1) if "on" in td.get("class", [])]
    return [code, name, load or "—", ", ".join(terms) or "—"]


def block_label(table):
    details = table.find_parent("details")
    if details is not None:
        return " · ".join(text(s) for s in details.select("summary > span") if text(s))
    panel = table.find_parent("div", class_="mpanel")
    group = panel.find_parent("div", class_="mgroup")
    tab = group.select_one(f'button[data-mtab="{panel["data-mpanel"]}"]')
    return f"{text(group.select_one('.mtitle'))}: {text(tab)} · {text(panel.select_one('.mtotal'))}"


def programme_sections(slug, owners):
    box = page(f"programme-{slug}")
    page_text = text(box)  # before course_row() detaches the name spans
    head = [text(s) for s in box.select(".hero-head > *") if text(s)]
    code, title = head[0], head[-1]
    lines = [f"Mã chương trình: {code}. Tên: {title}. "
             f"Khoa quản lý (theo trang khoa của Trường Điện - Điện tử): {', '.join(owners.get(slug, ['—']))}."]
    lines += [text(p) for p in box.select(".hero-body p") if text(p)]
    stamp = box.select_one(".kd-stamp")
    if stamp:
        lines.append(text(stamp))
    lines += [" ".join(text(x) for x in info.find_all(recursive=False)) for info in box.select(".info")]
    plos = []
    for body in box.select(".plo-body"):
        parts = [text(p) for p in body.find_all(["p", "div", "span"], recursive=False) if text(p)]
        if parts:
            plos.append("- " + parts[0])  # the Vietnamese statement; the English one follows on the page
    overview = "\n".join(lines) + ("\n\nChuẩn đầu ra chương trình (PLO), phần tiếng Việt:\n" + "\n".join(plos) if plos else "")
    sections = [f"## {code} {title}: tổng quan, khoa quản lý, tín chỉ, chuẩn đầu ra — {LABEL}\n\n{overview}"]
    for table in box.select("table.hp-table"):
        label = block_label(table)
        if re.match(r"Giáo dục (?:Quốc phòng|thể chất)", label):
            # The same GDQP-AN / GDTC rows in every programme drowned the GDQP regulations (corpus questions
            # gdqp-1, gdqp-3); those courses are covered by their own rules in the corpus.
            continue
        rows = [course_row(tr) for tr in table.select("tbody tr")]
        if not rows:
            continue
        sections.append(f"## {code} {title}: học phần khối {label} — {LABEL}\n\n"
                        + md_table(["Mã học phần", "Học phần", "Khối lượng", "Học kỳ chuẩn"], rows)
                        + "\n\nChú giải: \"—\" ở cột Học kỳ chuẩn là trang không tô ô học kỳ nào (thường là học phần tự chọn); "
                          "\"—\" ở cột Khối lượng là trang không ghi khối lượng.")
    for section in sections:
        for line in section.splitlines():
            if line.startswith("## "):
                continue
            for number in re.findall(r"\d+(?:[.,]\d+)*", line):
                assert number in page_text, (slug, number, line[:80])
    return code, sections


def main():
    meta = json.loads((ROOT / "data/corpus_sources" / SID / "meta.json").read_text(encoding="utf-8"))
    for name, info in meta["pages"].items():  # the saved pages are the ones meta.json describes
        assert hashlib.sha256((FILES / f"{name}.html").read_bytes()).hexdigest() == info["sha256"], name
    owners = khoa_of()
    sections, done = [], []
    for slug in PROGRAMMES:
        code, parts = programme_sections(slug, owners)
        sections += parts
        done.append(f"{code}: {len(parts)} mục")
    front = {
        "source_id": SID,
        "title": "Chương trình đào tạo đại học của Trường Điện - Điện tử (trang chương trình)",
        "doc_type": "huong_dan", "decision_number": None, "issued_on": None, "effective_from": None,
        "supersedes": [], "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc"], "cohorts": None, "programs": None},
        "source_url": meta["url"], "linked_from": None, "retrieved_on": meta["retrieved_on"],
        "verification": "trang_web",
        "scope": "14 trang chương trình (/vi/dao-tao/<mã>/) và 4 trang khoa của seee.hust.edu.vn; trang ghi \"Phiên bản 2023\" "
                 "nhưng không ghi khóa áp dụng. Trường không đăng PDF quyển chương trình.",
    }
    write_update(SID, "07_chuong_trinh", front, sections)
    print(f"{SID}: {len(sections)} sections; " + "; ".join(done))


if __name__ == "__main__":
    main()
