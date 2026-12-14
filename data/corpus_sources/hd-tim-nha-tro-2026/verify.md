# Đối chiếu hd-tim-nha-tro-2026 — Hướng dẫn tìm nhà trọ

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/99/huong-dan-tim-nha-tro (DocumentID 99), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-23; `source.html` (gitignored) SHA-256 `ac42fd72eefd0b6f4665963457feb7b2d5d3e0c41786845a56cf40280c536e9a`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-07-30 09:19:38 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML); chuẩn hóa Unicode NFC.
  Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
- Đã so thêm: ảnh duy nhất trong `source.html` là ảnh lấy từ phunuvietnam.mediacdn.vn (ảnh của bài báo được link), không chép vào kho. Các trang Facebook và bài báo được link chưa được mở hay đối chiếu.
