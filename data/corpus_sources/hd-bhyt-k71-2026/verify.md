# Đối chiếu hd-bhyt-k71-2026 — Thông tin về mua bảo hiểm y tế (bắt buộc) cho sinh viên khóa 71

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/51/thong-tin-ve-mua-bao-hiem-y-te-bat-buoc-cho-sinh-vien-khoa-71 (DocumentID 51), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `9d49214f0a8992375e7bb1ac777b0ec2a74171048d60e83c72fed63fc5c3cf83`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-08-04 14:07:55 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown) giữa hai dòng mốc;
  chuẩn hóa Unicode NFC (một số chữ trong HTML ở dạng tổ hợp NFD). Mọi con số trong thân mục được assert có trên trang.
  Dòng "Ghi chú biên tập" (nếu có) không phải chữ của trang.
