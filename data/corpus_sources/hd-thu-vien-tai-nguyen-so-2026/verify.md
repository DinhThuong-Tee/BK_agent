# Đối chiếu hd-thu-vien-tai-nguyen-so-2026

- Nguồn: trang web https://library.hust.edu.vn/vi/node/52 (library.hust.edu.vn, node 52, "Hướng dẫn sử dụng trang Tài nguyên số"), tải bằng `scripts/fetch_library_pages.py` ngày 2026-11-24;
  `source.html` (gitignored) SHA-256 `f6ca7291a1572526ea9bfb31d8972ce8144cda5533b13721ee163221b3173ec0`; văn bản thân bài ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**.
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_library_page.py`, `cut` của `_ctt_page.py`),
  chỉ nối các mảnh bị HTML tách dòng (link, e-mail, "(", ":"); mọi con số trong thân mục được assert có trên trang, các chuỗi `must` được assert có trong bản clean.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang).
- Ảnh: đã đếm thẻ `<img>` trong thân bài của `source.html` (0 ảnh).
- 3 dòng của `extracted.txt` có chữ Việt dạng tổ hợp (NFD, dấu tách khỏi chữ); importer hiện không chuẩn hóa NFC. Đã chạy thử spec với cả văn bản gốc và văn bản chuẩn hóa NFC: cả hai đều qua.
- Trang không có ảnh trong thân bài.
- Câu khuyến cáo trích dẫn tài liệu và dòng "Thông tin tư vấn vui lòng liên hệ:" bị HTML tách thành từng mảnh chữ (36 dòng); không đưa vào mục. Ghi chú mục 0 chép câu khuyến cáo đọc liền các mảnh.
- Hai file hướng dẫn (đăng nhập, tìm kiếm) chỉ là link, không tải. Trang không nói về truy cập từ xa.
- Đối chiếu với thông báo `tb-thu-vien-hotline-2026`: số (84-24) 2215 3287 được thông báo thay bằng hotline (84-24) 088 869 2189 từ tháng 11/2026; ghi chú nêu điều này.
