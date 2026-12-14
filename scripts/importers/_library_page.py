"""Shared importer for library.hust.edu.vn pages fetched by scripts/fetch_library_pages.py.

Each page in SPECS lists its topic and sections, as in _ctsv_handbook: (heading, first line, last line) cuts the
page text verbatim between two marker lines, or (heading, None, None) takes the whole page. Fragments the HTML
split across lines (an e-mail address or URL on its own line, a lone "(") are re-joined without changing a word.
The pages carry no posting date: validity "chua_xac_nhan_hieu_luc" unless a spec states the page's own date.
Thin per-source importers call main(source_id).
"""

from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import check_numbers, cut, front, join_bare_links, join_parens, load, tidy
from scripts.importers._vn_pdf import write_update

UNDATED = "trang library.hust.edu.vn không ghi ngày đăng, chưa xác nhận còn hiệu lực năm 2026"

U = UNDATED  # a note in "notes" replaces the default note, so each custom note repeats the undated statement

HOTLINE = ("theo thông báo tb-thu-vien-hotline-2026, từ tháng 11/2026 hotline (84-24) 088 869 2189 thay số hỗ trợ tư vấn cũ "
           "(84-24) 2215 3287")

FLOOR4 = ("thông báo tạm thời tb-thu-vien-thay-doi-khong-gian-2026 tạm dừng phục vụ phòng đọc, phòng tự học tầng 4 "
          "(dự kiến 10/11/2026–10/12/2026)")

FOOTER = "Phần \"Thông tin hỗ trợ\" cuối trang (email, website, Facebook, điện thoại như trang Liên hệ) không chép lại."

