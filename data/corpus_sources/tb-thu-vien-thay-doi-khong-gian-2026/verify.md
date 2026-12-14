# Đối chiếu tb-thu-vien-thay-doi-khong-gian-2026

- Nguồn: trang web https://library.hust.edu.vn/vi/node/1604 (library.hust.edu.vn, node 1604, "Thông báo về việc thay đổi không gian phục vụ Thư viện"), tải bằng `scripts/fetch_library_pages.py` ngày 2026-11-24;
  `source.html` (gitignored) SHA-256 `9fe156e27975c81d0f072c1e01eda13624631cec50a256c65982488bf0d27cfb`; văn bản thân bài ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**.
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_library_page.py`, `cut` của `_ctt_page.py`),
  chỉ nối các mảnh bị HTML tách dòng (link, e-mail, "(", ":"); mọi con số trong thân mục được assert có trên trang, các chuỗi `must` được assert có trong bản clean.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang).
- Ảnh: đã đếm thẻ `<img>` trong thân bài của `source.html` (1 ảnh).
- doc_type `thong_bao`. Thông báo **tạm thời**, thời gian dự kiến 10/11/2026–10/12/2026; trang ghi "10/112026- 10/12/2026" (giữ nguyên) → ghi chú.
- Trang có 1 ảnh (data URI) sau câu "quét mã QR dưới đây": mã QR để dùng tài liệu thư viện, không có link tương ứng trong văn bản; không chép → ghi chú.
- Đã so các phòng tầng 4 nêu ở trang Phòng đọc tự chọn (402, 411, 419), Phòng học nhóm (quầy P411), Mượn tại chỗ (phòng 411, P404), Liên hệ (Phòng 404) → ghi chú.
