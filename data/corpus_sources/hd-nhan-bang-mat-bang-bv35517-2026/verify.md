# Đối chiếu hd-nhan-bang-mat-bang-bv35517-2026

- Nguồn: trang web https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=35517 (ctt.hust.edu.vn, bài viết 35517), tải bằng `scripts/fetch_ctt_pages.py` ngày 2026-11-14;
  `source.html` (gitignored) SHA-256 `ae84ad6c75ec50165563d0dd022b142cec667700cbbdf15ebacdb571320c8ae3`; văn bản cột bài viết ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**
  (quyết định của người dùng 14/11/2026, notes/can-quyet-dinh.md mục 14).
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_ctt_page.py: cut`),
  chỉ nối các mảnh bị HTML tách dòng ("(", ":", "“…”", "1-"); mọi con số trong thân mục được assert có trên trang.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang) nêu trang không ghi ngày và các điểm dưới đây.
- So với bài viết 35518 (cùng tiêu đề): mục 1 chỉ ghi "Trình chứng minh nhân dân.", không có dòng "Giấy thanh toán ra trường"; mục 2 ghi "Trình chứng minh nhân dân (Thẻ Căn cước công dân)". "quân sự , thể dục" có dấu cách trước dấu phẩy như trên trang.
- Mâu thuẫn với bài viết 42 về khóa phải trình chứng chỉ (notes/can-quyet-dinh.md mục 15).
- "Thời gian nhân giấy chứng nhận" giữ nguyên chính tả gốc.
- `scripts/audit_corpus_sources.py`: các số ghi "không thấy trong nguồn" chỉ đến từ dòng "Ghi chú biên tập" (năm truy cập 2026, số bài viết khác, khóa) và từ chuỗi mã hóa trong link (`%20`, mã SharePoint); số trong nội dung trang đều được importer assert có trên trang.
- 14/11/2026 (quyết định mục 20): bản clean chuyển sang `data/corpus_review/` (không index) vì bảng thủ tục Ban Đào tạo 17/10/2026 (hd-thu-tuc-ban-dao-tao-2026) có thông tin mới hơn; importer `--index` để đưa lại.
