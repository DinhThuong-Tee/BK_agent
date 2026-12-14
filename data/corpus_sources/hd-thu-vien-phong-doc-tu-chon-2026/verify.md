# Đối chiếu hd-thu-vien-phong-doc-tu-chon-2026

- Nguồn: trang web https://library.hust.edu.vn/vi/node/57 (library.hust.edu.vn, node 57, "Phòng đọc tự chọn"), tải bằng `scripts/fetch_library_pages.py` ngày 2026-11-24;
  `source.html` (gitignored) SHA-256 `ea71e981443b56b6b9238b08fe44b5175f0765bf2a80a3c0cf861b1a2226d411`; văn bản thân bài ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**.
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_library_page.py`, `cut` của `_ctt_page.py`),
  chỉ nối các mảnh bị HTML tách dòng (link, e-mail, "(", ":"); mọi con số trong thân mục được assert có trên trang, các chuỗi `must` được assert có trong bản clean.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang).
- Ảnh: đã đếm thẻ `<img>` trong thân bài của `source.html` (0 ảnh).
- 8 dòng của `extracted.txt` có chữ Việt dạng tổ hợp (NFD, dấu tách khỏi chữ); importer hiện không chuẩn hóa NFC. Đã chạy thử spec với cả văn bản gốc và văn bản chuẩn hóa NFC: cả hai đều qua.
- Trang không có ảnh trong thân bài.
- Giữ nguyên như trên trang: "Văn hoạc", "ng nghệ" (mất chữ), dòng "TK", "Panpage", dấu "-" đứng riêng.
- Đã so danh sách phòng (313, 402, 411, 419, 526) với mục 5.1 trang Câu hỏi thường gặp (402, 411, 509, 518) → ghi chú mục 0.
- Đối chiếu với thông báo `tb-thu-vien-thay-doi-khong-gian-2026` (tạm dừng phục vụ phòng đọc, phòng tự học tầng 4, dự kiến 10/11/2026–10/12/2026): ghi chú nêu các phòng tầng 4 có trên trang này.
- Dòng "." cuối (sau link "Thông tin trợ giúp") không vào mục.
- Phần "Thông tin hỗ trợ" cuối trang (email, website, Facebook, điện thoại — trùng trang Liên hệ) không đưa vào mục nào; ghi trong ghi chú biên tập.
