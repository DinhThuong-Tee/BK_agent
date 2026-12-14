# Đối chiếu hd-thu-vien-gia-han-2026

- Nguồn: trang web https://library.hust.edu.vn/vi/node/183 (library.hust.edu.vn, node 183, "Hướng dẫn gia hạn tài liệu"), tải bằng `scripts/fetch_library_pages.py` ngày 2026-11-24;
  `source.html` (gitignored) SHA-256 `0b667e176fc76beefdbe0e86aacd0d7694c7421536468fc3bc50a14bd503e96c`; văn bản thân bài ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**.
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_library_page.py`, `cut` của `_ctt_page.py`),
  chỉ nối các mảnh bị HTML tách dòng (link, e-mail, "(", ":"); mọi con số trong thân mục được assert có trên trang, các chuỗi `must` được assert có trong bản clean.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang).
- Ảnh: đã đếm thẻ `<img>` trong thân bài của `source.html` (1 ảnh).
- 1 dòng của `extracted.txt` có chữ Việt dạng tổ hợp (NFD, dấu tách khỏi chữ); importer hiện không chuẩn hóa NFC. Đã chạy thử spec với cả văn bản gốc và văn bản chuẩn hóa NFC: cả hai đều qua.
- Trang có 1 ảnh (`gia han.png`, ảnh chụp màn hình tài khoản); không chép, không đối chiếu chữ trong ảnh — chữ hướng dẫn đã có trong văn bản.
- Một mục, cả trang. Thời hạn mỗi lần gia hạn không có trên trang này; ghi chú dẫn trang Mượn tài liệu về nhà (111: 30 ngày/lần, 102: 07 ngày/lần).
