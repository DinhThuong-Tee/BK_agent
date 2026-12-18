"""Shared importer for CTSV handbook articles fetched by scripts/fetch_ctsv_handbook.py.

Each article in SPECS lists its topic and sections. A section is (heading, first line, last line):
its body is the article's extracted text from the line starting with `first` through the line
starting with `last`, verbatim (Markdown tables kept). `issued_on` is the article's own CMS
creation time (TimeCreate), stated in the scope; per-article editorial notes record conflicts
or oddities without changing the text. Thin per-source importers call main(source_id).
"""

from pathlib import Path
import json
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import cut
from scripts.importers._vn_pdf import load_meta, write_update

import tiktoken

ROOT = Path(__file__).resolve().parents[2]
CURRENT = "hien_hanh"
BUDGET = 330  # o200k tokens per table part (the builder adds ~200 tokens of context per chunk)
ENCODE = tiktoken.get_encoding("o200k_base").encode

BDT_ROOMS = ("Ban Đào tạo: ba bài sổ tay CTSV ghi phòng khác nhau — \"Liên hệ, giải đáp thắc mắc\" (tạo 29/7/2026): \"Phòng 106 – 108 nhà C1\"; \"Hướng dẫn làm thủ tục thanh toán ra Trường\" (tạo 29/7/2026): \"202 Nhà C1\" (nộp học phí); \"Ban Đào tạo hướng dẫn thủ tục…\" (tạo 17/10/2026, mới nhất): \"Phòng 109 nhà C1\" và \"tầng 1 nhà C1\". Đọc lại cả ba bài trên trang ngày 15/11/2026: vẫn như trên. Khi nêu nơi nộp đơn tại Ban Đào tạo, dùng phòng 109 nhà C1 theo bài mới nhất và nói rõ có bài khác ghi phòng khác.")

