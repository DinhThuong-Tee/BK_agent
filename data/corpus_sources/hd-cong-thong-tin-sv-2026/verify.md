# Đối chiếu hd-cong-thong-tin-sv-2026 — Hướng dẫn sử dụng Cổng thông tin sinh viên (gồm cả phần dành cho phụ huynh)

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/58/huong-dan-su-dung-cong-thong-tin-sinh-vien-gom-ca-phan-danh-cho-phu-huynh (DocumentID 58), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `e9f93cfd0872f014e8c2223f32755bdea7dfc90229229d933dfda10eeb164604`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-08-09 09:57:16 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML); chuẩn hóa Unicode NFC.
  Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
- Ba mục: đăng nhập sinh viên; đăng nhập phụ huynh; phần "4) Màn hình sau khi đăng nhập xong" (nhập theo quyết định 22b, kèm ghi chú biên tập nêu khác biệt với QĐ 5445: thang xếp loại có "TB yếu", câu về cảnh báo Mức 3).
- Bảng xếp loại học lực là ảnh (TypeImg=5, 830×89 px, lưu ở `pages/TypeImg5.png`, gitignored; SHA-256 `2c7fdb1b96482c21e103d8ab408c7f60cfe2d8dbe1b8ae83228662a49bdcc905`): đã chép tay 7 cột và xem lại với ảnh — <1,0 Kém; 1,0-1,49 Yếu; 1,5-1,99 TB yếu; 2,0-2,49 Trung bình; 2,5-3,19 Khá; 3,2-3,59 Giỏi; 3,6-4,0 Xuất sắc. Cột đầu ảnh không có nhãn.
- 5 ảnh còn lại là ảnh chụp màn hình đăng nhập, không chép.
