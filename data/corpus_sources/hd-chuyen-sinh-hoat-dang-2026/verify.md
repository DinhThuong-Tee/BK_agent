# Đối chiếu hd-chuyen-sinh-hoat-dang-2026 — Chi bộ sinh viên và quy trình chuyển sinh hoạt Đảng.

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/115/chi-bo-sinh-vien-va-quy-trinh-chuyen-sinh-hoat-dang (DocumentID 115), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-23; `source.html` (gitignored) SHA-256 `1bde03f44bb0a9f1f8e7e752d5d6527cc59a3d23b907a2958a13b90634de56ba`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-08-24 14:44:20 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML); chuẩn hóa Unicode NFC.
  Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
- `source.html` không có thẻ ảnh (bước "Quét mã…" không kèm mã), không có link.
