# Đối chiếu hd-tu-van-tam-ly-2026 — PHÒNG TƯ VẤN HỌC TẬP & TÂM LÝ SINH VIÊN

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/98/phong-tu-van-hoc-tap-tam-ly-sinh-vien (DocumentID 98), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `e93104981ec00b5f1064b401b6402ef20fc07955e6321b75f8dae3d3c5b3c9c2`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-10-29 10:48:01 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown) giữa hai dòng mốc;
  chuẩn hóa Unicode NFC (một số chữ trong HTML ở dạng tổ hợp NFD). Mọi con số trong thân mục được assert có trên trang.
  Dòng "Ghi chú biên tập" (nếu có) không phải chữ của trang.
