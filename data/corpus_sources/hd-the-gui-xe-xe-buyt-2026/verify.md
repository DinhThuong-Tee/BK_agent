# Đối chiếu hd-the-gui-xe-xe-buyt-2026 — Hướng dẫn làm Thẻ gửi xe trong trường và làm vé xe buýt tháng

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/74/huong-dan-lam-the-gui-xe-trong-truong-va-lam-ve-xe-buyt-thang (DocumentID 74), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `bd3f90ee15f05cf31057b0533ed3b31df2d9d17a64f66be58e7301051d4d4ec7`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-09-09 13:01:34 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown) giữa hai dòng mốc;
  chuẩn hóa Unicode NFC (một số chữ trong HTML ở dạng tổ hợp NFD). Mọi con số trong thân mục được assert có trên trang.
  Dòng "Ghi chú biên tập" (nếu có) không phải chữ của trang.
- Bài "Hướng dẫn làm Thẻ gửi xe và làm vé xe buýt tháng" (DocumentID 75, cùng ngày) gần trùng, ít tuyến xe buýt hơn; không nhập riêng.
- Địa chỉ Trung tâm Dịch vụ và hỗ trợ Bách khoa khác với bài DocumentID 131 ("P101-B9 KTX"); giữ nguyên cả hai (notes/can-quyet-dinh.md mục 18).
