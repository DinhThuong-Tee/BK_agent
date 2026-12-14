# Đối chiếu hd-thu-vien-muon-tai-cho-2026

- Nguồn: trang web https://library.hust.edu.vn/vi/node/1300 (library.hust.edu.vn, node 1300, "Mượn – trả tài liệu in house"), tải bằng `scripts/fetch_library_pages.py` ngày 2026-11-24;
  `source.html` (gitignored) SHA-256 `6893671375c6383c0378b16b0c01a4ec7dc119e1ad9c1811fb32c7bfd778bf62`; văn bản thân bài ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**.
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_library_page.py`, `cut` của `_ctt_page.py`),
  chỉ nối các mảnh bị HTML tách dòng (link, e-mail, "(", ":"); mọi con số trong thân mục được assert có trên trang, các chuỗi `must` được assert có trong bản clean.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang).
- Ảnh: đã đếm thẻ `<img>` trong thân bài của `source.html` (0 ảnh).
- Trang không có ảnh trong thân bài.
- Giữ nguyên như trên trang: các bước 1, 2, 3, 5 (không có bước 4); email "tvtqb@.hust.edu.vn" (thừa dấu chấm; các trang khác ghi tvtqb@hust.edu.vn) → ghi chú.
- Số tài liệu mỗi lần (tối đa 2 quyển) khớp câu hỏi thường gặp ("lấy tối đa 2 cuốn").
- Đối chiếu với thông báo `tb-thu-vien-thay-doi-khong-gian-2026` (tạm dừng phục vụ phòng đọc, phòng tự học tầng 4, dự kiến 10/11/2026–10/12/2026): ghi chú nêu các phòng tầng 4 có trên trang này.
