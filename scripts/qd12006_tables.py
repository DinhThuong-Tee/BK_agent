"""Audited Markdown tables for the appendices of QĐ 12006/QĐ-ĐHBK.

Every row below was transcribed from the rendered PDF pages 3–7. The PDF is
checked on each run so this importer cannot silently use a different file.
"""

import hashlib
import re
from pathlib import Path

import pdfplumber

from scripts.corpus_builder_v4 import normalize_pdf_lines


ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "data/corpus_sources/qd12006-2026/source.pdf"
OUT = ROOT / "data/corpus_updates"
URL = "https://storage.googleapis.com/hust-files/info-portal/files/DTDH_QDQC/Hocphi/2026-2027/12006_Q%C4%90-%C4%90HBK.pdf"  # moved from ctt.hust.edu.vn (closed); same sha256, see meta.json url_moved
SHA256 = "3a0d3a2a7fa60720a83764b77d9fb414d94690450c095cfa5c190755ed425009"


def table(columns, rows):
    assert all(len(row) == len(columns) for row in rows)
    return "\n".join(["| " + " | ".join(columns) + " |", "|" + "|".join("---" for _ in columns) + "|"]
                     + ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows])


def section(heading, body, level="dai_hoc", cohorts=None, programs=None):
    attrs = [f"level={level}"]
    if cohorts:
        attrs.append(f"cohorts={cohorts}")
    if programs:
        attrs.append(f"programs={programs}")
    return f"## {heading}\n\n<!-- applies_to: {'; '.join(attrs)} -->\n\n{body.strip()}\n"


def fee_intro(unit="nghìn đồng/TCHP"):
    return f"Đơn vị: {unit}. Phạm vi: 2 học kỳ chính năm học 2026–2027, trừ khi hàng bảng ghi riêng.\n\n"


STANDARD = [
    ("KT Cơ điện tử", "700"), ("KT điện tử-viễn thông", "700"),
    ("KT điều khiển-tự động hóa", "700"), ("Khoa học máy tính", "700"),
    ("Kỹ thuật máy tính", "700"),
    ("Toán tin", "680"), ("Hệ thống thông tin quản lý", "680"),
    ("Kỹ thuật y sinh", "680"), ("KT cơ khí", "680"),
    ("KT cơ khí động lực", "680"), ("KT thực phẩm", "680"),
    ("KT sinh học", "680"), ("KT ôtô", "680"), ("KT điện", "680"),
    ("Tài chính – ngân hàng", "680"), ("Quản lý công nghiệp", "680"),
    ("Quản lý năng lượng", "680"), ("Quản trị kinh doanh", "680"),
    ("Kế toán", "680"), ("Ngôn ngữ Anh", "680"),
    ("Tiếng Trung KH&CN", "680"), ("Tiếng Hàn KH&CN", "680"),
    ("KT hóa học", "620"), ("Hóa học", "620"), ("KT in", "620"),
    ("KT vật liệu", "620"), ("KT vật liệu Polyme và Compozit", "620"),
    ("KT vi điện tử và CN Nano", "620"), ("KT hàng không", "620"),
    ("Vật lý kỹ thuật", "620"), ("KT hạt nhân", "620"), ("KT nhiệt", "620"),
    ("Vật lý y khoa", "620"), ("Công nghệ dệt - may", "620"),
    ("Kỹ thuật dệt", "620"), ("KT môi trường", "620"),
    ("Quản lý tài nguyên và môi trường", "620"),
    ("Công nghệ giáo dục", "620"), ("Quản lý giáo dục", "620"),
    ("Tâm lý học CN&TC", "620"), ("Các chương trình đào tạo chuẩn khác", "620"),
]

SPECIAL = [
    ("Công nghệ thông tin: Việt-Nhật", "750", "950"),
    ("Chương trình tiên tiến: Khoa học dữ liệu và Trí tuệ nhân tạo", "750", "1020"),
    ("Chương trình tiên tiến: Logistics và Quản lý chuỗi cung ứng", "750", "1020"),
    ("Chương trình tiên tiến Kỹ thuật điều khiển và tự động hoá", "750", "900"),
    ("Global ICT", "750", "900"),
    ("Chương trình tiên tiến KT Cơ điện tử", "750", "850"),
    ("Các chương trình PFIEV", "750", "750"),
    ("Chương trình tiếng Anh chuyên nghiệp quốc tế (IPE)", "750", "750"),
    ("Các chương trình Đào tạo tài năng", "700", "700"),
    ("Chương trình tiên tiến: Kế toán", "680", "680"),
    ("Chương trình tiên tiến: Khoa học tính toán cho các hệ thống thông minh", "680", "680"),
    ("Công nghệ thông tin Việt-Pháp", "750", "800"),
    ("Các chương trình tiên tiến còn lại", "750", "800"),
]

