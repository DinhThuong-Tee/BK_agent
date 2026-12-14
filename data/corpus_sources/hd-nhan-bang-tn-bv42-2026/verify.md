# Đối chiếu hd-nhan-bang-tn-bv42-2026

- Nguồn: trang web https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=42 (ctt.hust.edu.vn, bài viết 42), tải bằng `scripts/fetch_ctt_pages.py` ngày 2026-11-14;
  `source.html` (gitignored) SHA-256 `9ad35a4a7d895a891dc4b6a4c3a3ed06ecc288e065e3bdbf1b8ba7160b015a51`; văn bản cột bài viết ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**
  (quyết định của người dùng 14/11/2026, notes/can-quyet-dinh.md mục 14).
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_ctt_page.py: cut`),
  chỉ nối các mảnh bị HTML tách dòng ("(", ":", "“…”", "1-"); mọi con số trong thân mục được assert có trên trang.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang) nêu trang không ghi ngày và các điểm dưới đây.
- **Mâu thuẫn** với bài viết 35517/35518: trang này ghi "Đối với sinh viên từ khóa 45 đến khóa 50 phải trình chứng chỉ giáo dục thể chất và giáo dục quốc phòng"; 35517/35518 ghi "từ khoá 45 trở về trước phải trình chứng chỉ quân sự, thể dục". Giữ nguyên cả hai (notes/can-quyet-dinh.md mục 15).
- `scripts/audit_corpus_sources.py`: các số ghi "không thấy trong nguồn" chỉ đến từ dòng "Ghi chú biên tập" (năm truy cập 2026, số bài viết khác, khóa) và từ chuỗi mã hóa trong link (`%20`, mã SharePoint); số trong nội dung trang đều được importer assert có trên trang.
- 14/11/2026 (quyết định mục 20): bản clean chuyển sang `data/corpus_review/` (không index) vì bảng thủ tục Ban Đào tạo 17/10/2026 (hd-thu-tuc-ban-dao-tao-2026) có thông tin mới hơn; importer `--index` để đưa lại.
