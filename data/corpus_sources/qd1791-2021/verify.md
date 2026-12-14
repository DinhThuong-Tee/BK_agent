# Đối chiếu qd1791-2021 — Quy định tổ chức thi theo phương thức trực tuyến

- Nguồn: `source.pdf` (8 trang, **bản scan**), SHA-256 `299da4918d9f8c5dd9023ebd3502a91e78407b1159936c1e44cda94e6e8fe91d`, trên `ctt.hust.edu.vn`; dẫn từ bài viết
  https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38102 và mục 5 sổ tay CTSV (trang 68).
- Số, ngày in trên văn bản: 1791/QĐ-ĐHBK-ĐT ngày 06/8/2021 (trang 1, trang 2). Hiệu lực từ ngày ký.
- `validity: chua_xac_nhan_hieu_luc`: căn cứ là Quy chế đào tạo 2018 (QĐ 66); Điều 9 khoản 1 — việc thi trực tuyến thay thi trực tiếp
  do Hiệu trưởng quyết định theo tình hình thực tế. Chưa thấy văn bản thay thế.
- Kiểm tra ngày 14/11/2026.

## Cách lấy văn bản (verification: ocr_da_soat)

- OCR thô Tesseract 5.5 `vie` ở `extracted.txt` (không sửa tay). Bản soát tay: `data/corpus_updates/qd1791-2021/qd1791-2021.ocr.txt`.
- Đã so **cả 8 trang** với ảnh (trang 1 phần căn cứ và Điều 1–2; trang 2–8 toàn trang). Sửa lỗi OCR dấu và chữ
  ("Giáo đục", "phân mêm", "hệ thông", "Luật … ngày 19/11/2016" → ảnh ghi 19/11/2018). Quyết định chỉ có Điều 1–2
  (đoạn trách nhiệm thi hành không đánh số) — đúng như ảnh.
- Giữ nguyên lỗi bản gốc: "thí viên" (Phụ lục mục D, bước 2), "Large galery".
- Số liệu có assert: nộp ảnh bài tự luận tối đa 10 phút sau giờ thi; ≥ 30 SV → tối thiểu 05 đề tự luận/kíp, 05 đề gốc trắc nghiệm,
  30 đề vấn đáp/học phần, tối đa 5 SV/đề BTL; thời gian 60–120 phút (tự luận), 40–70 phút (trắc nghiệm), 7–10 phút/SV (vấn đáp);
  nộp BTL muộn nhất 3 ngày trước lịch thi; lưu ghi hình tối thiểu 1 năm; phòng trắc nghiệm tối đa 49 SV, phòng ngoại ngữ tối đa 40 thí sinh.
- 14/11/2026: `validity` đổi từ `chua_xac_nhan_hieu_luc` sang `hien_hanh` theo quyết định của người dùng (notes/can-quyet-dinh.md mục 2–3; sổ tay CTSV vẫn dẫn văn bản này). Không có văn bản mới xác nhận hiệu lực.
