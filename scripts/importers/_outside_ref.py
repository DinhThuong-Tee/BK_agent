"""Shared importer for owner-approved outside references (fetch_outside_refs.py): news, government and bank pages
outside *.hust.edu.vn, imported as reference (verification "nguon_ngoai", source id "tk-…").

Each spec section is (heading, [(first line, last line), …]): the article's lines from the one starting with `first`
through the one starting with `last`, verbatim, several cuts joined in order. Inline link targets the extractor
appended (" (https://…)") are dropped; with "rewrap" a line broken mid-sentence (a legal text laid out in short
lines) is joined to the next. Every number in a section must appear in the article. Each section ends with a note
naming the publisher and date and saying this is not a HUST page.
"""

from pathlib import Path
import hashlib
import json
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import cut
from scripts.importers._vn_pdf import write_update

ROOT = Path(__file__).resolve().parents[2]
LINK = re.compile(r" \(https?://[^)\s]+\)")

SPECS = {
    "tk-vay-von-hssv-qd50-2026": {
        "topic": "11_hoc_phi", "title": "QĐ 50/2026/QĐ-TTg vay vốn sinh viên (VietnamPlus)",
        "sections": [("Vay vốn sinh viên theo QĐ 50/2026 (từ 01/01/2027): đối tượng được vay, mức tối đa 8 triệu đồng/tháng, trả nợ",
                      [("Thủ tướng Chính phủ vừa ban hành", "Quyết định số 50/2026/QĐ-TTg thay thế")])],
        "note": "hiệu lực 01/01/2027; trước đó mức vay theo QĐ 05/2022/QĐ-TTg. Giấy xác nhận sinh viên: Ban Công tác sinh viên.",
        "must": ["8 triệu đồng/tháng", "1/1/2027", "12 tháng"],
    },
    "tk-lai-suat-vay-hssv-2025": {
        "topic": "11_hoc_phi", "title": "Lãi suất NHCSXH từ 01/12/2025 (Báo Thanh tra)",
        "sections": [("Lãi suất vay vốn sinh viên tại Ngân hàng Chính sách xã hội từ 01/12/2025: 6,24%/năm",
                      [("Tổng giám đốc NHCSXH thông báo", "Lãi suất cho vay hộ nghèo; cho vay học sinh"),
                       ("Mức lãi suất mới của các chương trình", "Mức lãi suất mới của các chương trình")])],
        "note": "từ 01/01/2027 lãi suất vay sinh viên bằng lãi suất hộ nghèo (QĐ 50/2026/QĐ-TTg).",
        "must": ["6,24%/năm", "1/12/2025"],
    },
    "tk-vay-von-stem-2025": {
        "topic": "11_hoc_phi", "title": "Vay vốn ngành STEM theo QĐ 29/2025/QĐ-TTg (Báo Đại biểu Nhân dân)",
        "sections": [("Vay vốn sinh viên ngành STEM: điều kiện học lực, tối đa 5 triệu đồng/tháng sinh hoạt phí, lãi 4,8%/năm",
                      [("Ngày 11.9, tại Trường Đại học Bách Khoa", "Đây là gói vay theo Quyết định số 29/2025"),
                       ("Chia sẻ tại buổi gặp mặt", "Chia sẻ tại buổi gặp mặt"),
                       ("Khoản vay được thiết kế", "NHCSXH thực hiện phương thức cho vay")])],
        "note": "tin buổi giới thiệu tại Đại học ngày 11/09/2025; chi tiết theo QĐ 29/2025/QĐ-TTg và Ngân hàng Chính sách xã hội.",
        "must": ["4,8%/năm", "5 triệu đồng/tháng", "500 triệu"],
    },
    "tk-tam-hoan-nvqs-sinh-vien-2026": {
        "topic": "16_ho_so_giay_to", "title": "Tạm hoãn gọi nhập ngũ của sinh viên (CafeF theo Tiền phong)",
        "sections": [
            ("Tạm hoãn nghĩa vụ quân sự khi đang học đại học: chỉ trong một khóa đào tạo, nợ môn hay lưu ban không được "
             "hoãn thêm, khóa học kéo dài thì làm đơn kèm xác nhận của trường",
             # the reader's question names a private person: only the heading and the ministry's answer are kept
             [("Còn nợ môn, giấy xác nhận sinh viên có đủ?", "Còn nợ môn, giấy xác nhận sinh viên có đủ?"),
              ("Về trường hợp này, cơ quan chức năng", "Hướng dẫn này dành cho trường hợp")]),
            ("Thôi cao đẳng để học đại học, độ tuổi gọi nhập ngũ đến 27 tuổi và bảo lưu kết quả học khi nhập ngũ",
             [("Thôi cao đẳng để vào đại học có được hoãn tiếp?", "Theo điểm b khoản 3 Điều 50")]),
        ],
        "note": "giải đáp của cơ quan chức năng Bộ Quốc phòng; thủ tục tại Trường hỏi Ban Công tác sinh viên.",
        "must": ["điểm g khoản 1 Điều 41", "27 tuổi"],
    },
    "tk-ai-thong-tu-49-2026": {
        "topic": "14_ky_luat", "title": "Thông tư 49/2026/TT-BGDĐT về dùng AI (Báo Gia Lai)",
        "sections": [("Dùng ChatGPT, AI trong học tập của sinh viên theo Thông tư 49/2026/TT-BGDĐT (từ 15/8/2026)",
                      [("(GLO)- Từ ngày 15-8", "Điều này đồng nghĩa việc sử dụng ChatGPT"),
                       ("Một điểm sinh viên cần đặc biệt lưu ý", "Ngoài ra, hệ thống quản lý học tập")])],
        "note": "quy định của Bộ GD&ĐT; quy định liêm chính của Đại học là QĐ 12333/QĐ-ĐHBK, chưa thấy quy định riêng về AI.",
        "must": ["49/2026/TT-BGDĐT", "15-8-2026"],
    },
    "tk-chi-phi-an-o-gdqp-2024": {
        "topic": "32_gdqp_gdtc", "title": "Chi phí ăn ở khi học GDQP-AN năm 2024 (Báo Đại biểu Nhân dân)",
        "sections": [("Chi phí ăn ở tập trung khi học GDQP-AN năm 2024: 1.630.000 đồng cho 2 tuần",
                      [("Theo quy định, tất cả sinh viên năm nhất", "Trung bình 1 ngày, nhà ăn"),
                       ("Trên cơ sở đó, Ban lãnh đạo Đại học Bách khoa Hà Nội đã chỉ đạo",
                        "Trên cơ sở đó, Ban lãnh đạo Đại học Bách khoa Hà Nội đã chỉ đạo")])],
        "note": "số liệu năm 2024; mức hiện hành hỏi Khoa GDQP-AN hoặc Ban Công tác sinh viên.",
        "must": ["1.630.000 đồng", "85.000 đồng/ngày"],
    },
    "tk-gia-ktx-2024": {
        "topic": "19_nha_o", "title": "Giá ký túc xá sinh viên Hà Nội năm 2024 (Báo Người Quan Sát)",
        "sections": [("Giá phòng ký túc xá Bách khoa năm 2024 theo báo",
                      [("Trong khi đó, phí ký túc xá tại các trường", "Trong khi đó, phí ký túc xá tại các trường")])],
        "note": "con số chung của báo, không tách loại phòng; giá hiện hành hỏi Trung tâm Dịch vụ và Hỗ trợ Bách khoa (B9-101, (0243) 869 2942).",
        "must": ["350.000 - 600.000 đồng/tháng"],
    },
    "tk-tro-cap-xa-hoi-vbhn05-2021": {
        "topic": "11_hoc_phi", "rewrap": True,
        "title": "VBHN 05/VBHN-BGDĐT về trợ cấp xã hội (caselaw.vn)",
        "sections": [("Trợ cấp xã hội cho sinh viên: đối tượng được hưởng, mức 100.000 hoặc 140.000 đồng/tháng",
                      [("Điều 2.", "khó khăn học tại các trường đào tạo công lập")])],
        "note": "văn bản quốc gia hợp nhất QĐ 1121/1997/QĐ-TTg và các quyết định sửa đổi. Hồ sơ tại Trường hỏi Ban "
                "Công tác sinh viên.",
        "must": ["100.000 đồng/tháng", "140.000 đồng/người/tháng", "12 tháng"],
    },
}


