# Đối chiếu hd-gui-xe-the-sv-2025 — Sử dụng thẻ sinh viên để gửi xe đạp, xe máy

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/131/su-dung-the-sinh-vien-de-gui-xe-dap-xe-may (DocumentID 131), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `5febdeb66a44d668842a9d69e85bdeada800a01398a0a794d5a5a4684a754ef0`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2025-09-15 11:21:53 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown) giữa hai dòng mốc;
  chuẩn hóa Unicode NFC (một số chữ trong HTML ở dạng tổ hợp NFD). Mọi con số trong thân mục được assert có trên trang.
  Dòng "Ghi chú biên tập" (nếu có) không phải chữ của trang.
- Bài tạo 15/9/2025, nói về kích hoạt thẻ cho K70 → `validity: chua_xac_nhan_hieu_luc`. Ví dụ nội dung chuyển khoản trong bài là ví dụ mẫu của bài.
