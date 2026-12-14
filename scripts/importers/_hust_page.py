"""Shared importer for hust.edu.vn article pages fetched by scripts/fetch_hust_pages.py.

As in _library_page: each spec lists (heading, first line, last line) cuts of the page text, verbatim, or
(heading, None, None) for the whole page. issued_on is the page's own article:published_time; the
modified time is stated in the scope. Thin per-source importers call main(source_id).
"""

from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import check_numbers, cut, front, join_bare_links, join_parens, load, tidy
from scripts.importers._vn_pdf import write_update

SPECS = {
    "tb-tuyen-sinh-thac-si-2026": {
        "topic": "33_sau_dai_hoc", "label": "Thông báo tuyển sinh thạc sĩ năm 2026 (hust.edu.vn)",
        "doc_type": "thong_bao", "validity": "hien_hanh", "level": ["thac_si"],
        "sections": [
            ("Hình thức, thời gian đào tạo, chương trình và phương thức xét tuyển thạc sĩ 2026",
             "Đại học Bách khoa Hà Nội chính thức công bố", "- Xét tuyển theo hồ sơ."),
            ("Điều kiện chuyên môn và ngoại ngữ khi xét tuyển thạc sĩ (sinh viên tích hợp, bằng Khá, chứng chỉ Bậc 3)",
             "4. Điều kiện đối với ứng viên", "c) Có chứng chỉ ngoại ngữ"),
            ("Đăng ký online, hồ sơ, lệ phí xét tuyển 650.000 đồng, mốc hồ sơ và liên hệ tuyển sinh thạc sĩ",
             "5. Hình thức đăng ký và Hồ sơ xét tuyển:", "Website: https://ts.hust.edu.vn"),
        ],
        "notes": {2: "Đăng ký online từ 23/01/2026 đến hết 30/11/2026 theo trang; học phí thạc sĩ trang chỉ dẫn sang "
                    "sdh.hust.edu.vn (mức học phí năm học 2026–2027 có trong QĐ 12006). Phụ lục I, II là file Google Drive "
                    "được dẫn link, chưa nhập."},
        "must": ["650.000 VND", "30/11/2026", "0243.868.3408", "http://sdh.hust.edu.vn/home/default.aspx?scid=61"],
    },
    "hd-cau-lac-bo-sinh-vien-2026": {
        "topic": "28_hoat_dong", "label": "Danh sách CLB sinh viên (hust.edu.vn)",
        "validity": "chua_xac_nhan_hieu_luc",
        "sections": [
            ("Tên và trang liên hệ các CLB học thuật, nghiên cứu khoa học", "Các CLB học thuật", "Các CLB thể thao"),
            ("Tên và trang liên hệ các CLB thể thao, văn nghệ, truyền thông và các tổ, đội, nhóm", "Các CLB thể thao",
             "Thông tin các CLB có thể xem thêm tại"),
        ],
        "note": "trang ghi \"Danh sách đang tiếp tục cập nhật\"; link CLB phần lớn là trang Facebook, chưa kiểm tra còn "
                "hoạt động. Cách thành lập, quản lý CLB: quy định hd-quy-dinh-clb-2023.",
        "must": ["https://ctsv.hust.edu.vn/#/clb"],
    },
    "hd-trung-tam-y-te-2021": {
        "topic": "20_bhyt", "label": "Trung tâm Y tế Bách khoa: dịch vụ và chi phí (hust.edu.vn, tiếng Anh)",
        "validity": "chua_xac_nhan_hieu_luc",
        "sections": [("Trung tâm Y tế Bách khoa: dịch vụ khám chữa bệnh và chi phí cho sinh viên (Medical Services)", None, None)],
        "note": "trang tiếng Anh, đăng 2016, sửa lần cuối 19/02/2021; chép nguyên văn. Địa chỉ, điện thoại Trung tâm Y tế "
                "theo danh bạ phòng ban hd-phong-ban-trung-tam-2026 (Số 5 phố Tạ Quang Bửu, 024 38692400, yte@hust.edu.vn). "
                "Mức hưởng BHYT không có trên trang này.",
        "must": ["free-of-charge medical checks", "Regular health check"],
    },
    "hd-ho-tro-viec-lam-2021": {
        "topic": "25_viec_lam", "label": "Hướng nghiệp và hỗ trợ việc làm (hust.edu.vn, tiếng Anh)",
        "validity": "chua_xac_nhan_hieu_luc",
        "sections": [("Hỗ trợ hướng nghiệp, việc làm của Trường: hội thảo, ngày hội việc làm, kỹ năng CV, cổng work.hust.edu.vn (Career Services)",
                      None, None)],
        "note": "trang tiếng Anh, sửa lần cuối 23/02/2021; chép nguyên văn; chưa xác nhận đơn vị phụ trách hiện nay.",
        "must": ["http://www.work.hust.edu.vn"],
    },
    "hd-ky-tuc-xa-gioi-thieu-2021": {
        "topic": "19_nha_o", "label": "Giới thiệu ký túc xá (hust.edu.vn, tiếng Anh)",
        "validity": "chua_xac_nhan_hieu_luc",
        "sections": [("Ký túc xá Bách khoa: số chỗ, số phòng, số người mỗi phòng, đối tượng, tiện ích (Dormitory)", None, None)],
        "note": "trang tiếng Anh, sửa lần cuối 05/02/2021; số chỗ và số phòng có thể đã thay đổi. Trang không có giá phòng, "
                "nội quy hay lịch đăng ký; đơn vị quản lý là Trung tâm Dịch vụ và Hỗ trợ Bách khoa (Phòng 101 - B9, "
                "(0243) 869 2942, dvht@hust.edu.vn, theo hd-phong-ban-trung-tam-2026).",
        "must": ["4200 students", "435 rooms", "8-12 people per room"],
    },
}


