# Đối chiếu hd-tra-ho-so-ra-truong-2026 — Hướng dẫn trả hồ sơ SV ra trường

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/124/huong-dan-tra-ho-so-sv-ra-truong (DocumentID 124), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `210bf68d97e64df4b0dada4db8e3884c709030f2b1bb29c799716dd05c561b67`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-09-30 11:17:59 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown);
  chuẩn hóa Unicode NFC. Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
