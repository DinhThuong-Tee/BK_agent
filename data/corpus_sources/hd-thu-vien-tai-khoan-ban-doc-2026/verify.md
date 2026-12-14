# Đối chiếu hd-thu-vien-tai-khoan-ban-doc-2026

- Nguồn: trang web https://library.hust.edu.vn/vi/node/49 (library.hust.edu.vn, node 49, "Hướng dẫn quản lý tài khoản bạn đọc"), tải bằng `scripts/fetch_library_pages.py` ngày 2026-11-24;
  `source.html` (gitignored) SHA-256 `587802544df78968ad2c8d82c33742c803e500aef260e904b4db485dfaf434b9`; văn bản thân bài ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**.
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_library_page.py`, `cut` của `_ctt_page.py`),
  chỉ nối các mảnh bị HTML tách dòng (link, e-mail, "(", ":"); mọi con số trong thân mục được assert có trên trang, các chuỗi `must` được assert có trong bản clean.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang).
- Ảnh: đã đếm thẻ `<img>` trong thân bài của `source.html` (11 ảnh).
- Trang có 11 ảnh chụp màn hình minh họa các bước; không chép. Dòng "thông báo lỗi dưới đây" chỉ có nội dung trong ảnh → ghi chú mục 1.
- Mục lục đầu trang ("Nội dung:" 1–3 và dòng "-----") không vào mục; mục 0 bắt đầu từ "Bước 1" vì dòng tiêu đề "1. Hướng dẫn reset mật khẩu…" trùng với dòng mục lục.
- Tên và số điện thoại cán bộ hỗ trợ (0904 576 828, 0906 292 098) giữ như trên trang.
