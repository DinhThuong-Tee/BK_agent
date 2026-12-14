# Đối chiếu hd-thu-tuc-thuong-gap-2026 — Hướng dẫn quy trình thực hiện một số thủ tục thường gặp

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/72/huong-dan-quy-trinh-thuc-hien-mot-so-thu-tuc-thuong-gap (DocumentID 72), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-23; `source.html` (gitignored) SHA-256 `1e24061ebaccab17310f737b925425f2f55c633a384b10444d5ee2f7c0da8a6d`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-09-21 08:50:35 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML); chuẩn hóa Unicode NFC.
  Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
- Đã so thêm: các địa chỉ trong ngoặc khớp `href` trong `source.html`/`meta.json`. Nội dung các bài được link chưa được mở hay đối chiếu.
