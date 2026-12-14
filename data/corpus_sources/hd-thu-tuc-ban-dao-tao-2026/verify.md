# Đối chiếu hd-thu-tuc-ban-dao-tao-2026 — [Ban Đào tạo] Hướng dẫn thủ tục, biểu mẫu, thắc mắc về học tập, học phí.

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-thu-tuc-bieu-mau-thac-mac-ve-hoc-tap-hoc-phi (DocumentID 69), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `9e7db415f685d3fa2ca1fec79a567b7d6ce432a6549e39f71f8edee8381d2d07`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-10-17 19:16:20 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown);
  chuẩn hóa Unicode NFC. Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
- Bảng 42 hạng mục chép nguyên văn, chia thành nhiều mục theo ngân sách token (mỗi mục lặp tiêu đề cột). Email cán bộ là địa chỉ công vụ @hust.edu.vn in trên trang.
- Bài "Hướng dẫn giải đáp các thắc mắc về học tập, học phí, tài khoản sis,.." (DocumentID 126, tạo 22/12/2025) là bản cũ hơn cùng nội dung; không nhập.
- 2026-11-15: đọc lại qua API ba bài "Liên hệ, giải đáp thắc mắc" (DocumentID 80), "Hướng dẫn làm thủ tục thanh toán ra Trường" (73), "Ban Đào tạo hướng dẫn thủ tục…" (69). TimeCreate không đổi; chỉ so các cụm ghi phòng Ban Đào tạo: vẫn lần lượt "Phòng 106 – 108 nhà C1", "202 Nhà C1", "Phòng 109 nhà C1"/"tầng 1 nhà C1". Ghi chú biên tập về mâu thuẫn này thêm vào importer (`BDT_ROOMS`). Không so lại phần còn lại của bài.