def main(sid: str) -> None:
    spec = SPECS[sid]
    meta, lines = load(sid)
    # Some pages store Vietnamese with detached tone marks (NFD); students type NFC.
    lines = [unicodedata.normalize("NFC", line) for line in lines]
    meta["title"] = unicodedata.normalize("NFC", meta["title"])
    assert lines[0] == meta["title"], lines[0]
    sections = []
    for i, (heading, first, last) in enumerate(spec["sections"]):
        raw = lines[1:] if first is None else cut(lines, first, last)
        if first is not None and raw[-1].startswith(last) and spec["sections"][i + 1:2 + i] and \
                spec["sections"][i + 1][1] == last:
            raw = raw[:-1]  # the next section starts on this marker line
        body = join_bare_links(tidy(join_parens(raw)))
        # A line without closing punctuation is its own paragraph (as in _ctt_page.section).
        text = "".join(line + ("\n" if re.search(r"[.:;!?)”]$", line) or line.startswith(("-", "+", "|")) else "\n\n")
                       for line in body).strip()
        section = f"## {heading} — {spec['label']}\n\n{text}"
        note = spec.get("notes", {}).get(i, spec.get("note"))
        if note:
            section += f"\n\nGhi chú biên tập: {note}"
        sections.append(section)
    joined = "\n".join(sections)
    for needle in spec["must"]:
        assert needle in joined, (sid, needle)
    check_numbers(sections, lines)
    data = front(sid, meta, meta["title"], None, None,
                 f"Trang hust.edu.vn, đăng {meta['published_on']}, sửa {meta['modified_on']}; chép nguyên văn theo mục.",
                 doc_type=spec.get("doc_type", "huong_dan"))
    data["scope"] = data["scope"].split(" Trang không ghi ngày đăng")[0]  # these pages carry their dates
    data.update(issued_on=meta["published_on"], validity=spec["validity"])
    data["applies_to"]["level"] = spec.get("level", ["dai_hoc"])
    write_update(sid, spec["topic"], data, sections)
    print(f"{sid}: {len(sections)} sections")


if __name__ == "__main__":
    main(sys.argv[1])