SPECS = {
    "hd-ktx-nha-tro-2026": {
        "topic": "19_nha_o", "label": "Ký túc xá và nhà trọ (sổ tay CTSV)",
        "sections": [
            ("Đăng ký ở Ký túc xá Bách khoa và KTX Pháp Vân", "Thấu hiểu những khó khăn", "Nếu các bạn có nhu cầu ở KTX Pháp Vân"),
            ("Tìm nhà trọ: nhóm Facebook Hội Sinh viên và ứng dụng iCTSV", "Bên cạnh đó, các bạn sinh viên có thể tìm kiếm Nhà trọ", "Ban CTSV"),
        ],
        "notes": {0: "bài ghi \"Năm học 2026-2027, Nhà trường dành khoảng 1.000 chỗ ở trong KTX cho sinh viên khóa 70\" "
                    "đúng như trên trang (bài tạo ngày 09/8/2026); chưa đối chiếu được đây là khóa 70 hay khóa 71."},
        "must": ["khoảng 1.000 chỗ ở trong KTX", "ktx.hust.edu.vn"],
    },
    "hd-kham-benh-tram-y-te-2026": {
        "topic": "20_bhyt", "label": "Khám chữa bệnh tại Trung tâm Y tế Bách khoa (sổ tay CTSV)",
        "sections": [("Giấy tờ cần mang và quy trình 6 bước khám, chữa bệnh", "Sinh viên cần khám, chữa bệnh", "Bước 6")],
        "must": ["số 5 Phố Tạ Quang Bửu"],
    },
    "hd-bhyt-2026": {
        "topic": "20_bhyt", "label": "BHYT sinh viên năm 2026 và 2027 (sổ tay CTSV)",
        "sections": [
            ("Mua BHYT: K71 (15 tháng) và khóa cũ K70 trở về trước (12 tháng)", "I. Mua BHYT", "- Hình thức nộp tiền: Sinh viên nộp tiền mua Bảo hiểm y tế cùng với học phí."),
            ("Mua BHYT các đợt bổ sung theo quý và tư vấn BHYT", "3. Mua BHYT các đợt bổ sung", "- Email"),
            ("Sử dụng thẻ BHYT, đổi nơi khám chữa bệnh ban đầu và quy trình khám", "II. Sử dụng thẻ BHYT", "- Bước 6"),
        ],
        "must": ["853.875 đồng", "683.100 đồng", "56.925 đồng/tháng", "SV 401"],
    },
    "hd-bhyt-k71-2026": {
        "topic": "20_bhyt", "label": "BHYT bắt buộc cho sinh viên K71 (sổ tay CTSV)",
        "sections": [
            ("Thời gian, số tiền, cách nộp và nơi đăng ký khám chữa bệnh ban đầu", "Theo Luật Bảo hiểm Y tế", "Một số lưu ý:"),
            ("Lưu ý: tiền thừa, thân nhân bộ đội/công an, tra cứu mã số BHXH", "- Tất cả sinh viên cần nộp", "Sinh viên cần tư vấn"),
        ],
        "must": ["853.875 đồng", "chưa quá hạn 3 tháng"],
    },
    "hd-bao-hiem-than-the-k71-2026": {
        "topic": "20_bhyt", "label": "Bảo hiểm thân thể tự nguyện K71 (sổ tay CTSV)",
        "sections": [
            ("Phí, số tiền và quyền lợi bảo hiểm (PJICO)", "Nhằm đáp ứng nhu cầu", "Bảo hiểm miễn phí"),
            ("Thủ tục thanh toán, thời gian đóng phí và hiệu lực", "IV", "Hiệu lực Bảo hiểm"),
        ],
        "notes": {0: "đây là bảo hiểm **tự nguyện** của công ty bảo hiểm PJICO do Ban CTSV giới thiệu, khác với BHYT bắt buộc."},
        "must": ["200.000 đồng/4 năm", "10.000.000 đồng"],
    },
    "hd-cap-giay-to-sv-2026": {
        "topic": "16_ho_so_giay_to", "label": "Cấp giấy tờ cho sinh viên (sổ tay CTSV)",
        "sections": [("Đăng ký trên eHUST/qldt, thời gian xử lý và nơi nhận giấy tờ", "1. Cách thức đăng ký", "Sinh viên đăng ký Giấy tờ do Trường/Khoa cấp")],
        "must": ["sau 2 ngày làm việc", "05 ngày làm việc", "Phòng 102 nhà C1"],
    },
    "hd-the-gui-xe-xe-buyt-2026": {
        "topic": "22_di_chuyen", "label": "Vé xe buýt tháng và thẻ gửi xe (sổ tay CTSV)",
        "sections": [
            ("Các tuyến xe buýt đến trường", "I. Làm vé xe buýt tháng", "Tuyến 41"),
            ("Đăng ký vé xe buýt tháng ưu tiên sinh viên trên ứng dụng Thẻ vé Giao thông HN", "2. Cách thức làm vé xe buýt tháng", "Bạn có thể xem Hướng dẫn hình ảnh"),
            ("Thẻ gửi xe trong trường và mức phí gửi xe", "II. Làm thẻ gửi xe", "Địa chỉ Trung tâm Dịch vụ và hỗ trợ Bách khoa"),
        ],
        "notes": {2: "bài này ghi địa chỉ Trung tâm Dịch vụ và hỗ trợ Bách khoa là \"Phòng 102 nhà D3-5\"; bài \"Sử dụng thẻ sinh viên để gửi xe "
                    "đạp, xe máy\" (sổ tay, tạo 15/9/2025) ghi văn phòng Trung tâm ở \"P101-B9 KTX\" — giữ nguyên cả hai."},
        "must": ["Tuyến 03A", "Thẻ vé Giao thông HN", "| Xe máy sau 18h | 4.000 | 4.000 |"],
    },
    "hd-gui-xe-the-sv-2025": {
        "topic": "22_di_chuyen", "label": "Gửi xe bằng thẻ sinh viên (sổ tay CTSV, 2025)",
        "sections": [("Kích hoạt thẻ, nạp tiền gửi xe trực tuyến và mức phí", "Quy trình để tích hợp", "Xe máy, xe điện: 4.000")],
        "notes": {0: "bài tạo ngày 15/9/2025, nêu danh sách sinh viên K70; ghi văn phòng Trung tâm ở \"P101-B9 KTX\", còn bài 2026 "
                    "\"Hướng dẫn làm Thẻ gửi xe trong trường và làm vé xe buýt tháng\" ghi \"Phòng 102 nhà D3-5\" — giữ nguyên cả hai. "
                    "Ví dụ nội dung chuyển khoản trong bài (mã số, số điện thoại) là ví dụ mẫu của bài."},
        "validity": "chua_xac_nhan_hieu_luc",
        "must": ["50.000 đ/lần nạp thẻ", "113000087711"],
    },
    "hd-tu-van-tam-ly-2026": {
        "topic": "21_tu_van_tam_ly", "label": "Phòng Tư vấn học tập và tâm lý sinh viên (sổ tay CTSV)",
        "sections": [
            ("Giới thiệu, vai trò và hoạt động của Phòng tư vấn", "Phòng hỗ trợ, tư vấn học tập", "Lịch các hoạt động tuần tại Fanpages"),
            ("Đối tượng, cách đăng ký tham vấn và thông tin liên hệ", "Đối tượng", "Fanpage"),
        ],
        "must": ["Phòng 101 - C1", "19001510", "ssu@hust.edu.vn"],
    },
    "hd-lien-he-don-vi-2026": {
        "topic": "17_don_vi_lien_he", "label": "Liên hệ, giải đáp thắc mắc (sổ tay CTSV)",
        "sections": [
            ("Ban Đào tạo: liên hệ và các thủ tục giải quyết", "I. Ban Đào tạo", "Chi tiết hướng dẫn liên hệ"),
            ("Ban Công tác Sinh viên: liên hệ và các thủ tục giải quyết", "II. Ban Công tác Sinh viên", "Mọi thắc mắc liên quan"),
            ("Trường/khoa quản ngành và lịch trực cố vấn học tập", "III. Các Trường/ khoa quản ngành", "| Khoa Khoa học và CNGD"),
        ],
        "notes": {0: BDT_ROOMS},
        "must": ["Phòng 106 – 108 nhà C1", "024.3869.2008", "ctsv@hust.edu.vn"],
    },
    # Batch 2 (14/11/2026). (heading, None, None) = the whole article as one section.
    "hd-thu-tuc-ban-dao-tao-2026": {
        "topic": "17_don_vi_lien_he", "label": "Thủ tục, thắc mắc học tập và học phí gửi Ban Đào tạo (sổ tay CTSV)",
        "split_tables": True,
        "heading_column": 2,  # "Hạng mục viết tắt" ([Học phí], [Bản sao văn bằng], …) named in each part's heading
        # "Hạng mục" names each procedure in the student's words ("Xin nghỉ học dài hạn (bảo lưu)"): a question
        # "xin bảo lưu nộp ở đâu" must reach its row, not only the summary notes (coverage audit 2026-11-25).
        "name_column": 1,
        "sections": [
            ("Gửi đơn và câu hỏi tới Ban Đào tạo qua email: yêu cầu và cách đặt tiêu đề", "I. Giới thiệu chung", "Ví dụ: [Học phí]"),
            ("Hạng mục thủ tục, nơi nộp, email người tiếp nhận và mẫu đơn", "III. Hạng mục công việc", "| 42."),
        ],
        "notes": {0: BDT_ROOMS,
                  1: "bảng chép nguyên văn từ bài (cập nhật 17/10/2026); \"tại đây\" trên trang là link; địa chỉ link chép trong ngoặc ngay sau chữ. "
                    "Bài này mới hơn các trang ctt.hust.edu.vn không ghi ngày về nhận bằng, bản sao văn bằng, đính chính điểm."},
        "must": ["Phòng 109 nhà C1", "[Học phí] 20211234 Nguyễn Văn A", "| 35. | Nhận bằng tốt nghiệp"],
    },
    "hd-thanh-toan-ra-truong-2026": {
        "topic": "06_datn_tot_nghiep", "label": "Thủ tục thanh toán ra trường (sổ tay CTSV)",
        "sections": [("Thanh toán công nợ để nhận hồ sơ ra trường", None, None)],
        "notes": {0: BDT_ROOMS},
        "must": ["1 năm có 5 đợt tốt nghiệp", "Phòng 102 Nhà C1"],
    },
    "hd-tra-ho-so-ra-truong-2026": {
        "topic": "06_datn_tot_nghiep", "label": "Trả hồ sơ sinh viên ra trường (sổ tay CTSV)",
        "sections": [("Nhận học bạ, bằng, bảng điểm khi tốt nghiệp và rút hồ sơ khi thôi học", None, None)],
        "must": ["Phòng 924 - Thư viện Tạ Quang Bửu", "giấy ủy quyền"],
    },
    "hd-le-tot-nghiep-thang-9-2026": {
        "topic": "06_datn_tot_nghiep", "label": "Lễ tốt nghiệp và nhận hồ sơ đợt tháng 9/2026 (sổ tay CTSV)",
        "sections": [("Chuẩn bị, dự lễ tốt nghiệp và nhận hồ sơ tốt nghiệp", None, None)],
        "notes": {0: "bài dành cho đợt lễ tốt nghiệp tháng 9/2026 (đã diễn ra); các đợt sau có thể có hướng dẫn riêng."},
        "validity": "chua_xac_nhan_hieu_luc",
        "must": ["Hội trường C2"],
    },
    "hd-di-chuyen-nvqs-2025": {
        "topic": "16_ho_so_giay_to", "label": "Di chuyển nghĩa vụ quân sự khi nhập học (sổ tay CTSV)",
        "sections": [("Giấy giới thiệu di chuyển NVQS và tạm hoãn nghĩa vụ quân sự", None, None)],
        "validity": "chua_xac_nhan_hieu_luc",
        "must": ["tạm hoãn thực hiện nghĩa vụ quân sự", "nhaphoc.hust.edu.vn"],
    },
    "hd-hoc-ba-2026": {
        "topic": "16_ho_so_giay_to", "label": "Chụp, công chứng, mượn và rút học bạ (sổ tay CTSV)",
        "sections": [("Chụp ảnh, sao chứng thực, mượn và rút học bạ trong hồ sơ sinh viên", None, None)],
        "must": ["1. Chụp ảnh học bạ", "4. Rút học bạ"],
    },
    "hd-email-sinh-vien-2025": {
        "topic": "18_he_thong_so", "label": "Tài khoản email sinh viên (sổ tay CTSV)",
        "sections": [("Nhận, đăng nhập và sử dụng email @sis.hust.edu.vn", None, None)],
        "notes": {0: "tên và mã số trong ví dụ (\"Trần Bách Khoa\", 202512345) là ví dụ mẫu của bài. "
                     "Link cấp lại mật khẩu https://ctt.hust.edu.vn/account/resetpassword đã ngừng (HTTP 404, kiểm "
                     "2026-12-17; ctt.hust.edu.vn đóng từ 12/2026) và chưa có trang thay thế. Bài «Ban Đào tạo – Hướng "
                     "dẫn thủ tục, biểu mẫu, thắc mắc về học tập, học phí» (sổ tay mục 69, dòng 33) ghi: quên mật khẩu "
                     "thì đăng nhập bằng tài khoản email Office 365; thắc mắc về tài khoản Office 365 liên hệ Trung tâm "
                     "Chuyển đổi số, văn phòng 905A - TV Tạ Quang Bửu, điện thoại 024 38682203, email "
                     "office.cdt@hust.edu.vn. Bài này (tạo 9/2025) ghi Trung tâm ở phòng 817, SĐT 024.3868.1643, "
                     "024.3868.2203, email office-bknic@hust.edu.vn: khác bài mục 69 và danh bạ «Phòng ban – Trung tâm» "
                     "của hust.edu.vn (cùng ghi 905A, office.cdt@hust.edu.vn)."},
        "validity": "chua_xac_nhan_hieu_luc",
        "must": ["@sis.hust.edu.vn", "outlook.office.com"],
    },
    "hd-lam-the-sv-2024": {
        "topic": "16_ho_so_giay_to", "label": "Lưu ý khi làm thẻ sinh viên (sổ tay CTSV)",
        "sections": [("Thời gian nhận thẻ, giấy chứng nhận thay thẻ và nơi nhận thẻ", None, None)],
        "validity": "chua_xac_nhan_hieu_luc",
        "must": ["Phòng 103-C1"],
    },
    "hd-canh-giac-lua-dao-2026": {
        "topic": "25_viec_lam", "label": "Góc cảnh giác: các hình thức lừa đảo sinh viên (sổ tay CTSV)",
        "sections": [("Nhận diện và phòng tránh lừa đảo nhắm vào tân sinh viên", None, None)],
        "must": ["@hust.edu.vn", "Lừa đảo thuê phòng trọ"],
    },
    # Batch 3 (14/11/2026).
    "hd-notebooklm-hoc-tap-2026": {
        "topic": "29_ky_nang_hoc", "label": "Dùng NotebookLM để tự học và tìm hiểu quy chế (sổ tay CTSV, Ban Đào tạo)",
        "sections": [("NotebookLM: đăng nhập và tài liệu nên đưa lên để tìm hiểu quy chế", None, None)],
        "notes": {0: "ba chữ \"tại đây\" trên trang là link tới: tài liệu hướng dẫn NotebookLM (PDF trên ctt.hust.edu.vn), "
                    "sổ tay mục 68 \"Các Quy định và Biểu mẫu thường dùng\", và PDF \"Thủ thục_Biểu mẫu (kèm Quy chế ĐT)\" "
                    "trên ctt.hust.edu.vn (tên file như trên link)."},
        "must": ["https://notebooklm.google/", "BAN ĐÀO TẠO"],
    },
    "hd-tai-lieu-hoc-tap-2026": {
        "topic": "29_ky_nang_hoc", "label": "Tìm tài liệu học tập: Thư viện Tạ Quang Bửu, NXB Bách khoa (sổ tay CTSV)",
        "sections": [("Nơi tìm giáo trình, tài liệu tham khảo và mua sách", None, None)],
        "must": ["tvtqb@hust.edu.vn", "024 2215 3287", "nxbbk@hust.edu.vn"],
    },
    "hd-tim-thuc-tap-viec-lam-2026": {
        "topic": "25_viec_lam", "label": "Tìm thực tập, việc làm trên Cổng việc làm HUST (sổ tay CTSV)",
        "sections": [
            ("Đăng nhập work.hust.edu.vn và tìm, lọc tin tuyển dụng", "Cổng thông tin việc làm HUST", "Địa điểm làm việc"),
            ("Xem chi tiết tin, ứng tuyển, theo dõi hồ sơ và lời khuyên", "3. Xem chi tiết công việc", "Chúc bạn sớm tìm được"),
        ],
        "must": ["https://work.hust.edu.vn/#/", "@sis.hust.edu.vn", "Lịch sử ứng tuyển"],
    },
    "hd-ho-tro-sv-khuyet-tat-2026": {
        "topic": "32_gdqp_gdtc", "label": "Chính sách hỗ trợ sinh viên khuyết tật (sổ tay CTSV)",
        "sections": [("Miễn học phí, miễn thực hành GDQP-AN, miễn giảm GDTC và hỗ trợ sức khỏe tinh thần",
                      "I. Chính sách hỗ trợ về tài chính", "- Tư vấn tâm lý")],
        "notes": {0: "\"TẠI ĐÂY\" ở mục I là link tới sổ tay mục 62 (hồ sơ chế độ chính sách, miễn giảm học phí); "
                    "câu kết thúc bằng \"và\" như trên trang. Bài dẫn \"điều 61 Quy chế Tổ chức và quản lý đào tạo "
                    "(QĐ 8460/QĐ-ĐHBK ngày 20/8/2024)\"; kho chưa có văn bản QĐ 8460 để đối chiếu."},
        "must": ["P101-C1", "ssu@hust.edu.vn", "QĐ 8460/QĐ-ĐHBK ngày 20/8/2024"],
    },
    "hd-cong-thong-tin-sv-2026": {
        "topic": "18_he_thong_so", "label": "Cổng thông tin sinh viên ctt.hust.edu.vn (sổ tay CTSV)",
        "sections": [
            ("Sinh viên đăng nhập cổng ctt.hust.edu.vn bằng email trường cấp", "Giới thiệu chung", "Trong quá trình học tập tại trường"),
            ("Phụ huynh đăng nhập mục Dành cho phụ huynh bằng mã số sinh viên", "Hướng dẫn sử dụng tài khoản dành cho phụ huynh", "Nhập mã xác thực"),
            ("Các mục kết quả học tập trên cổng (tổng kết học kỳ, trung bình tích lũy, tín chỉ, mức cảnh báo)",
             "4) Màn hình sau khi đăng nhập xong", "Lưu ý: Quý vị phụ huynh"),
        ],
        # Decision 22b (14/11/2026): import part 4 with an editorial note on the differences from QĐ 5445.
        "inserts": {2: [("Trung bình tích lũy:", "[đã chép tay từ ảnh TypeImg=5 của bài]\n"
                         "| Trung bình tích lũy | < 1,0 | 1,0-1,49 | 1,5-1,99 | 2,0-2,49 | 2,5-3,19 | 3,2-3,59 | 3,6-4,0 |\n"
                         "|---|---|---|---|---|---|---|---|\n"
                         "| Xếp loại | Kém | Yếu | TB yếu | Trung bình | Khá | Giỏi | Xuất sắc |")]},
        "notes": {2: "phần này của bài khác Quy chế đào tạo 2025 (QĐ 5445/QĐ-ĐHBK, Điều về xếp loại học lực và cảnh báo học tập): "
                    "QĐ 5445 xếp loại < 1,0 Kém; 1,0-1,99 Yếu; 2,0-2,49 Trung bình; 2,5-3,19 Khá; 3,2-3,59 Giỏi; 3,6-4,0 Xuất sắc "
                    "(không có mức \"TB yếu\"), và buộc thôi học khi sinh viên bị cảnh báo học tập mức 3 lần thứ hai liên tiếp "
                    "(bài ghi \"bị cảnh báo Mức 3 sẽ không được tiếp tục học tập\"). Khi trả lời về xếp loại, cảnh báo, "
                    "thôi học: theo QĐ 5445. Cột đầu bảng ảnh không có nhãn; nhãn \"Trung bình tích lũy\"/\"Xếp loại\" là của biên tập."},
        "must": ["https://ctt.hust.edu.vn", "DÀNH CHO PHỤ HUYNH", "202405234"],
    },
}

