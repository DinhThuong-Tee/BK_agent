# Đối chiếu hd-bao-hiem-than-the-k71-2026 — [K71] Bảo hiểm thân thể tự nguyện dành cho Tân sinh viên

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/136/k71-bao-hiem-than-the-tu-nguyen-danh-cho-tan-sinh-vien (DocumentID 136), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `4ad22ffcc9c6d2337a79b7710ac523e922b268f95f664400fd6477c082df51dd`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-07-30 13:52:51 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown) giữa hai dòng mốc;
  chuẩn hóa Unicode NFC (một số chữ trong HTML ở dạng tổ hợp NFD). Mọi con số trong thân mục được assert có trên trang.
  Dòng "Ghi chú biên tập" (nếu có) không phải chữ của trang.
