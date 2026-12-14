# Đối chiếu hd-canh-giac-lua-dao-2026 — Góc cảnh giác

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/128/goc-canh-giac (DocumentID 128), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `8f38d63a4a1600137a1b9dcb1b1f0c54d6a105674f7b07f9dc2a4711d75248f4`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-08-11 09:30:56 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown);
  chuẩn hóa Unicode NFC. Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
