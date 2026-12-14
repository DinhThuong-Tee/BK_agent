# Đối chiếu hd-ktx-nha-tro-2026 — Đăng ký ở ký túc xá và tìm nhà trọ

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/48/dang-ky-o-ky-tuc-xa-va-tim-nha-tro (DocumentID 48), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `4f0b5ce116f301e21183a170369d0b525ec6783aaf6f800b8a4d780c8eb8fc0f`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-08-09 09:42:04 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown) giữa hai dòng mốc;
  chuẩn hóa Unicode NFC (một số chữ trong HTML ở dạng tổ hợp NFD). Mọi con số trong thân mục được assert có trên trang.
  Dòng "Ghi chú biên tập" (nếu có) không phải chữ của trang.
- Bài ghi "Năm học 2026-2027 … khoảng 1.000 chỗ ở trong KTX cho sinh viên khóa 70"; giữ nguyên (notes/can-quyet-dinh.md mục 17).
- Bài "Hướng dẫn tìm nhà trọ" (DocumentID 99, tạo 30/7/2026) trùng nội dung phần nhà trọ của bài này; không nhập riêng.
