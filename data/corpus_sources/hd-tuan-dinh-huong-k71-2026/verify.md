# Đối chiếu hd-tuan-dinh-huong-k71-2026 — Tuần định hướng tân sinh viên K71

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/83/tuan-dinh-huong-tan-sinh-vien-k71 (DocumentID 83), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-23; `source.html` (gitignored) SHA-256 `22b37d15816c4898cd40f0f33203ad45584c747cd7a61938e68123d67168312a`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-09-08 19:12:41 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML); chuẩn hóa Unicode NFC.
  Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
- Không nhập: đoạn kết mục I ("Với sự kết hợp hài hòa…", lời giới thiệu chung, không có thông tin thủ tục). Trang HTML 65 KB nhưng `extracted.txt` chỉ khoảng 9,7 KB chữ; phần còn lại là định dạng HTML.
