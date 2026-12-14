# Đối chiếu tb-khung-gio-len-lop-bv33321-2026 — Thông báo điều chỉnh khung giờ lên lớp

- Nguồn: trang https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=33321 (ctt.hust.edu.vn, bài viết 33321), tải ngày 2026-11-14; SHA-256 `16dff032b51e45689e7f62baed0f623fe5e5e23d4231ab315760d8b2825a6960`.
- Trang **không ghi ngày đăng**; nội dung: áp dụng "từ kỳ 2 năm học 2018-2019 … (theo Quyết định số 80/QĐ-ĐHBK-ĐT)". Chưa thấy văn bản mới hơn về khung giờ;
  `validity: chua_xac_nhan_hieu_luc`; năm 2026 trong `source_id` là năm truy cập.
- Đã so: 14 tiết (kíp sáng 1–6, chiều 7–12, tối 13–14) và 6 dòng "Nghỉ 10 phút giữa tiết …" trên trang được importer trích bằng regex vào bảng
  Kíp | Tiết | Giờ học | Nghỉ sau tiết; assert đủ tiết 1–14, tiết 1 "6h45 – 7h30", tiết 14 "18h30 – 19h15", số dòng nghỉ khớp trang.
  "—" trong cột "Nghỉ sau tiết" = trang không ghi giờ nghỉ sau tiết đó.
