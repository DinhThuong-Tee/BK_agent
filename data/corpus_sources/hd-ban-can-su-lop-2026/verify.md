# Đối chiếu hd-ban-can-su-lop-2026 — Đăng ký tham gia Ban cán sự lớp

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/101/dang-ky-tham-gia-ban-can-su-lop (DocumentID 101), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-23; `source.html` (gitignored) SHA-256 `9e75d613cece7a8c92fe85d810765c6bc7a09da264643f41e36934e2be71d157`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-08-09 09:25:37 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML); chuẩn hóa Unicode NFC.
  Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
- Đã so thêm: trong `source.html`, nút đăng ký lồng hai thẻ link (`https://forms.office.com/r/MvfkrXZmSB` bên ngoài, `https://forms.cloud.microsoft/r/LPSpg26H0B` bên trong); `extracted.txt` chỉ giữ link ngoài. Chưa mở form nào.
