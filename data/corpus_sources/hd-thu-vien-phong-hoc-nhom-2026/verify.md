# Đối chiếu hd-thu-vien-phong-hoc-nhom-2026

- Nguồn: trang web https://library.hust.edu.vn/vi/node/1362 (library.hust.edu.vn, node 1362, "Dịch vụ sử dụng phòng học nhóm"), tải bằng `scripts/fetch_library_pages.py` ngày 2026-11-24;
  `source.html` (gitignored) SHA-256 `757b7c5f6eb19acedf54567e2cfb5d4afe010bc4efc71eb87a1080c65e11d1ba`; văn bản thân bài ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**.
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_library_page.py`, `cut` của `_ctt_page.py`),
  chỉ nối các mảnh bị HTML tách dòng (link, e-mail, "(", ":"); mọi con số trong thân mục được assert có trên trang, các chuỗi `must` được assert có trong bản clean.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang).
- Ảnh: đã đếm thẻ `<img>` trong thân bài của `source.html` (0 ảnh).
- 1 dòng của `extracted.txt` có chữ Việt dạng tổ hợp (NFD, dấu tách khỏi chữ); importer hiện không chuẩn hóa NFC. Đã chạy thử spec với cả văn bản gốc và văn bản chuẩn hóa NFC: cả hai đều qua.
- Trang không có ảnh trong thân bài: chữ "quét QR" có trên trang nhưng không có mã QR → ghi chú mục 1.
- Link nội quy (PDF) và link form đăng ký (forms.office.com) giữ trong mục; không tải nội dung.
- Giờ sử dụng (thứ 2–thứ 6 8h00–21h, thứ 7–CN 8h00–16h) trùng giờ mở cửa Thư viện trong sổ tay CTSV (`hd-thu-vien-tqb-2026`).
- Đối chiếu với thông báo `tb-thu-vien-thay-doi-khong-gian-2026` (tạm dừng phục vụ phòng đọc, phòng tự học tầng 4, dự kiến 10/11/2026–10/12/2026): ghi chú nêu các phòng tầng 4 có trên trang này.
- Phần "Thông tin hỗ trợ" cuối trang (email, website, Facebook, điện thoại — trùng trang Liên hệ) không đưa vào mục nào; ghi trong ghi chú biên tập.
