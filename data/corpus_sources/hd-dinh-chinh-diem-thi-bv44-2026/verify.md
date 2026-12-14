# Đối chiếu hd-dinh-chinh-diem-thi-bv44-2026

- Nguồn: trang web https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=44 (ctt.hust.edu.vn, bài viết 44), tải bằng `scripts/fetch_ctt_pages.py` ngày 2026-11-14;
  `source.html` (gitignored) SHA-256 `318b86ce53fc20607788bae626b232f39c6f1112b6cb669fec83de88a0234d1f`; văn bản cột bài viết ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**
  (quyết định của người dùng 14/11/2026, notes/can-quyet-dinh.md mục 14).
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_ctt_page.py: cut`),
  chỉ nối các mảnh bị HTML tách dòng ("(", ":", "“…”", "1-"); mọi con số trong thân mục được assert có trên trang.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang) nêu trang không ghi ngày và các điểm dưới đây.
- Quy trình dành cho giáo viên/đơn vị (không phải đơn của sinh viên).
- Giữ nguyên như trên trang: đánh số mục con "2.1" rồi "3.2"; "xác nhận của Khoa, Viên" (chính tả gốc).
- 2 link biểu mẫu `.docx` (maudinhchinhdiem-giangvienV2.docx, mauphuctra-giangvienV2_2.docx) ghi trong bảng; không tải, không nhập nội dung.
- `scripts/audit_corpus_sources.py`: các số ghi "không thấy trong nguồn" chỉ đến từ dòng "Ghi chú biên tập" (năm truy cập 2026, số bài viết khác, khóa) và từ chuỗi mã hóa trong link (`%20`, mã SharePoint); số trong nội dung trang đều được importer assert có trên trang.
