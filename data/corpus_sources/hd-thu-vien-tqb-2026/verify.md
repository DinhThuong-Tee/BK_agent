# Đối chiếu hd-thu-vien-tqb-2026 — Hướng dẫn sử dụng Thư viện Tạ Quang Bửu

- Nguồn: bài sổ tay CTSV https://ctsv.hust.edu.vn/so-tay-sv/64/huong-dan-su-dung-thu-vien-ta-quang-buu (DocumentID 64), nội dung lấy qua API của HUST `https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo`
  bằng `scripts/fetch_ctsv_handbook.py` ngày 2026-11-23; `source.html` (gitignored) SHA-256 `0e4168e3d73604d4ef4041761eadae31e476eea808a81fb070cec0794dba4902`.
- Ngày tạo bài trên hệ thống (TimeCreate): 2026-07-30 09:11:15 → dùng làm `issued_on`.
- Đã so: thân mục được importer cắt **nguyên văn** từ `extracted.txt` (chữ theo khối HTML); chuẩn hóa Unicode NFC.
  Mọi con số trong thân mục được assert có trên trang. Dòng "Ghi chú biên tập" không phải chữ của trang.
- Đã so thêm: giờ mở cửa trong bài với trang library.hust.edu.vn đã có trong kho (`hd-thuvien-2026`, giờ Phòng mượn 111) — khác phạm vi, ghi trong ghi chú biên tập. File hướng dẫn trên SharePoint (link "TẠI ĐÂY") chưa được mở hay đối chiếu.
