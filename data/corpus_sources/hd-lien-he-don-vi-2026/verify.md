# Đối chiếu hd-lien-he-don-vi-2026 — Liên hệ, giải đáp thắc mắc (làm gì? ở đâu?)

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/80/lien-he-giai-dap-thac-mac-lam-gi-o-dau (DocumentID 80), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `2871a1b5f19e82c6417d8a4b39c46059893674c622a020f184aba110714d04ea`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-07-29 17:11:07 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown) giữa hai dòng mốc;
  chuẩn hóa Unicode NFC (một số chữ trong HTML ở dạng tổ hợp NFD). Mọi con số trong thân mục được assert có trên trang.
  Dòng "Ghi chú biên tập" (nếu có) không phải chữ của trang.
- Bảng lịch trực cố vấn học tập (11 dòng) chép nguyên văn; các email cán bộ là địa chỉ công vụ @hust.edu.vn in trên trang.
- Bài cũ cùng tên (DocumentID 53, tạo 2025; DocumentID 79, tạo 2021) không nhập.
- 2026-11-15: đọc lại qua API ba bài "Liên hệ, giải đáp thắc mắc" (DocumentID 80), "Hướng dẫn làm thủ tục thanh toán ra Trường" (73), "Ban Đào tạo hướng dẫn thủ tục…" (69). TimeCreate không đổi; chỉ so các cụm ghi phòng Ban Đào tạo: vẫn lần lượt "Phòng 106 – 108 nhà C1", "202 Nhà C1", "Phòng 109 nhà C1"/"tầng 1 nhà C1". Ghi chú biên tập về mâu thuẫn này thêm vào importer (`BDT_ROOMS`). Không so lại phần còn lại của bài.
