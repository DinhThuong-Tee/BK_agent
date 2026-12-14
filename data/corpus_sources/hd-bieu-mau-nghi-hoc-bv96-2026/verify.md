# Đối chiếu hd-bieu-mau-nghi-hoc-bv96-2026

- Nguồn: trang web https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=96 (ctt.hust.edu.vn, bài viết 96), tải bằng `scripts/fetch_ctt_pages.py` ngày 2026-11-14;
  `source.html` (gitignored) SHA-256 `a18c2c54c00bab358c3b97893eb1fe7113543d101e5fcad7ee5ec8c09c0fdaa1`; văn bản cột bài viết ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**
  (quyết định của người dùng 14/11/2026, notes/can-quyet-dinh.md mục 14).
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_ctt_page.py: cut`),
  chỉ nối các mảnh bị HTML tách dòng ("(", ":", "“…”", "1-"); mọi con số trong thân mục được assert có trên trang.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang) nêu trang không ghi ngày và các điểm dưới đây.
- 7 biểu mẫu; cả 7 link đều dẫn tới cùng trang sổ tay `sv-ctt.hust.edu.vn/#/so-tay-sv/69/…` (không phải file).
- `scripts/audit_corpus_sources.py`: các số ghi "không thấy trong nguồn" chỉ đến từ dòng "Ghi chú biên tập" (năm truy cập 2026, số bài viết khác, khóa) và từ chuỗi mã hóa trong link (`%20`, mã SharePoint); số trong nội dung trang đều được importer assert có trên trang.
