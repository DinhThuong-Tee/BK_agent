# Đối chiếu hd-bhyt-2026 — Hướng dẫn về BHYT và sử dụng thẻ BHYT khám, chữa bệnh năm 2025 và 2026

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/70/huong-dan-ve-bhyt-va-su-dung-the-bhyt-kham-chua-benh-nam-2025-va-2026 (DocumentID 70), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `7ba31c4a1eaa3abeaea4aed1440a7343839b2ccb5f5ab1de996d08c10ddd0144`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-08-11 11:15:47 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown) giữa hai dòng mốc;
  chuẩn hóa Unicode NFC (một số chữ trong HTML ở dạng tổ hợp NFD). Mọi con số trong thân mục được assert có trên trang.
  Dòng "Ghi chú biên tập" (nếu có) không phải chữ của trang.
- Mọi số tiền (56.925 đồng/tháng; 853.875; 683.100; 170.775; 569.250; 341.550 đồng), mốc thời gian các đợt và số tài khoản được importer assert có trên trang.
