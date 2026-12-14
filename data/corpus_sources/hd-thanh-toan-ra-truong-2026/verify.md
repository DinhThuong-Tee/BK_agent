# Đối chiếu hd-thanh-toan-ra-truong-2026 — Hướng dẫn làm thủ tục thanh toán ra Trường

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/73/huong-dan-lam-thu-tuc-thanh-toan-ra-truong (DocumentID 73), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `fb2ef78428dd1ab141e4bdd9eeca46a1546c648c37f00aae56d77ea77bf47bea`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-07-29 17:09:21 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown);
  chuẩn hóa Unicode NFC. Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
- 2026-11-15: đọc lại qua API ba bài "Liên hệ, giải đáp thắc mắc" (DocumentID 80), "Hướng dẫn làm thủ tục thanh toán ra Trường" (73), "Ban Đào tạo hướng dẫn thủ tục…" (69). TimeCreate không đổi; chỉ so các cụm ghi phòng Ban Đào tạo: vẫn lần lượt "Phòng 106 – 108 nhà C1", "202 Nhà C1", "Phòng 109 nhà C1"/"tầng 1 nhà C1". Ghi chú biên tập về mâu thuẫn này thêm vào importer (`BDT_ROOMS`). Không so lại phần còn lại của bài.
