# Đối chiếu hd-thu-vien-muon-ve-nha-2026

- Nguồn: trang web https://library.hust.edu.vn/vi/node/38 (library.hust.edu.vn, node 38, "Mượn tài liệu về nhà"), tải bằng `scripts/fetch_library_pages.py` ngày 2026-11-24;
  `source.html` (gitignored) SHA-256 `79430cd3527b5dacb4d14d609cbc458adc0748415773f5085a8cb7a9ff571d3e`; văn bản thân bài ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**.
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_library_page.py`, `cut` của `_ctt_page.py`),
  chỉ nối các mảnh bị HTML tách dòng (link, e-mail, "(", ":"); mọi con số trong thân mục được assert có trên trang, các chuỗi `must` được assert có trong bản clean.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang).
- Ảnh: đã đếm thẻ `<img>` trong thân bài của `source.html` (0 ảnh).
- 7 dòng của `extracted.txt` có chữ Việt dạng tổ hợp (NFD, dấu tách khỏi chữ); importer hiện không chuẩn hóa NFC. Đã chạy thử spec với cả văn bản gốc và văn bản chuẩn hóa NFC: cả hai đều qua.
- Trang không có ảnh trong thân bài (video YouTube chỉ là link).
- Đã so Phòng 111 với `input/kb_23_thu_vien__hd-thuvien-2026_01.md` (hd-thuvien-2026): trang này 08 cuốn / 60 ngày / gia hạn 01 lần 30 ngày / 8h00–12h00, 13h30–17h 30; hd-thuvien-2026 8 cuốn / 90 ngày / gia hạn thêm 30 ngày / 08:00–11:30, 13:30–17:00; cả hai ghi sáng thứ Ba và thứ Sáu không phục vụ. Sổ tay CTSV (`data/corpus_updates/hd-thu-vien-tqb-2026`) ghi "lên đến 3 tháng". Ghi chú mục 0 nêu cả ba, không chọn.
- Giữ nguyên như trên trang: "13h30 -17h 30", "Lin Link Fanpage".
- Hướng dẫn đặt mượn từ xa (node/327) chỉ là link, không tải.
- Phần "Thông tin hỗ trợ" cuối trang (email, website, Facebook, điện thoại — trùng trang Liên hệ) không đưa vào mục nào; ghi trong ghi chú biên tập.
