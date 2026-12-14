# Đối chiếu tb-thu-vien-hotline-2026

- Nguồn: trang web https://library.hust.edu.vn/vi/node/1602 (library.hust.edu.vn, node 1602, "Thư viện Đại học Bách khoa Hà Nội thông báo số hotline hỗ trợ bạn đọc"), tải bằng `scripts/fetch_library_pages.py` ngày 2026-11-24;
  `source.html` (gitignored) SHA-256 `2e611ad0770ee8e4482a334173b8b1eb33e6b0f58d033c05246ce7b64b8cc0ac`; văn bản thân bài ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**.
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_library_page.py`, `cut` của `_ctt_page.py`),
  chỉ nối các mảnh bị HTML tách dòng (link, e-mail, "(", ":"); mọi con số trong thân mục được assert có trên trang, các chuỗi `must` được assert có trong bản clean.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang).
- Ảnh: đã đếm thẻ `<img>` trong thân bài của `source.html` (1 ảnh).
- doc_type `thong_bao`. Thông báo ghi số mới dùng "kể từ tháng 11 năm 2026"; không có ngày ký → `issued_on: null`.
- Trang có 1 ảnh (`Ảnh minh họa_9.png`) sau câu "quét mã QR tham gia Nhóm zalo"; không chép. Link nhóm Zalo có trong văn bản.
- Đã so: trang Tài nguyên số và trang Liên hệ (Bộ phận Dịch vụ hỗ trợ học tập) vẫn ghi số cũ 2215 3287; thông báo thay đổi không gian ghi "(84) 088 869 2189" → ghi chú.