# Specs written from the pages on 2026-11-24 (coverage audit gaps); notes state conflicts with other pages.
SPECS: dict[str, dict] = {
    "hd-thu-vien-cau-hoi-thuong-gap-2026": {
        "topic": "23_thu_vien", "label": "Câu hỏi thường gặp về Thư viện Tạ Quang Bửu (library.hust.edu.vn)",
        "sections": [
            ("Giờ mở cửa, giờ phục vụ chung của thư viện, địa chỉ, điện thoại, email và ai được dùng thư viện",
             "Các câu hỏi chung", "thì mới có thể sử dụng"),
            ("Có cần làm thẻ thư viện không, mất thẻ thư viện phải làm gì, cách sử dụng thư viện",
             "4. Bạn đọc có cần làm thẻ", "hoặc hỏi trực tiếp cán bộ"),
            ("Photo tài liệu, thủ tục thư viện khi thanh toán ra trường và đăng nhập tài khoản bạn đọc",
             "7. Cần phải làm gì để photo", ": Tài khoản bạn đọc cung cấp"),
            ("Đọc tại chỗ được lấy mấy cuốn, mượn sách về nhà ở phòng nào (102, 111)",
             "Câu hỏi về mượn - trả tài liệu", "- Phòng 111: Phòng mượn sách giáo trình"),
            ("Tìm sách trong thư viện và tra cứu tài liệu từ xa trên libopac",
             "3. Làm thế nào để tìm tài liệu", ": Tùy theo từng phòng đọc"),
            ("Cách sắp xếp tài liệu trên giá: phòng đọc tự chọn, phòng luận án, báo - tạp chí, kho đóng",
             "5.1", ". Kho đóng"),
            ("Tra cứu báo, tạp chí và đọc báo, tạp chí cũ",
             ". Làm thế nào để biết Trung tâm TTTTS có những loại báo", ":Báo, tạp chí cũ"),
            ("Thuật ngữ khi tra cứu sách: biểu ghi, chi tiết, MARC",
             ". Một số thuật ngữ thư viện", "- MARC"),
            ("Thuật ngữ khi tra cứu sách: mã xếp giá, vị trí, trạng thái, ngày hết hạn (sách đang có người mượn)",
             "- Mã xếp giá (Call number)", "+ Ví dụ \"Ngày hết hạn"),
        ],
        "notes": {
            0: U + ". Giờ ở đây là \"Thời gian phục vụ chung\" (thứ 2–thứ 6, 08h00–12h00 và 13h30–17h00); nguồn khác ghi khác: "
               "sổ tay CTSV (hd-thu-vien-tqb-2026) ghi Thư viện mở thứ 2–thứ 6 8–21 giờ, thứ 7 và Chủ nhật 8–16 giờ; trang Phòng học nhóm "
               "ghi 8h00–21h và 8h00–16h; trang Mượn tài liệu về nhà ghi phòng 102, 111 chiều đến 17h 30. Trang \"Giờ phục vụ\" (node/416) "
               "chưa được nhập. Khi trả lời, nói rõ các nguồn ghi khác nhau. Địa chỉ \"Quận Hai Bà Trưng\" là cách ghi cũ, trang Liên hệ ghi "
               "\"Phường Bạch Mai\"; " + HOTLINE + ".",
            5: U + ". Mục 5.1 ghi 4 phòng đọc \"402, 411, 509, 518\"; trang Phòng đọc tự chọn ghi phòng đọc chuyên ngành 402, 411, 419, 526, "
               "còn thông báo thay đổi không gian ghi P509, P518 là phòng tự học. Giữ nguyên cả hai.",
        },
        "must": ["(024) 3869 2243", "tvtqb@hust.edu.vn", "https://libopac.hust.edu.vn/", "lấy tối đa 2 cuốn"],
    },
    "hd-thu-vien-muon-ve-nha-2026": {
        "topic": "23_thu_vien", "label": "Mượn tài liệu về nhà (library.hust.edu.vn)",
        "sections": [
            ("Phòng 111 mượn giáo trình: giờ phục vụ, mượn tối đa bao nhiêu cuốn, mượn bao lâu, gia hạn, cách mượn và trả",
             "1. Phòng mượn sách giáo trình 111", "- Trả qua cán bộ"),
            ("Phòng 102 mượn sách tham khảo và văn học: giờ phục vụ, số cuốn, thời hạn mượn, gia hạn",
             "2. Phòng mượn sách tham khảo", "b4."),
            ("Đặt mượn giáo trình từ xa, chuyển phát nhanh và video hướng dẫn mượn về nhà",
             "LƯU Ý: Trung tâm Truyền thông", "https://www.tiktok.com"),
        ],
        "notes": {
            0: U + ". Các nguồn ghi khác nhau về Phòng 111: trang này ghi 08 cuốn, 60 ngày, gia hạn 01 lần 30 ngày, giờ 8h00–12h00 và "
               "13h30–17h 30; bản hd-thuvien-2026 (trang thư viện, đối chiếu 22/10/2026) ghi 8 cuốn trong 90 ngày, gia hạn một lần thêm "
               "30 ngày, giờ 08:00–11:30 và 13:30–17:00; sổ tay CTSV ghi mượn giáo trình \"lên đến 3 tháng\". Hai trang thư viện cùng ghi "
               "sáng thứ Ba và sáng thứ Sáu không phục vụ. Khi trả lời, nói rõ các nguồn ghi khác nhau.",
            2: U + ". Hướng dẫn đặt mượn từ xa (node/327) chỉ là link, nội dung chưa được nhập. " + FOOTER,
        },
        "must": ["tối đa 08 cuốn", "Thời hạn mượn: 60 ngày", "tối đa 05 cuốn", "07 ngày/lần"],
    },
    "hd-thu-vien-phong-doc-tu-chon-2026": {
        "topic": "23_thu_vien", "label": "Phòng đọc tự chọn (library.hust.edu.vn)",
        "sections": [
            ("Các phòng đọc tự chọn: phòng luận văn - luận án 313 và phòng đọc chuyên ngành 402, 411, 419, 526",
             "Trung tâm Truyền thông và Tri thức số tổ chức", ": Kỹ thuật điện, điện tử, kỹ thuật hạt nhân, Kỹ thuật ôtô"),
            ("Quy trình sử dụng phòng đọc tại chỗ và video hướng dẫn",
             "Quy trình sử dụng phòng đọc", "Thông tin trợ giúp"),
        ],
        "notes": {
            0: U + ". Trang Câu hỏi thường gặp (mục 5.1) ghi 4 phòng đọc \"402, 411, 509, 518\", khác danh sách ở đây. Dòng \"TK\" giữ "
               "nguyên như trang. " + FLOOR4 + ": phòng 402, 411, 419 ở tầng 4; trong thời gian đó dùng phòng đọc P313, P526.",
            1: U + ". " + FOOTER,
        },
        "must": ["(P.313)", "http://libopac.hust.edu.vn/", "Không mang tài liệu ra ngoài phòng đọc"],
    },
    "hd-thu-vien-phong-hoc-nhom-2026": {
        "topic": "23_thu_vien", "label": "Phòng học nhóm ở thư viện (library.hust.edu.vn)",
        "sections": [
            ("Phòng học nhóm là gì và ai được sử dụng",
             "Phòng học nhóm là không gian", "- Đối tượng phục vụ"),
            ("Đặt phòng học nhóm (form, QR, quầy P411), nhận phòng, hủy lịch sau 15 phút và giờ sử dụng",
             "2. Quy định cụ thể", "https://library.hust.edu.vn/vi/node/1363"),
        ],
        "notes": {
            1: U + ". Trang nói đặt qua \"form, quét QR hoặc quầy thủ thư P411\" nhưng không có mã QR; nội quy (PDF) chưa được nhập. "
               + FLOOR4 + ": P411 ở tầng 4; trong thời gian đó thông báo ghi phòng học nhóm P501 – P508. " + FOOTER,
        },
        "must": ["quầy thủ thư P411", "quá 15 phút", "8h00 – 21h", "8h00 – 16h"],
    },
    "hd-thu-vien-muon-tai-cho-2026": {
        "topic": "23_thu_vien", "label": "Mượn – trả tài liệu tại chỗ (in house) (library.hust.edu.vn)",
        "sections": [
            ("Mượn tại chỗ (in house) là gì và quy trình mượn: tối đa 2 quyển mỗi lần",
             "Trong thư viện, “mượn in house”", "Bước 5: Nhận tài liệu"),
            ("Trả tài liệu mượn tại chỗ trước 17h30 ở phòng 411, xử lý vi phạm và liên hệ",
             "Quy trình trả:", "Phone:"),
        ],
        "notes": {
            0: U + ". Các bước đánh số 1, 2, 3, 5 (không có bước 4) như trên trang.",
            1: U + ". Email trên trang ghi \"tvtqb@.hust.edu.vn\" (thừa dấu chấm sau @); các trang khác ghi tvtqb@hust.edu.vn. "
               "Trang không nêu mức xử lý vi phạm cụ thể. " + FLOOR4 + ": phòng 411 và P404 ở tầng 4.",
        },
        "must": ["tối đa 2 quyển/1 lần", "trước 17h30, tại phòng 411", "P404 tầng 4"],
    },
    "hd-thu-vien-gia-han-2026": {
        "topic": "23_thu_vien", "label": "Gia hạn tài liệu mượn thư viện (library.hust.edu.vn)",
        "sections": [("Gia hạn sách mượn thư viện trực tuyến trên libopac (gia hạn tất cả hoặc từng cuốn, chỉ một lần)", None, None)],
        "notes": {
            0: U + ". Ảnh chụp màn hình minh họa nút gia hạn không chép. Thời gian gia hạn ghi ở trang Mượn tài liệu về nhà: phòng 111 "
               "\"30 ngày/lần\", phòng 102 \"07 ngày/lần\".",
        },
        "must": ["http://libopac.hust.edu.vn/", "Gia hạn tất cả", "chỉ được gia hạn một lần", "(84-24) 088 869 2189"],
    },
    "hd-thu-vien-thanh-toan-ra-truong-2026": {
        "topic": "23_thu_vien", "label": "Thủ tục thanh toán ra trường tại Thư viện (library.hust.edu.vn)",
        "sections": [
            ("Thanh toán thư viện khi xét tốt nghiệp: trả sách ở phòng 111/102, đền sách, khóa tài khoản",
             "Thủ tục thanh toán ra trường tại", "LƯU Ý: Sinh viên khi trả sách"),
            ("Thanh toán với thư viện cho sinh viên ngoài diện xét tốt nghiệp, trạng thái công nợ thư viện trên cổng sinh viên, làm thẻ bạn đọc sau khi ra trường",  # not "thôi học" in the heading: "thủ tục thôi học" asks the general procedure
             "2. Sinh viên trong diện thôi học", "Hotline:"),
        ],
        "notes": {
            1: U + ". Trạng thái công nợ \"đã hoàn tất\" / \"chưa hoàn tất\" trên Cổng TT Sinh viên chỉ có trong hai ảnh chụp màn hình "
               "(hai dòng kết thúc bằng \":\"); chữ trong ảnh không được chép. Trang Câu hỏi thường gặp ghi thêm: mang thẻ và giấy thanh "
               "toán ra trường đến Phòng mượn giáo trình (P.111).",
        },
        "must": ["Phòng mượn Giáo trình 111/Phòng mượn Sách tham khảo 102", "khóa tài khoản", "http://libopac.hust.edu.vn", "tttts@hust.edu.vn"],
    },
    "hd-thu-vien-tai-khoan-ban-doc-2026": {
        "topic": "23_thu_vien", "label": "Tài khoản bạn đọc thư viện (library.hust.edu.vn)",
        "sections": [
            ("Quên mật khẩu, đặt mật khẩu lần đầu, đăng nhập và đổi mật khẩu tài khoản thư viện (libopac)",
             "Bước 1", "để hoàn tất quá trình thay đổi mật khẩu"),
            ("Không đăng nhập được tài khoản thư viện trên Chrome/Cốc Cốc và người hỗ trợ tài khoản, tra cứu CSDL",
             "3. Khắc phục lỗi đăng nhập tài khoản trên trình duyệt web (", ", Sđt: 0906"),
        ],
        "notes": {
            0: U + ". Ảnh chụp màn hình minh họa từng bước không chép; chữ của các bước có trong văn bản.",
            1: U + ". Nội dung \"thông báo lỗi dưới đây\" chỉ có trong ảnh chụp màn hình, không có trong văn bản trang.",
        },
        "must": ["https://libopac.hust.edu.vn/", "Ctrl + Shift + Delete", "0904 576 828", "0906 292 098"],
    },
    "hd-thu-vien-tai-nguyen-so-2026": {
        "topic": "23_thu_vien", "label": "Trang Tài nguyên số của Thư viện (library.hust.edu.vn)",
        "sections": [
            ("Tài nguyên số, tài liệu số nội sinh: hướng dẫn đăng nhập và tìm kiếm",
             "Để t", "HƯỚNG DẪN TÌM KIẾM NHANH"),
            ("Liên hệ tư vấn về tài nguyên số",
             "Email:", "Số đt:"),
        ],
        "notes": {
            0: U + ". Trang chỉ có hai link tới file hướng dẫn; nội dung các file chưa được nhập. Trang không nói cách truy cập từ xa hay "
               "tài khoản đăng nhập. Một câu trên trang bị HTML tách thành từng mảnh chữ nên không chép vào mục; đọc liền là: \"Trung tâm "
               "Truyền thông và Tri thức số khuyến cáo người dùng khi sử dụng tài liệu nội sinh cần trích dẫn tài liệu tham khảo theo đúng quy định.\"",
            1: U + "; " + HOTLINE + ".",
        },
        "must": ["library.hust.edu.vn/vi/file/73968", "tttts@hust.edu.vn", "024 3869 2243"],
    },
    "hd-thu-vien-lien-he-2026": {
        "topic": "23_thu_vien", "label": "Liên hệ Trung tâm Truyền thông và Tri thức số – Thư viện (library.hust.edu.vn)",
        "sections": [
            ("Địa chỉ, điện thoại, hotline, website và email của thư viện",
             "Trung tâm Truyền thông và Tri thức số - Đại học", "tvtqb@hust.edu.vn"),
            ("Ban Giám đốc Trung tâm: phòng làm việc và email",
             "1. Ban Giám đốc", "tuyen.nguyenduc@hust.edu.vn"),
            ("Phòng và điện thoại các bộ phận: văn phòng, hỗ trợ học tập (P404), phòng mượn giáo trình 111, tạp chí",
             "2. Bộ phận Văn phòng", "Danh sách cán bộ"),
        ],
        "notes": {
            0: U + ". Trang Câu hỏi thường gặp ghi địa chỉ theo cách cũ \"Quận Hai Bà Trưng\".",
            2: U + "; " + HOTLINE + " (số cũ là số của Bộ phận Dịch vụ hỗ trợ học tập ở đây). " + FLOOR4 + ": Phòng 404 ở tầng 4. "
               "Form gửi yêu cầu cuối trang không chép.",
        },
        "must": ["(84-24) 3869 2243", "(84-24) 088 869 2189", "(84-24) 3868 0493", "tvtqb@hust.edu.vn"],
    },
    "tb-thu-vien-hotline-2026": {
        "topic": "23_thu_vien", "label": "Thông báo số hotline hỗ trợ bạn đọc của Thư viện (library.hust.edu.vn)",
        "doc_type": "thong_bao",
        "sections": [("Số hotline và nhóm Zalo hỗ trợ bạn đọc của thư viện từ tháng 11/2026", None, None)],
        "notes": {
            0: "trang library.hust.edu.vn không ghi ngày đăng; thông báo ghi số mới dùng \"kể từ tháng 11 năm 2026\". Mã QR nhóm Zalo chỉ có "
               "trong ảnh; link nhóm Zalo có trong văn bản. Trang Tài nguyên số và trang Liên hệ (Bộ phận Dịch vụ hỗ trợ học tập) vẫn ghi số "
               "cũ 2215 3287. Thông báo thay đổi không gian ghi hotline là \"(84) 088 869 2189\".",
        },
        "must": ["(84-24) 088 869 2189", "(84-24) 2215 3287", "https://zalo.me/g/n5y3jjboycp1trjawapb"],
    },
    "tb-thu-vien-thay-doi-khong-gian-2026": {
        "topic": "23_thu_vien", "label": "Thông báo thay đổi không gian phục vụ Thư viện (library.hust.edu.vn)",
        "doc_type": "thong_bao",
        "sections": [("Tạm đóng tầng 4 thư viện: phòng đọc, phòng tự học, phòng học nhóm thay thế (dự kiến 10/11–10/12/2026)", None, None)],
        "notes": {
            0: "trang library.hust.edu.vn không ghi ngày đăng. Thông báo **tạm thời**: thời gian dự kiến 10/11/2026–10/12/2026 (trang ghi "
               "\"10/112026- 10/12/2026\", thiếu dấu \"/\"); sau 10/12/2026 cần hỏi lại Thư viện. Mã QR để dùng tài liệu thư viện chỉ có "
               "trong ảnh, không có link trong văn bản. Các trang khác nêu chỗ ở tầng 4 (phòng đọc 402, 411, 419; quầy P411 đặt phòng học "
               "nhóm; trả tài liệu in house ở phòng 411; P404) có thể không áp dụng trong thời gian này.",
        },
        "must": ["P313, P526", "P301, P303, P509, P518", "P501 – P508", "(84) 088 869 2189"],
    },
    # Pages found by the outside-source search of 2026-11-25 (nodes 425, 402, 1079).
    "hd-thu-vien-gio-phuc-vu-2026": {
        "topic": "23_thu_vien", "label": "Giờ phục vụ của Thư viện (library.hust.edu.vn)",
        "sections": [("Giờ mở cửa thư viện: phòng đọc, phòng mượn, phòng tự học 301, 303, 401, 418 (kể cả thứ 7, "
                      "Chủ nhật) và phòng đọc chuyên ngành ngoài giờ", None, None)],
        "notes": {0: U + "; " + FLOOR4 + ": các phòng 401, 418, 402, 411, 419 ở tầng 4."},
        "must": ["08h00 – 12h00", "13h30 – 17h30", "8h00- 21h00", "8h00- 19h00", "08h00 – 16h00"],
    },
    "hd-thu-vien-noi-quy-2026": {
        "topic": "23_thu_vien", "label": "Nội quy Thư viện (library.hust.edu.vn)",
        "sections": [("Nội quy thư viện: thẻ hợp lệ, không ăn uống, không dùng điện thoại, không giữ chỗ quá 15 phút, "
                      "gửi cặp túi, số tài liệu được lấy mỗi lần", None, None)],
        "notes": {0: U + ". Trang không nêu mức phạt cụ thể (khoản 11: \"tùy theo mức độ mà có hình thức xử lý thích hợp\")."},
        "must": ["15 phút", "Thẻ sinh viên ĐHBKHN", "02 cuốn sách"],
    },
    "hd-thu-vien-chinh-sach-tai-nguyen-so-2026": {
        "topic": "23_thu_vien", "label": "Chính sách phục vụ bạn đọc tại trang Tài nguyên số (library.hust.edu.vn)",
        "sections": [("Quyền đọc toàn văn Tài nguyên số của thư viện (tài khoản MS Office365) và quyền của bạn đọc "
                      "ngoài trường", None, None)],
        "notes": {0: U + ". Trang không nói riêng về truy cập từ ngoài trường; điều kiện nêu là đã được cấp tài khoản "
                     "MS Office365 và \"trong thời gian học tập và làm việc\" tại Đại học."},
        "must": ["MS Office365", "Xem thông tin thư mục và tóm tắt tài liệu"],
    },
}


