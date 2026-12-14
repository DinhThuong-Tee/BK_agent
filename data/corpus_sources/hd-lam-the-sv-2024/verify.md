# Đối chiếu hd-lam-the-sv-2024 — Lưu ý khi làm thẻ

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/106/luu-y-khi-lam-the (DocumentID 106), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `dd6f00622882863d5f0a43608103dc888576cbf993218d031e66fdab8d990d70`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2024-09-09 10:13:56 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown);
  chuẩn hóa Unicode NFC. Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
- Bài tạo 09/9/2024 → `validity: chua_xac_nhan_hieu_luc`.
