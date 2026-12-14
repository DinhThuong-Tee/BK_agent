# Đối chiếu qd6100-2023 — Hướng dẫn triển khai thủ tục hành chính về xác nhận văn bằng, chứng chỉ, kết quả học tập

- Nguồn: `source.pdf` (4 trang, **bản scan**), SHA-256 `dddc054c071d8423ba817fa47cfef4c2badced3c6ef63cf6a862152257aa2934`, trên `ctt.hust.edu.vn`; dẫn từ bài viết https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43400.
- Số, ngày: 6100/QĐ-ĐHBK ngày 27/7/2023 — **số và ngày viết tay**, đọc từ ảnh trang 1 (số khớp tên file PDF trên ctt.hust.edu.vn nếu có).
- `validity: chua_xac_nhan_hieu_luc`: căn cứ Quy định tổ chức và quản lý đào tạo 2018 và QĐ 4600; chưa thấy văn bản thay thế.
- Kiểm tra ngày 14/11/2026.

## Cách lấy văn bản (verification: ocr_da_soat)

- OCR thô Tesseract 5.5 `vie` ở `extracted.txt` (không sửa tay). Bản soát: `data/corpus_updates/qd6100-2023/qd6100-2023.ocr.txt`.
- Đã so: ảnh trang 1 (đầu trang và phần Quyết định), trang 2 (nửa dưới: địa chỉ, email, điện thoại), trang 3, trang 4 (trắng). Phần còn lại soát theo OCR, chỉ sửa lỗi dấu hiển nhiên; mọi từ đã đối chiếu vốn từ kho `input/`.
- Bỏ chữ ký, con dấu.
- Giữ nguyên lỗi bản gốc "hệ tín chỉ ETCS" (trang 3).
- Ngày "27" viết tay, có thể đọc là "21" — ghi trong notes/can-quyet-dinh.md mục 7.
