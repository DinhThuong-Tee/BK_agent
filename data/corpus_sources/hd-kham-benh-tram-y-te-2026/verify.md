# Đối chiếu hd-kham-benh-tram-y-te-2026 — Hướng dẫn khám chữa bệnh tại Trung tâm Y tế Bách khoa Hà Nội

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/50/huong-dan-kham-chua-benh-tai-trung-tam-y-te-bach-khoa-ha-noi (DocumentID 50), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-14; `source.html` (gitignored) SHA-256 `73baf2482cc702e5638089d98fec5553da3ca475d85e956ff4f8712de73a71cc`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-07-30 14:46:37 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML; bảng HTML → bảng Markdown) giữa hai dòng mốc;
  chuẩn hóa Unicode NFC (một số chữ trong HTML ở dạng tổ hợp NFD). Mọi con số trong thân mục được assert có trên trang.
  Dòng "Ghi chú biên tập" (nếu có) không phải chữ của trang.
