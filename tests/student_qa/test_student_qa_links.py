"""Decoded copies of source links in an answer are put back exactly (app/skill_runtime/student_qa/links.py)."""
from app.skill_runtime.student_qa.links import restore_links

CONTEXT = ("(Biểu mẫu xem tại đây) (https://ctt.hust.edu.vn/Upload/Nguyen%20Quoc%20Dat/files/DTDH_bieumau/Hoc_tap/"
           "mauphuctra-giangvienV2_2.docx)\nMẫu đơn: https://ctt.hust.edu.vn/Upload/Nguy%E1%BB%85n%20Vi%E1%BB%87t%20Ti"
           "%E1%BA%BFn/files/M%E1%BA%ABu%20%C4%91%C6%A1n%20h%E1%BB%8Dc%20b%E1%BB%95ng%20T%C4%90N.docx\n"
           "Phúc tra: https://ctt-sis.hust.edu.vn/Content/BieuMau/DonPhucTraQuaEmail.doc")
ENCODED = "https://ctt.hust.edu.vn/Upload/Nguyen%20Quoc%20Dat/files/DTDH_bieumau/Hoc_tap/mauphuctra-giangvienV2_2.docx"


def test_decoded_link_with_spaces_is_restored():
    answer = "- **Biểu mẫu phúc tra:** ctt.hust.edu.vn/Upload/Nguyen Quoc Dat/files/DTDH_bieumau/Hoc_tap/mauphuctra-giangvienV2_2.docx"
    assert restore_links(answer, CONTEXT) == f"- **Biểu mẫu phúc tra:** {ENCODED}"
    answer = "Tải [tại đây](https://ctt.hust.edu.vn/Upload/Nguyen Quoc Dat/files/DTDH_bieumau/Hoc_tap/mauphuctra-giangvienV2_2.docx)."
    assert restore_links(answer, CONTEXT) == f"Tải [tại đây]({ENCODED})."


def test_decoded_vietnamese_link_is_restored():
    answer = "Mẫu đơn: https://ctt.hust.edu.vn/Upload/Nguyễn Việt Tiến/files/Mẫu đơn học bổng TĐN.docx"
    assert restore_links(answer, CONTEXT) == "Mẫu đơn: " + CONTEXT.split("Mẫu đơn: ")[1].split("\n")[0]


def test_exact_links_and_other_text_unchanged():
    answer = f"Tải tại {ENCODED} hoặc https://ctt-sis.hust.edu.vn/Content/BieuMau/DonPhucTraQuaEmail.doc."
    assert restore_links(answer, CONTEXT) == answer
    assert restore_links("Không có link.", CONTEXT) == "Không có link."


PAGE_CONTEXT = (
    "[Nguồn: kb_17__hd-thu-tuc-ban-dao-tao-2026_09.md | Hạng mục thủ tục | Trang: https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao]\n"
    "| 11. | Phúc tra điểm | … | Tham khảo mẫu đơn tại đây (https://ctt-sis.hust.edu.vn/Content/BieuMau/DonPhucTraQuaEmail.doc) |\n"
    "Đăng ký tại https://qldt.hust.edu.vn/\n\n"
    "[Nguồn: kb_04__qd5445-2025_01.md | Điều 6 | Trang: https://ctt.hust.edu.vn/QCDT_2025.pdf]\nĐiều 6 …\n\n"
    "[Nguồn: kb_04__thamkhao_01.md | Quy trình]\nMẫu: https://example.hust.edu.vn/a.docx")


def test_form_file_link_becomes_the_page_that_lists_it():
    answer = "Mẫu đơn phúc tra: https://ctt-sis.hust.edu.vn/Content/BieuMau/DonPhucTraQuaEmail.doc (mục 11)."
    from app.skill_runtime.student_qa.links import page_links
    assert page_links(answer, PAGE_CONTEXT) == "Mẫu đơn phúc tra: https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao (mục 11)."


def test_portal_links_regulation_pdf_and_pageless_files_unchanged():
    from app.skill_runtime.student_qa.links import page_links
    answer = ("Đăng ký: https://qldt.hust.edu.vn/ — Quy chế: https://ctt.hust.edu.vn/QCDT_2025.pdf — "
              "Mẫu: https://example.hust.edu.vn/a.docx")
    assert page_links(answer, PAGE_CONTEXT) == answer


def test_corpus_codes_become_plain_words():
    from app.skill_runtime.student_qa.links import public_wording
    assert public_wording("chỉ có từ nguồn THAM_KHAO (S011), chưa phải quy định hiện hành.") == \
        "chỉ có từ tài liệu tổng hợp tham khảo, chưa phải quy định hiện hành."
    assert public_wording("tải mẫu (S052) và nộp") == "tải mẫu và nộp"
    assert public_wording("Theo kb_05_bao_luu__thamkhao_01.md, cần nộp đơn.") == "Theo tài liệu tổng hợp tham khảo, cần nộp đơn."
    unchanged = "Quy chế 2025 (QĐ 5445/QĐ-ĐHBK) Điều 16; mã SV20210001; xem chi tiết ... ở trên."
    assert public_wording(unchanged) == unchanged


def test_a_mistyped_link_is_put_back_only_when_one_source_address_fits():
    from app.skill_runtime.student_qa.links import repair_links
    from app.skill_runtime.student_qa.regulations.search import GRAPH_HEADER
    base = "https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-"
    context = f"[Nguồn: a.md | Thủ tục | Trang: {base}thu-tuc-bieu-mau]\nhttps://ctt.hust.edu.vn/a1 https://ctt.hust.edu.vn/b1"
    assert repair_links(f"Xem [Sổ tay]({base}thu-thuc-bieu-mau).", context) == f"Xem [Sổ tay]({base}thu-tuc-bieu-mau)."
    for kept in (f"{base}thu-tuc-bieu-mau",                                     # exact
                 f"{base}thu-tuc-bieu-mau".replace("/69/", "/68/"),             # another article
                 f"{base}thu-tuc-bieu-mau".replace("ctsv.", "ctt."),            # another site
                 "https://ctt.hust.edu.vn/c1"):                                 # two addresses fit
        assert repair_links(kept, context) == kept
    summary = f"{GRAPH_HEADER}\n{base}thu-tuc-bieu-mau"
    assert repair_links(f"{base}thu-thuc-bieu-mau", summary) == f"{base}thu-thuc-bieu-mau"