# Batch 4 (23/11/2026): gaps found by the coverage audit (reports/corpus_gap_audit_2026-11-23.md).
# Not imported: DocumentID 126 (older 12/2025 copy of the Ban Đào tạo table, as decided for hd-thu-tuc-ban-dao-tao-2026),
# 31 (V2WORK project 2017–2020, no current service) and 143 (free e-book package 05/9–05/10/2026, expired).
SPECS.update({'hd-thu-vien-tqb-2026': {'topic': '23_thu_vien',
                          'label': 'Hướng dẫn sử dụng Thư viện Tạ Quang Bửu (sổ tay CTSV)',
                          'sections': [('Giờ mở cửa thư viện và số lượng sách, tài liệu, thư viện số',
                                        'Thư viện Tạ Quang Bửu là một trong những',
                                        'Thư viện hiện có trang Thư viện số'),
                                       ('Phòng đọc, phòng tự học, mượn giáo trình về nhà và các dịch vụ thư viện',
                                        '3. Dịch vụ',
                                        '4. Hướng dẫn sử dụng Thư viện')],
                          'notes': {0: 'giờ "8 giờ đến 21 giờ" (thứ 2–thứ 6) và "8 giờ đến 16 giờ" (thứ 7, Chủ nhật) '
                                       'là giờ mở cửa Thư viện theo bài này (tạo 30/7/2026); trang '
                                       'library.hust.edu.vn (hd-thuvien-2026) ghi riêng Phòng mượn giáo trình 111 '
                                       'phục vụ thứ Hai–thứ Sáu 08:00–11:30 và 13:30–17:00, sáng thứ Ba và thứ Sáu '
                                       'không phục vụ mượn trả — giữ nguyên cả hai.',
                                    1: 'câu "Trong bối cảnh dịch COVID, sinh viên có thể đặt mượn từ xa…" là chữ của '
                                       'bài, chưa xác nhận dịch vụ này còn áp dụng. "TẠI ĐÂY" là link tới file hướng '
                                       'dẫn trên SharePoint của trường (địa chỉ chép trong ngoặc); nội dung file '
                                       'chưa được đối chiếu.'},
                          'must': ['Mở cửa từ 8 giờ đến 21 giờ',
                                   'Mở cửa từ 8 giờ đến 16 giờ',
                                   'hơn 101.000 đầu sách',
                                   'thời gian mượn lên đến 3 tháng']},
 'hd-tam-tru-tam-vang-2026': {'topic': '19_nha_o',
                              'label': 'Thủ tục đăng ký tạm trú, tạm vắng (sổ tay CTSV)',
                              'sections': [('Đăng ký tạm trú khi ở ký túc xá hoặc nhà trọ sau nhập học', None, None)],
                              'notes': {0: 'bài ghi "cần chuẩn bị các giấy tờ sau" nhưng trên trang không có danh '
                                           'sách giấy tờ nào sau câu đó; danh sách giấy tờ nằm ở trang Cổng Dịch vụ '
                                           'công (link cuối bài, ngoài hust.edu.vn), chưa được đối chiếu. Bài không '
                                           'nói về thủ tục tạm vắng dù tiêu đề có.'},
                              'must': ['Công an xã/phường', 'ma_thu_tuc=1.004194']},
 'hd-tim-nha-tro-2026': {'topic': '19_nha_o',
                         'label': 'Hướng dẫn tìm nhà trọ (sổ tay CTSV)',
                         'sections': [('Tìm chỗ ở: KTX Bách khoa, nhà ở sinh viên Pháp Vân - Tứ Hiệp, nhóm nhà trọ '
                                       'và mục Nhà trọ trên ứng dụng iCTSV',
                                       None,
                                       None)],
                         'notes': {0: 'ảnh trong bài là ảnh minh họa lấy từ bài báo phunuvietnam.vn (link trong '
                                      'bài), không mang thông tin ngoài chữ.'},
                         'must': ['http://ktx.hust.edu.vn/',
                                  'https://www.facebook.com/hotrosinhvienbk',
                                  'vào mục Nhà trọ']},
 'hd-thu-tuc-thuong-gap-2026': {'topic': '16_ho_so_giay_to',
                                'label': 'Quy trình một số thủ tục thường gặp (sổ tay CTSV)',
                                'sections': [('Link hướng dẫn đăng ký học tập, phúc tra điểm, kiểm tra điều kiện tốt '
                                              'nghiệp, bằng bị mất, bản sao bằng và giấy tờ sinh viên',
                                              None,
                                              None)],
                                'notes': {0: 'mỗi "Xem tại đây" trên trang là link (địa chỉ chép trong ngoặc ngay '
                                             'sau chữ); nội dung các bài được link chưa được đối chiếu ở đây.'},
                                'must': ['baiviet=6129', 'baiviet=35518', 'https://sv-ctt.hust.edu.vn/#/so-tay-sv']},
 'hd-ban-can-su-lop-2026': {'topic': '28_hoat_dong',
                            'label': 'Đăng ký tham gia Ban cán sự lớp K71 (sổ tay CTSV)',
                            'sections': [('Ban cán sự lớp, Ban chấp hành Chi đoàn, Chi hội: vai trò và những điều '
                                          'cần lưu ý',
                                          'Ở đại học, Ban cán sự lớp',
                                          'Nhưng mặt khác'),
                                         ('Tự ứng cử làm cán bộ lớp K71: form đăng ký và phân công nhiệm vụ',
                                          'Sau khi xem xét và cân nhắc kỹ lưỡng',
                                          'Căn cứ vào thông tin bạn đăng ký')],
                            'notes': {1: 'trong HTML của trang, nút "Đăng ký tham gia Ban cán sự lớp K71 – Fill out '
                                         'form" lồng hai link: ngoài là https://forms.office.com/r/MvfkrXZmSB (chép '
                                         'trong ngoặc), trong là https://forms.cloud.microsoft/r/LPSpg26H0B; chưa '
                                         'xác nhận link nào đang mở. Form dành cho khóa K71.'},
                            'must': ['Ban cán sự lớp K71',
                                     'https://forms.office.com/r/MvfkrXZmSB',
                                     'giáo viên quản lý lớp']},
 'hd-office365-email-2026': {'topic': '18_he_thong_so',
                             'label': 'Office 365, MS Teams, wifi HUST và email do Đại học cấp (sổ tay CTSV)',
                             'sections': [('Tài khoản Office 365, MS Teams, wifi HUST và LMS: nội dung bộ tài liệu '
                                           'hướng dẫn',
                                           'Hiện tại các địa điểm trong khuôn viên',
                                           'Sinh viên đặc biệt lưu ý'),
                                          ('Email do Trường cấp: tạo mới, đổi mật khẩu và liên hệ Trung tâm Mạng '
                                           'Thông tin (hotline)',
                                           '6. Hướng dẫn sử dụng hệ thống email',
                                           'Email: office-bknic@hust.edu.vn')],
                             'notes': {0: 'bài (tạo 10/8/2026) vẫn nhắc "giai đoạn còn thực hiện giãn cách xã hội do '
                                          'ảnh hưởng của dịch Covid"; câu đó là chữ cũ của bài, không phải quy định '
                                          'học trực tuyến hiện hành.'},
                             'must': ['0243 868 2203', '0243 868 3188', '0243 668 1426', 'office-bknic@hust.edu.vn']},
 'hd-onedrive-2026': {'topic': '18_he_thong_so',
                      'label': 'Kiểm tra dung lượng và sao lưu OneDrive (sổ tay CTSV)',
                      'sections': [('OneDrive: kiểm tra dung lượng đã dùng, còn lại và dọn thùng rác',
                                    'Để kiểm tra dung lượng OneDrive',
                                    '(Khuyến nghị) Với những tệp'),
                                   ('OneDrive: sao lưu, tải dữ liệu về máy tính (đồng bộ hoặc tải qua web) và lưu ý '
                                    'dung lượng chung của Đại học',
                                    'II. Cách sao lưu dữ liệu OneDrive',
                                    'Hiện tổng dung lượng của Đại học')],
                      'notes': {0: 'bài ghi "tài khoản Microsoft 356" (đúng như trên trang; ở đoạn khác bài ghi '
                                   '"Microsoft 365").'},
                      'must': ['https://onedrive.live.com',
                               'Tối đa 10.000 mục/lần tải.',
                               'Tổng kích thước .zip ≤ 20 GB']},
 'hd-sv-nuoc-ngoai-2026': {'topic': '26_trao_doi_quoc_te',
                           'label': 'Quy định quản lý, hỗ trợ sinh viên nước ngoài (sổ tay CTSV)',
                           'sections': [('Sinh viên nước ngoài (lưu học sinh): phạm vi, đối tượng và link văn bản '
                                         'quy định',
                                         None,
                                         None)],
                           'notes': {0: 'câu c) bị cắt cụt ngay trên trang ("…trực thuộc ĐHBK Hà Nộ"). Bài không ghi '
                                        'số, ngày của văn bản quy định; toàn văn (tiếng Việt, tiếng Anh) nằm ở hai '
                                        'link Google Drive/Docs trong bài, kho chưa nhập.'},
                           'must': ['Lưu học sinh Hiệp định',
                                    'Lưu học sinh trao đổi',
                                    'https://drive.google.com/file/d/1kbAR6K4iKNMyOp0LKF9d7sOEI8FqF3im/view?usp=sharing']},
 'hd-chuyen-sinh-hoat-dang-2026': {'topic': '28_hoat_dong',
                                   'label': 'Chi bộ sinh viên và chuyển sinh hoạt Đảng (sổ tay CTSV)',
                                   'sections': [('Chi bộ sinh viên: cơ cấu, hoạt động, 8 chi bộ theo trường/khoa và '
                                                 'điều kiện kết nạp Đảng',
                                                 'I. Giới thiệu',
                                                 'Được giới thiệu từ tổ chức Đoàn'),
                                                ('Quy trình chuyển sinh hoạt Đảng về Đảng bộ ĐHBK Hà Nội và liên hệ '
                                                 'Văn phòng Đảng ủy',
                                                 'VI. Đảng viên là Sinh viên',
                                                 'Số điện thoại: 024.3869.2743')],
                                   'notes': {1: 'bước nộp hồ sơ ghi "Quét mã nhập thông tin đảng viên" nhưng bài '
                                                'trên trang không có ảnh mã nào.'},
                                   'must': ['Phòng 225 Nhà C1',
                                            '024.3869.2743',
                                            '02433.546.354',
                                            'vanthudukctdhcd@hanoi.gov.vn']},
 'tb-kham-suc-khoe-dau-khoa-2026': {'topic': '10_tan_sinh_vien',
                                    'label': 'Khám sức khỏe đầu khóa K71 (sổ tay CTSV)',
                                    'sections': [('Khám sức khỏe đầu khóa K71: đối tượng, link đăng ký lịch khám, '
                                                  'thời gian và địa điểm',
                                                  'Căn cứ vào Thông tư',
                                                  'Nếu sinh viên đang học GDQP'),
                                                 ('Giờ các kíp khám sức khỏe và nội dung khám',
                                                  'Lưu ý:',
                                                  'Khám chuyên khoa sức khỏe tâm thần')],
                                    'must': ['https://ctsv.hust.edu.vn/kham-suc-khoe',
                                             'Tầng 1 Thư viện Tạ Quang Bửu',
                                             'từ ngày 25/11/2026 - 9/12/2026',
                                             'Kíp 4: 15h00 - 17h00']},
 'hd-ho-so-nhap-hoc-k71-2026': {'topic': '10_tan_sinh_vien',
                                'label': 'Kê khai hồ sơ nhập học trực tuyến K71 (sổ tay CTSV)',
                                'sections': [('Kê khai thông tin nhập học trực tuyến, ảnh giấy tờ cần tải lên và in '
                                              'Phiếu kê khai',
                                              None,
                                              None)],
                                'notes': {0: 'bài ghi tên Fanpage là "Hướng dẫn nhập học K68 HUST" nhưng link đi tới '
                                             'facebook.com/nhaphocbkhnK71 (bài "Các hoạt động chính đầu khoá K71" '
                                             'gọi Fanpage này là "Hướng dẫn nhập học BKHN K71"). Bài dành cho đợt kê '
                                             'khai nhập học K71 (15/8 - 22/8/2026 theo bài "Các hoạt động chính đầu '
                                             'khoá K71"), đã qua.'},
                                'validity': 'chua_xac_nhan_hieu_luc',
                                'must': ['024 22153104', 'nhaphoc@hust.edu.vn', 'In phiếu']},
 'tb-lich-nop-ho-so-nhap-hoc-2026': {'topic': '10_tan_sinh_vien',
                                     'label': 'Lịch nộp hồ sơ nhập học K71 25 - 28/8/2026 (sổ tay CTSV)',
                                     'sections': [('Hồ sơ nhập học gồm giấy tờ gì: Phiếu kê khai, giấy chuyển nghĩa '
                                                   'vụ quân sự, minh chứng xét tuyển tài năng, xác thực chứng chỉ '
                                                   'tiếng Anh',
                                                   'I. Hồ sơ nhập học gồm có',
                                                   'Đối với những thí sinh đã sử dụng chứng chỉ ngoại ngữ'),
                                                  ('Các bước nộp hồ sơ nhập học và lịch nộp ngày 25 - 26/8/2026 theo '
                                                   'chương trình đào tạo',
                                                   'II. Quy trình và lịch nộp hồ sơ nhập học',
                                                   '15h00 - 17h00 Sinh viên Trường Kinh tế'),
                                                  ('Lịch nộp hồ sơ nhập học ngày 27 - 28/8/2026 theo chương trình '
                                                   'đào tạo, nộp hồ sơ muộn và nộp bổ sung giấy tờ',
                                                   'Sáng ngày 27/8/2026',
                                                   'Đề nghị các bạn sinh viên đi đúng lịch')],
                                     'notes': {0: 'lịch trong bài dành cho đợt nhập học K71 tháng 8/2026 (đã qua).',
                                               1: 'lịch trong bài dành cho đợt nhập học K71 tháng 8/2026 (đã qua).',
                                               2: 'lịch trong bài dành cho đợt nhập học K71 tháng 8/2026 (đã qua). '
                                                  'Bài ghi nơi nộp muộn là "Hội thảo C2" đúng như trên trang.'},
                                     'validity': 'chua_xac_nhan_hieu_luc',
                                     'must': ['https://clc.hust.edu.vn/dang-ky/',
                                              '24h00 ngày 22/8/2026',
                                              '7, 8, 9, 10, 11/9/2026',
                                              'PH1, PH2, PH3']},
 'hd-tuan-dinh-huong-k71-2026': {'topic': '10_tan_sinh_vien',
                                 'label': 'Tuần định hướng (sinh hoạt đầu khóa) tân sinh viên K71 (sổ tay CTSV)',
                                 'sections': [('Tuần định hướng học tập gồm những hoạt động gì: chuyên đề, không '
                                               'gian trải nghiệm, check-in',
                                               'I. Giới thiệu',
                                               'Thứ ba, không gian triển lãm'),
                                              ('Thời gian tuần định hướng, học trực tiếp 01 buổi, học trực tuyến bắt '
                                               'buộc trên MS Teams và link các buổi',
                                               'Thời gian: Từ ngày 7/9',
                                               'Buổi 10: https'),
                                              ('Nội dung buổi định hướng 1 - 6 (7 - 9/9/2026): quy chế, email, thư '
                                               'viện, học bổng, vay vốn, ngoại ngữ',
                                               'III. Chi tiết nội dung các buổi định hướng',
                                               'Chia sẻ yêu cầu, phương pháp'),
                                              ('Nội dung buổi định hướng 7 - 11 (10 - 27/9/2026): tâm lý, Portfolio, '
                                               'sinh viên 5 tốt, AI, an ninh, việc làm thêm, buổi theo ngành',
                                               'Ngày 10/09/2026',
                                               'Trao đổi về chuẩn đầu ra'),
                                              ('Bài kiểm tra quy chế sau tuần định hướng: không đạt phải học lại, '
                                               'thi lại; điểm danh tính điểm rèn luyện; tài liệu',
                                               'IV. Kiểm tra kiến thức',
                                               '2. Các bài nói')],
                                 'notes': {1: 'tuần định hướng K71 diễn ra 7/9 - 27/9/2026 (đã qua); bài chỉ ghi '
                                              'link trực tuyến cho buổi 5 đến buổi 10.'},
                                 'validity': 'chua_xac_nhan_hieu_luc',
                                 'must': ['https://tinyurl.com/SHCD-BX',
                                          'daotao.ai',
                                          'Từ ngày 7/9 đến 27/9/2026',
                                          'sinh viên không đạt bài kiểm tra sẽ phải học lại và thi lại']},
 'hd-hoat-dong-dau-khoa-k71-2026': {'topic': '10_tan_sinh_vien',
                                    'label': 'Các mốc hoạt động chính đầu khóa K71 (sổ tay CTSV)',
                                    'sections': [('Mốc thời gian đầu khóa K71: kê khai hồ sơ, nhập học, kiểm tra '
                                                  'tiếng Anh, khai giảng, định hướng, bắt đầu học',
                                                  None,
                                                  None)],
                                    'notes': {0: 'các mốc trong bài là của K71 năm 2026 (15/8 - 27/9/2026, đã qua).'},
                                    'validity': 'chua_xac_nhan_hieu_luc',
                                    'must': ['https://nhaphoc.hust.edu.vn/',
                                             '05/9/2026: Lễ khai giảng',
                                             '07/9 - 27/9/2026']},
 'hd-chuyen-sinh-hoat-doan-2026': {'topic': '28_hoat_dong',
                                   'label': 'Chuyển sinh hoạt Đoàn cho tân sinh viên K71 (sổ tay CTSV)',
                                   'sections': [('Giấy giới thiệu chuyển sinh hoạt Đoàn trong Sổ đoàn và khi bị mất '
                                                 'Sổ đoàn',
                                                 'Nhằm hỗ trợ các bạn tân sinh viên',
                                                 'Trường hợp sinh viên bị mất Sổ đoàn'),
                                                ('Chuyển sinh hoạt Đoàn trực tiếp từ trường THPT hay qua địa phương '
                                                 'cư trú (mốc 31/5/2026)',
                                                 'Quy trình chuyển sinh hoạt Đoàn',
                                                 'Trường hợp địa phương xác nhận'),
                                                ('Kiểm tra Sổ đoàn trước khi nộp, chuyển trên phần mềm Quản lý đoàn '
                                                 'viên và nộp Sổ đoàn cho Chi đoàn',
                                                 'Các nội dung cần kiểm tra',
                                                 'Sinh viên lưu ý theo dõi')],
                                   'notes': {1: 'bài ghi K71 "bắt đầu nhập học và tham gia sinh hoạt đầu khóa từ '
                                                'ngày 31/8/2026"; bài "Các hoạt động chính đầu khoá K71" ghi nộp hồ '
                                                'sơ nhập học 25/8 - 28/8/2026 và hoạt động định hướng đầu khóa 07/9 '
                                                '- 27/9/2026 — giữ nguyên cả hai.',
                                             2: 'bài dành cho K71 năm 2026; thời gian nộp Sổ đoàn dự kiến tuần đầu '
                                                'tháng 10/2026 (đã qua).'},
                                   'validity': 'chua_xac_nhan_hieu_luc',
                                   'must': ['31/5/2026', 'không quá 03 tháng', 'tuần đầu tháng 10/2026']}})