def rewrap(lines):
    out = []
    for line in lines:
        if out and not re.search(r"[.:;!?\]]$", out[-1]) and not re.match(r"(?:\d+\.\s|Điều \d+)", line):
            out[-1] = f"{out[-1]} {line}"
        else:
            out.append(line)
    return out


def main(sid: str) -> None:
    spec = SPECS[sid]
    folder = ROOT / "data/corpus_sources" / sid
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert hashlib.sha256((folder / "source.html").read_bytes()).hexdigest() == meta["sha256"], sid
    lines = [unicodedata.normalize("NFC", l) for l in (folder / "extracted.txt").read_text(encoding="utf-8").splitlines()]
    flat = " ".join(" ".join(lines).split())
    stated = f"{meta['publisher']}, đăng {meta['published_on']}"
    sections = []
    for heading, cuts in spec["sections"]:
        body = [LINK.sub("", line) for first, last in cuts for line in cut(lines, first, last)]
        if spec.get("rewrap"):
            body = rewrap(body)
        text = "\n\n".join(body)
        for number in re.findall(r"\d+(?:[.,]\d+)*", text):
            assert number in flat, (sid, number)
        # The context line already says it is not a HUST page and names the publisher and the access date; the note,
        # repeated in every split part, only adds the publication date and the spec's caveat.
        sections.append(f"## {heading} — {spec['title']}\n\n{text}\n\nGhi chú biên tập: đăng {meta['published_on']}; "
                        f"{spec['note']}")
    joined = "\n".join(sections)
    for needle in spec["must"]:
        assert needle in joined, (sid, needle)
    front = {
        "source_id": sid, "title": spec["title"], "doc_type": "huong_dan", "decision_number": None,
        "issued_on": meta["published_on"], "effective_from": None, "supersedes": [], "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc"], "cohorts": None, "programs": None},
        "source_url": meta["url"], "linked_from": None, "retrieved_on": meta["retrieved_on"],
        "verification": "nguon_ngoai", "publisher": meta["publisher"],
        "scope": f"Tham khảo ngoài *.hust.edu.vn ({stated}); chép nguyên văn các đoạn liên quan, chủ dự án đồng ý "
                 f"nhập dạng tham khảo ngày 2026-11-25.",
    }
    write_update(sid, spec["topic"], front, sections)
    print(f"{sid}: {len(sections)} sections")


if __name__ == "__main__":
    for source_id in sys.argv[1:] or SPECS:
        main(source_id)
