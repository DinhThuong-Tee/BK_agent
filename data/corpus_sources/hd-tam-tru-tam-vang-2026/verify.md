# Đối chiếu hd-tam-tru-tam-vang-2026 — Thủ tục đăng ký tạm vắng tạm trú.

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/46/thu-tuc-dang-ky-tam-vang-tam-tru (DocumentID 46), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-23; `source.html` (gitignored) SHA-256 `3b3ca69ac36e553438cf6d16f7e25f9d67adda1816a309a40f1054aa403317f5`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-08-09 09:33:19 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML); chuẩn hóa Unicode NFC.
  Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
- Đã so thêm: `source.html` không có danh sách giấy tờ sau câu "cần chuẩn bị các giấy tờ sau" (trang chỉ có hai đoạn). Trang Cổng Dịch vụ công được link chưa được mở hay đối chiếu.
