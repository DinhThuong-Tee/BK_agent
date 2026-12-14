# Đối chiếu hd-thu-vien-cau-hoi-thuong-gap-2026

- Nguồn: trang web https://library.hust.edu.vn/vi/node/50 (library.hust.edu.vn, node 50, "Các câu hỏi thường gặp"), tải bằng `scripts/fetch_library_pages.py` ngày 2026-11-24;
  `source.html` (gitignored) SHA-256 `19c23deb0d4a638ffa3806a86d17231627ad2962a2a9c8f077eb53325c61b669`; văn bản thân bài ở `extracted.txt`, link ở `meta.json`.
- Trang **không ghi ngày đăng**, không có số văn bản → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là **năm truy cập**.
- Đã so: nội dung bản clean được importer cắt nguyên văn từ `extracted.txt` giữa hai dòng mốc (`scripts/importers/_library_page.py`, `cut` của `_ctt_page.py`),
  chỉ nối các mảnh bị HTML tách dòng (link, e-mail, "(", ":"); mọi con số trong thân mục được assert có trên trang, các chuỗi `must` được assert có trong bản clean.
  Mỗi mục có một dòng "Ghi chú biên tập:" (không phải chữ của trang).
- Ảnh: đã đếm thẻ `<img>` trong thân bài của `source.html` (0 ảnh).
- Trang không có ảnh trong thân bài.
- Chia 9 mục theo nhóm câu hỏi. Hai dòng số câu "6" và "8" của phần mượn – trả (đứng riêng một dòng trên trang) nằm giữa hai mục nên không vào mục nào; nội dung câu hỏi vẫn đủ (mục bắt đầu bằng ". Làm thế nào…", ". Một số thuật ngữ…").
- Giữ nguyên như trên trang: "Trả lờ" / "i :" (chữ "Trả lời" bị HTML tách, 2 chỗ), "m" / "à không cần…", "Số thứ thứ tự tập", "chính qui".
- Đã so giờ "Thời gian phục vụ chung" (thứ 2–thứ 6, 08h00–12h00, 13h30–17h00) với `data/corpus_updates/hd-thu-vien-tqb-2026/*.md` (thứ 2–thứ 6 8–21 giờ, thứ 7–CN 8–16 giờ), trang Phòng học nhóm (8h00–21h, 8h00–16h) và trang Mượn tài liệu về nhà (102/111: 8h00–12h00, 13h30–17h 30): khác nhau → ghi chú mục 0.
- Đã so mục 5.1 ("4 phòng đọc 402, 411, 509, 518") với trang Phòng đọc tự chọn (402, 411, 419, 526) và thông báo thay đổi không gian (P509, P518 là phòng tự học) → ghi chú mục 5.
- Địa chỉ "Quận Hai Bà Trưng" khác trang Liên hệ ("Phường Bạch Mai, Thành phố Hà Nội") → ghi chú mục 0.
- Đối chiếu với thông báo `tb-thu-vien-hotline-2026`: số (84-24) 2215 3287 được thông báo thay bằng hotline (84-24) 088 869 2189 từ tháng 11/2026; ghi chú nêu điều này.