COOP = [("ME-GU", "750", "1000"), ("ME-NUT", "750", "1000"),
        ("IT-LTU", "750", "1000"), ("IT-VUW", "750", "1000"),
        ("ME-LUH", "750", "950"), ("ET-LUH", "750", "950"),
        ("IT-GINP", "750", "950"), ("EM-VUW", "750", "1020"),
        ("EM-NU (IEM)", "750", "1020")]

LANGUAGES = [
    ("A1.1, A1.2 - Tiếng Anh, Đức, Pháp", "725"), ("Tiếng Nhật 1", "725"),
    ("A2.1, A2.2 - Tiếng Anh, Đức, Pháp", "855"), ("Tiếng Nhật 2", "855"),
    ("B1.1, B1.2 - Tiếng Anh, Đức, Pháp", "965"),
    ("Tiếng Nhật 3", "965"), ("Tiếng Nhật 4", "965"),
    ("B2.1, B2.2 - Tiếng Anh, Đức, Pháp", "1030"), ("Tiếng Nhật 5", "1030"),
    ("Các trình độ nâng cao", "1085"),
]

TROY = [("TROY-BA", "K71", "34"), ("TROY-IT", "K71", "34"),
        ("TROY-BA", "K70", "30"), ("TROY-IT", "K70", "30"),
        ("TROY-BA", "K69", "28.6"), ("TROY-IT", "K69", "28.6"),
        ("TROY-BA", "K68 trở về trước", "26"),
        ("TROY-IT", "K68 trở về trước", "26")]

CONTINUING = [
    "Công nghệ thông tin", "Kỹ thuật (KT) máy tính", "Khoa học máy tính",
    "KT điều khiển & Tự động hóa", "KT Điện", "KT Điện tử - Viễn thông",
    "Kỹ thuật Y sinh", "Ngôn ngữ Anh (Tiếng Anh Khoa học KT và công nghệ)",
    "KT Ô tô", "KT vật liệu", "KT in", "KT hóa học", "KT nhiệt",
    "Công nghệ dệt may", "KT dệt", "Quản trị kinh doanh", "Kế toán",
    "Tài chính - Ngân hàng", "KT cơ khí", "KT cơ điện tử", "KT sinh học",
    "KT thực phẩm", "Các ngành/chương trình đào tạo chuẩn khác",
]

CONVERT_UG = [
    ("Giờ lý thuyết, bài tập, giờ BTL quy đổi", "15 tiết", "1 TCHP"),
    ("Giờ thí nghiệm/thực hành", "15 tiết", "1,5 TCHP"),
    ("Học phần thí nghiệm chuyên ngành", "1 TCHT", "3,0 TCHP"),
    ("Thực tập cơ sở, thực tập kỹ thuật, thực tập nhận thức", "1 TCHT", "2,0 TCHP"),
    ("Thực tập tốt nghiệp", "1 TCHT", "2,5 TCHP"),
    ("Khóa luận tốt nghiệp, đồ án tốt nghiệp", "1 TCHT", "2,5 TCHP"),
    ("Đồ án môn học, đồ án chuyên ngành", "1 TCHT", "2,0 TCHP"),
    ("Học phần Giáo dục thể chất", "1 TCHT", "1,5 TCHP"),
]
CONVERT_CONTINUING = [
    ("Giờ lý thuyết, bài tập", "15 tiết", "1,0 TCHP"),
    ("Giờ thí nghiệm/thực hành trong học phần", "15 tiết", "1,5 TCHP"),
    ("Học phần thí nghiệm chuyên ngành", "1 TCHT", "3,0 TCHP"),
    ("Đồ án môn học, đồ án chuyên ngành", "1 TCHT", "2,0 TCHP"),
    ("Thực tập cơ sở, thực tập kỹ thuật, thực tập nhận thức", "1 TCHT", "2,0 TCHP"),
    ("Thực tập tốt nghiệp", "1 TCHT", "2,5 TCHP"),
    ("Khóa luận tốt nghiệp, đồ án tốt nghiệp", "1 TCHT", "2,5 TCHP"),
]
CONVERT_POSTGRAD = [
    ("Giờ lý thuyết, bài tập, giờ BTL quy đổi", "15 tiết", "1 TCHP"),
    ("Giờ thí nghiệm/thực hành", "15 tiết", "1,5 TCHP"),
    ("Học phần thí nghiệm chuyên ngành", "1 TCHT", "1,5 TCHP"),
    ("Đồ án chuyên ngành; luận văn thạc sĩ", "1 TCHT", "1,5 TCHP"),
]


