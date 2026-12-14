# Đối chiếu hd-hoc-ba-2026 — Hướng dẫn chụp, công chứng, mượn và rút học bạ trong hồ sơ sinh viên

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/100/huong-dan-chup-cong-chung-muon-va-rut-hoc-ba-trong-ho-so-sinh-vien (DocumentID 100), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `cf89394978c258d7fe8b2fc4b7003dd645a22ec090914201afa3a326e88109f0`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-07-29 17:10:27 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown);
  chuẩn hóa Unicode NFC. Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
