# Đối chiếu hd-thu-vien-lien-he-2026

- Nguồn: trang web https://library.hust.edu.vn/vi/node/48 (library.hust.edu.vn, node 48, "Liên hệ"), tải bằng `scripts/fetch_library_pages.py` ngày 2026-11-24;
  `source.html` (gitignored) SHA-256 `085c5488aa48ca00f0907fe5590d6511f2d1aa09a726688b0d07d76e058262f4`; văn bản thân bài ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**.
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_library_page.py`, `cut` của `_ctt_page.py`),
  chỉ nối các mảnh bị HTML tách dòng (link, e-mail, "(", ":"); mọi con số trong thân mục được assert có trên trang, các chuỗi `must` được assert có trong bản clean.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang).
- Ảnh: đã đếm thẻ `<img>` trong thân bài của `source.html` (0 ảnh).
- 5 dòng của `extracted.txt` có chữ Việt dạng tổ hợp (NFD, dấu tách khỏi chữ); importer hiện không chuẩn hóa NFC. Đã chạy thử spec với cả văn bản gốc và văn bản chuẩn hóa NFC: cả hai đều qua.
- Trang không có ảnh trong thân bài.
- Form "THÔNG TIN YÊU CẦU" (họ tên, email, CAPTCHA…) cuối trang không vào mục.
- Địa chỉ "Phường Bạch Mai" so với câu hỏi thường gặp ("Quận Hai Bà Trưng") → ghi chú mục 0.
- Đối chiếu với thông báo `tb-thu-vien-hotline-2026`: số (84-24) 2215 3287 được thông báo thay bằng hotline (84-24) 088 869 2189 từ tháng 11/2026; ghi chú nêu điều này.
- Đối chiếu với thông báo `tb-thu-vien-thay-doi-khong-gian-2026` (tạm dừng phục vụ phòng đọc, phòng tự học tầng 4, dự kiến 10/11/2026–10/12/2026): ghi chú nêu các phòng tầng 4 có trên trang này.