def main():
    assert hashlib.sha256(PDF.read_bytes()).hexdigest() == SHA256
    with pdfplumber.open(PDF) as pdf:
        assert len(pdf.pages) == 7
        text = "\n".join(page.extract_text() or "" for page in pdf.pages[:2])
        assert all((pdf.pages[i].extract_text() or "").strip() for i in range(2, 7))
    articles = list(re.finditer(r"(?m)^Điều (\d+)\. ([^\n]+)", text))
    assert [int(m[1]) for m in articles] == [1, 2]
    article1 = re.sub(r"^Điều 1\.\s*", "", text[articles[0].start():articles[1].start()].strip())
    article1 = re.sub(r"(?m)^\s*2\s*$", "", article1).strip()
    article2 = re.sub(r"^Điều 2\.\s*", "", text[articles[1].start():].split("Nơi nhận:", 1)[0].strip())
    article2 = article2.split("GIÁM ĐỐC", 1)[0].strip()
    article1 = normalize_pdf_lines(article1)
    article2 = normalize_pdf_lines(article2)
    common = ("---\nstatus: verified_pdf\nchecked_on: '2026-11-14'\n"
              f"source_url: {URL}\ndecision_number: 12006/QĐ-ĐHBK\n"
              "scope: Năm học 2026–2027; bảng Phụ lục I–II đối chiếu ảnh PDF trang 3–7.\n---\n")
    under = [
        section("Điều 1 — QĐ 12006/QĐ-ĐHBK: Phê duyệt mức học phí năm học 2026–2027", article1,
                level="dai_hoc,kscs,thac_si,tien_si"),
        section("Điều 2 — QĐ 12006/QĐ-ĐHBK: Hiệu lực và trách nhiệm thi hành", article2,
                level="dai_hoc,kscs,thac_si,tien_si"),
        section("Phụ lục I mục I.1 — QĐ 12006/QĐ-ĐHBK: Học phí chương trình chuẩn đại học chính quy năm học 2026–2027",
                fee_intro() + table(("Chương trình", "Mức học phí"), STANDARD), programs="đại học chính quy chuẩn"),
        section("Phụ lục I mục I.2 — QĐ 12006/QĐ-ĐHBK: Học phí chương trình đặc biệt và ELITECH năm học 2026–2027",
                fee_intro() + table(("Chương trình", "LLCT, GDTC, GDQP-AN, Tiếng Anh cơ bản/cơ sở", "Học phần khác"), SPECIAL)
                + "\n\nChú thích (1): Các học phần thuộc khối kiến thức Lý luận chính trị, Giáo dục thể chất, Giáo dục Quốc phòng-An ninh."
                + "\n\nVới Công nghệ thông tin Việt-Pháp và các chương trình tiên tiến còn lại, học phần (1) định mức 750 nghìn đồng/TCHP.",
                programs="đại học chính quy đặc biệt và ELITECH"),
        section("Phụ lục I mục I.2 chú thích (2) — QĐ 12006/QĐ-ĐHBK: Phí IPE theo khóa năm học 2026–2027",
                "Đơn vị: triệu đồng/năm học. Phạm vi: sinh viên chương trình IPE năm học 2026–2027.\n\n"
                + table(("Chương trình", "Khóa", "Phí ghi danh và kiểm định chất lượng trường đối tác, tạm tính quy đổi"),
                        [("IPE", "K69, K70, K71", "14"), ("IPE", "K68 trở về trước", "13")])
                + "\n\nChú thích (2): Đây là khoản sinh viên IPE phải đóng thêm cho trường đối tác.",
                cohorts="K69, K70, K71 và K68 trở về trước", programs="IPE"),
        section("Phụ lục I mục I.3 — QĐ 12006/QĐ-ĐHBK: Học phí chương trình hợp tác quốc tế năm học 2026–2027",
                fee_intro() + table(("Chương trình", "LLCT, GDTC, GDQP-AN", "Học phần khác, trừ ngoại ngữ"), COOP)
                + "\n\nChú thích (*): Các học phần thuộc khối kiến thức Lý luận chính trị, Giáo dục thể chất, Giáo dục Quốc phòng-An ninh.",
                programs="đại học chính quy hợp tác quốc tế"),
        section("Phụ lục I mục I.3 ngoại ngữ — QĐ 12006/QĐ-ĐHBK: Học phí học phần ngoại ngữ hợp tác quốc tế năm học 2026–2027",
                fee_intro() + table(("Lớp trình độ", "Mức học phí"), LANGUAGES),
                programs="đại học chính quy hợp tác quốc tế"),
        section("Phụ lục I mục I.4 — QĐ 12006/QĐ-ĐHBK: Học phí TROY-BA và TROY-IT theo khóa năm học 2026–2027",
                "Đơn vị: triệu đồng/học kỳ. Phạm vi: TROY-BA và TROY-IT, ba học kỳ trong năm học 2026–2027.\n\n"
                + table(("Chương trình", "Khóa", "Học phí"), TROY)
                + "\n\nPhí ghi danh trường đối tác đóng một lần, tạm tính quy đổi 1,7 triệu đồng.",
                cohorts="K71, K70, K69 và K68 trở về trước", programs="TROY-BA và TROY-IT"),
        section("Phụ lục I mục I.5–6 — QĐ 12006/QĐ-ĐHBK: Học phí khác và miễn giảm đại học chính quy năm học 2026–2027",
                "Đơn vị hệ số: lần mức học phí mục I.1–3, trừ khi ghi khác. Phạm vi: năm học 2026–2027.\n\n"
                + table(("Trường hợp", "Mức hoặc hệ số"), [
                    ("Học lại, cải thiện điểm, ngoài khung, ngành thứ hai, văn bằng thứ hai", "Mức mục I.1–3"),
                    ("Học kỳ hè", "1,5 lần; ngoại lệ một số học phần và KSCS theo quyết định của Giám đốc"),
                    ("Sinh viên nước ngoài tự chi trả", "1,5 lần"),
                    ("Lớp học lại ngoài kế hoạch từ 10 đến dưới 20 sinh viên", "1,5"),
                    ("Lớp học lại ngoài kế hoạch dưới 10 sinh viên", "2,0"),
                ])
                + "\n\nHọc phần thuộc khung CTĐT KSCS bằng mức TCHP chương trình đại học chính quy chuẩn tương ứng. KSCS Kỹ thuật Ô tô số dùng mức cử nhân Kỹ thuật Ô tô; KSCS Thiết kế vi mạch dùng mức Kỹ thuật Điện tử - Viễn thông; KSCS GenAI dùng mức Khoa học dữ liệu và trí tuệ nhân tạo (IT-E10)."
                + "\n\nĐại học hỗ trợ toàn bộ chênh lệch giữa mức học phí của Đại học với mức được miễn, giảm theo quy định Nhà nước cho đối tượng chính sách. Hỗ trợ chênh lệch và chế độ miễn giảm tại mục I.1–3 không áp dụng cho học phần thuộc khung KSCS.",
                level="dai_hoc,kscs", programs="đại học chính quy và kỹ sư chuyên sâu"),
        section("Phụ lục I mục II.1 — QĐ 12006/QĐ-ĐHBK: Học phí đào tạo thường xuyên năm học 2026–2027",
                fee_intro() + table(("Ngành/chương trình chuẩn vừa làm vừa học", "Mức học phí"),
                                    [(name, "500") for name in CONTINUING]), programs="đào tạo thường xuyên, vừa làm vừa học"),
        section("Phụ lục I mục II.2 — QĐ 12006/QĐ-ĐHBK: Hệ số học phí đào tạo thường xuyên năm học 2026–2027",
                "Đơn vị: hệ số nhân mức học phí chương trình chuẩn, trừ khi ghi khác. Phạm vi: năm học 2026–2027.\n\n"
                + table(("Trường hợp", "Mức hoặc hệ số"), [
                    ("Học phần thực hiện ngoài Đại học", "90% mức chuẩn, cộng kinh phí phối hợp đào tạo"),
                    ("Học lại, cải thiện điểm, bổ sung kiến thức", "Mức chuẩn; tổ chức theo quyết định hiện hành"),
                    ("Lớp 21–25 sinh viên", "1,25"), ("Lớp 15–20 sinh viên", "1,5"),
                    ("Lớp 10 đến dưới 15 sinh viên", "2,0"),
                ]), programs="đào tạo thường xuyên, vừa làm vừa học"),
        section("Phụ lục II mục I — QĐ 12006/QĐ-ĐHBK: Quy đổi TCHT sang TCHP đại học chính quy năm học 2026–2027",
                "Đơn vị: TCHP cho thời lượng hoặc 1 TCHT ghi tại từng hàng. Phạm vi: hệ đại học chính quy năm học 2026–2027.\n\n"
                + table(("Loại học phần", "Cơ sở", "Quy đổi"), CONVERT_UG), programs="đại học chính quy"),
        section("Phụ lục II mục II — QĐ 12006/QĐ-ĐHBK: Quy đổi TCHT sang TCHP đào tạo thường xuyên năm học 2026–2027",
                "Đơn vị: TCHP cho thời lượng hoặc 1 TCHT ghi tại từng hàng. Phạm vi: hệ đào tạo thường xuyên năm học 2026–2027.\n\n"
                + table(("Loại học phần", "Cơ sở", "Quy đổi"), CONVERT_CONTINUING), programs="đào tạo thường xuyên"),
    ]
    postgrad = [
        section("Phụ lục I mục III.1 — QĐ 12006/QĐ-ĐHBK: Học phí chuẩn sau đại học năm học 2026–2027",
                "Đơn vị và phạm vi: theo từng hàng, năm học 2026–2027.\n\n"
                + table(("Chương trình", "Mức học phí"), [
                    ("Thạc sĩ ngành kỹ thuật, công nghệ", "790.000 đồng/TCHP"),
                    ("Thạc sĩ ngành kinh tế", "780.000 đồng/TCHP"),
                    ("Tiến sĩ", "28.5 triệu đồng/năm"),
                ]), level="thac_si,tien_si", programs="sau đại học"),
        section("Phụ lục I mục III.2 — QĐ 12006/QĐ-ĐHBK: Học phí khác sau đại học năm học 2026–2027",
                "Đơn vị: mức tiền hoặc hệ số ghi ở từng hàng. Phạm vi: sau đại học năm học 2026–2027.\n\n"
                + table(("Trường hợp", "Mức học phí"), [
                    ("Học lại, bổ sung kiến thức trong khung", "Mức chương trình chuẩn"),
                    ("Học quá thời gian thiết kế", "1,5 lần mức chuẩn"),
                    ("Học viên gia hạn thời gian học", "5.000.000 đồng/học kỳ"),
                    ("Học phần thực hiện ngoài Đại học", "90% mức chuẩn, cộng kinh phí phối hợp"),
                    ("Sinh viên ngoại quốc tự chi trả", "1,5 lần mức chuẩn"),
                    ("Học lại học phần tiến sĩ", "850.000 đồng/TCHP"),
                    ("Thực hiện lại một chuyên đề tiến sĩ", "2.200.000 đồng/chuyên đề"),
                    ("NCS gia hạn học tập, nghiên cứu", "Theo mục III.1"),
                ]), level="thac_si,tien_si", programs="sau đại học"),
        section("Phụ lục II mục III — QĐ 12006/QĐ-ĐHBK: Quy đổi TCHT sang TCHP sau đại học năm học 2026–2027",
                "Đơn vị: TCHP cho thời lượng hoặc 1 TCHT ghi tại từng hàng. Phạm vi: sau đại học năm học 2026–2027.\n\n"
                + table(("Loại học phần", "Cơ sở", "Quy đổi"), CONVERT_POSTGRAD),
                level="thac_si,tien_si", programs="sau đại học"),
    ]
    for topic, sections, level, programs in [
        ("11_hoc_phi", under, "dai_hoc,kscs", "đại học chính quy, thường xuyên và kỹ sư chuyên sâu"),
        ("33_sau_dai_hoc", postgrad, "thac_si,tien_si", "sau đại học"),
    ]:
        front = common.replace("topic: 11_hoc_phi\n", "")
        front = front.replace("---\nstatus:", f"---\ntopic: {topic}\nstatus:", 1)
        path = OUT / ("zz_z_hoc_phi_2026_qd12006.md" if topic == "11_hoc_phi" else "zz_z_hoc_phi_2026_qd12006_postgrad.md")
        path.write_text(front + "\n".join(sections), encoding="utf-8")
    print("Imported QĐ 12006 articles and structured Appendix I–II tables")


if __name__ == "__main__":
    main()
