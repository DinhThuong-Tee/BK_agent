# Đối chiếu hd-tai-lieu-hoc-tap-2026 — Tài liệu học tập

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/67/tai-lieu-hoc-tap (DocumentID 67), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `7eaec9388ee9c106483e08de22c2f4584123e749b33d75c4f42420d2067b7f90`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-08-09 09:44:53 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML); chuẩn hóa Unicode NFC.
  Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
