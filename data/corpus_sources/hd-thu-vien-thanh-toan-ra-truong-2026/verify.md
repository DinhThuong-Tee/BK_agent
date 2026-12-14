# Đối chiếu hd-thu-vien-thanh-toan-ra-truong-2026

- Nguồn: trang web https://library.hust.edu.vn/vi/node/61 (library.hust.edu.vn, node 61, "Thủ tục thanh toán ra Trường"), tải bằng `scripts/fetch_library_pages.py` ngày 2026-11-24;
  `source.html` (gitignored) SHA-256 `7483a095c6cceb781f02f5bf868de938f1b1852f0322a397e23d3c4e28363361`; văn bản thân bài ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**.
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_library_page.py`, `cut` của `_ctt_page.py`),
  chỉ nối các mảnh bị HTML tách dòng (link, e-mail, "(", ":"); mọi con số trong thân mục được assert có trên trang, các chuỗi `must` được assert có trong bản clean.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang).
- Ảnh: đã đếm thẻ `<img>` trong thân bài của `source.html` (2 ảnh).
- 1 dòng của `extracted.txt` có chữ Việt dạng tổ hợp (NFD, dấu tách khỏi chữ); importer hiện không chuẩn hóa NFC. Đã chạy thử spec với cả văn bản gốc và văn bản chuẩn hóa NFC: cả hai đều qua.
- Trang có 2 ảnh (data URI) ngay sau hai dòng "…khi đã hoàn tất thủ tục trên:" và "…khi chưa hoàn tất thủ tục trên:": trạng thái công nợ trên Cổng TT Sinh viên chỉ có trong ảnh; không chép → ghi chú mục 1.
- So với câu hỏi thường gặp câu 8 (mang thẻ và giấy thanh toán ra trường đến P.111): ghi chú mục 1 nêu thêm.