def main(sid: str) -> None:
    spec = SPECS[sid]
    meta, _ = load_meta(sid)
    text = (ROOT / "data/corpus_sources" / sid / "extracted.txt").read_text(encoding="utf-8")
    text = unicodedata.normalize("NFC", text)  # some handbook HTML uses decomposed (NFD) Vietnamese
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    assert lines[0] == unicodedata.normalize("NFC", meta["title"]), lines[0]
    created = meta["time_create"][:10]
    sections = []
    for i, (heading, first, last) in enumerate(spec["sections"]):
        body = lines[1:] if first is None else cut(lines, first, last)  # None: the whole article
        note = spec.get("notes", {}).get(i)
        text_lines = [l for l in body if not l.startswith("|")]
        rows = [l for l in body if l.startswith("|")]
        if spec.get("split_tables") and rows and len(ENCODE("\n".join(body))) > BUDGET:
            # Long table: text before it in part 1, then row groups that each repeat the header.
            assert body.index(rows[0]) + len(rows) == len(body), (sid, "table must end the section")
            header, data = rows[:2], rows[2:]
            parts, current = [], []
            for row in data:
                if current and len(ENCODE("\n".join(header + current + [row]))) > BUDGET:
                    parts.append(current)
                    current = []
                current.append(row)
            parts.append(current)
            for k, part in enumerate(parts, 1):
                lead = "\n".join(text_lines) + "\n\n" if k == 1 else ""
                first_tt, last_tt = part[0].split("|")[1].strip(), part[-1].split("|")[1].strip()
                rows_label = f"TT {first_tt}–{last_tt}"
                if spec.get("heading_column") is not None:
                    # Name the rows in the heading with the source's own short label column (e.g. "[Bản sao văn bằng]").
                    cells = [r.split("|")[spec["heading_column"] + 1].strip() for r in part]
                    labels = [m.group(0) for m in (re.match(r"\[[^\]]{1,40}\]", c) for c in cells) if m]
                    if labels:  # only the bracketed short labels; cells shifted by the HTML carry other text
                        rows_label += ": " + ", ".join(dict.fromkeys(labels))
                shown = heading
                if spec.get("name_column") is not None:
                    names = []
                    for r in part:
                        name = r.split("|")[spec["name_column"] + 1].strip()
                        name = re.sub(r"\s*\([^)]{25,}\)", "", name)  # long parenthetical notes stay in the row
                        names.append(name[:70].rsplit(" ", 1)[0] if len(name) > 70 else name)
                    joined = ""
                    for n in dict.fromkeys(n for n in names if n):  # keep the heading short (context budget)
                        if joined and len(joined) + len(n) > 110:
                            joined += "; …"
                            break
                        joined = f"{joined}; {n}" if joined else n
                    shown = f"Hạng mục thủ tục {joined}: nơi nộp, email người tiếp nhận, mẫu đơn"
                section = (f"## {shown} ({rows_label}) — {spec['label']}\n\n{lead}"
                           + "\n".join(header + part))
                if note:
                    section += f"\n\nGhi chú biên tập: {note}"
                sections.append(section)
            continue
        for after, inserted in spec.get("inserts", {}).get(i, []):  # hand transcriptions of images
            at = [k for k, line in enumerate(body) if line.startswith(after)]
            assert len(at) == 1, (sid, after)
            body = body[:at[0] + 1] + inserted.splitlines() + body[at[0] + 1:]
        out, in_table = [], False
        for line in body:  # blank line before and after a Markdown table
            if line.startswith("|") != in_table:
                out.append("")
                in_table = line.startswith("|")
            out.append(line)
        section = f"## {heading} — {spec['label']}\n\n" + "\n".join(out).strip()
        if note:
            section += f"\n\nGhi chú biên tập: {note}"
        sections.append(section)
    joined = "\n".join(sections)
    for needle in spec["must"]:
        assert needle in joined, (sid, needle)
    page = " ".join(lines)
    # Numbers in hand-transcribed image tables are not in the page text; they were checked against the image.
    transcribed = {l for items in spec.get("inserts", {}).values() for _, text in items for l in text.splitlines()}
    for number in re.findall(r"\d+(?:[.,/]\d+)*", "\n".join(l for s in sections for l in s.splitlines()
                                                         if not l.startswith(("## ", "Ghi chú biên tập:"))
                                                         and l not in transcribed)):
        assert number in page, (sid, number)
    front = {
        "source_id": sid,
        "title": unicodedata.normalize("NFC", meta["title"]),
        "doc_type": "huong_dan",
        "decision_number": None,
        "issued_on": created,
        "effective_from": None,
        "supersedes": [],
        "validity": spec.get("validity", CURRENT),
        "applies_to": {"level": ["dai_hoc"], "cohorts": None, "programs": None},
        "source_url": meta["url"],
        "linked_from": None,
        "retrieved_on": meta["retrieved_on"],
        "verification": "trang_web",
        "scope": f"Bài sổ tay CTSV (DocumentID {meta['document_id']}), ngày tạo bài {created}; nội dung chép nguyên văn theo mục.",
    }
    write_update(sid, spec["topic"], front, sections)
    print(f"{sid}: {len(sections)} sections")


if __name__ == "__main__":
    main(sys.argv[1])