def lines_of(body: list[str]) -> list[str]:
    return join_bare_links(tidy(join_parens(body)))


def main(sid: str) -> None:
    spec = SPECS[sid]
    meta, lines = load(sid)
    # Some pages store Vietnamese with detached tone marks (NFD); students type NFC.
    lines = [unicodedata.normalize("NFC", line) for line in lines]
    meta["title"] = unicodedata.normalize("NFC", meta["title"])
    assert lines[0] == meta["title"], lines[0]
    sections = []
    for i, (heading, first, last) in enumerate(spec["sections"]):
        body = lines_of(lines[1:] if first is None else cut(lines, first, last))
        note = spec.get("notes", {}).get(i, spec.get("note", UNDATED))
        # A line without closing punctuation (a title, an address line) is its own paragraph, as in
        # _ctt_page.section, so it does not read as a PDF line wrapped into the next one. A ")" ends a line too often
        # mid-sentence here ("(dự kiến …)"), so it does not count; step lines ("b1.", "2.") stay one list.
        text = "".join(line + ("\n" if re.search(r"[.:;!?”]$", line) or line.startswith(("-", "+", "|"))
                               or re.match(r"(?:[a-zđ]\d*|\d+)[.)]\s", line, re.I) else "\n\n")
                       for line in body).strip()
        sections.append(f"## {heading} — {spec['label']}\n\n{text}\n\nGhi chú biên tập: {note}")
    joined = "\n".join(sections)
    for needle in spec["must"]:
        assert needle in joined, (sid, needle)
    check_numbers(sections, lines)
    data = front(sid, meta, meta["title"], None, None,
                 f"Trang Thư viện ĐHBK Hà Nội (library.hust.edu.vn, {meta['url'].rsplit('/', 1)[-1]}), chép nguyên văn theo mục.",
                 doc_type=spec.get("doc_type", "huong_dan"))
    if spec.get("issued_on"):
        data.update(issued_on=spec["issued_on"], validity=spec.get("validity", "hien_hanh"))
    write_update(sid, spec["topic"], data, sections)
    print(f"{sid}: {len(sections)} sections")


if __name__ == "__main__":
    main(sys.argv[1])
