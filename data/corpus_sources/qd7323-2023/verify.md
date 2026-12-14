# Đối chiếu qd7323-2023 — Hướng dẫn quy đổi tương đương tín chỉ học tập sang hệ thống ECTS

- Nguồn: `source.pdf` (4 trang, **bản scan**), SHA-256 `ad3c7d20079914b2a2ef1c9bc259df11d1f9223bbf8bcf4cf2ad2cd8fec45260`, trên `ctt.hust.edu.vn`; dẫn từ bài viết https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43401.
- Số, ngày: 7323/QĐ-ĐHBK ngày 21/8/2023 — **số và ngày viết tay**, đọc từ ảnh trang 1 (số khớp tên file PDF trên ctt.hust.edu.vn nếu có).
- `validity: chua_xac_nhan_hieu_luc`: căn cứ QĐ 4600 đã được thay thế; chưa thấy văn bản thay thế.
- Kiểm tra ngày 14/11/2026.

## Cách lấy văn bản (verification: ocr_da_soat)

- OCR thô Tesseract 5.5 `vie` ở `extracted.txt` (không sửa tay). Bản soát: `data/corpus_updates/qd7323-2023/qd7323-2023.ocr.txt`.
- Đã so: ảnh trang 1 (phần Quyết định), trang 2 (mục 1.1, công thức và ví dụ), trang 3 (mục 2.1–2.2, chú thích), trang 4 (bảng). Phần còn lại soát theo OCR, chỉ sửa lỗi dấu hiển nhiên; mọi từ đã đối chiếu vốn từ kho `input/`.
- Bỏ chữ ký, con dấu.
- Bảng mục 2.2: OCR đọc hỏng → **chép tay từ ảnh trang 3–4** (18 dòng × 5 cột = 90 ô, ghi "[đã chép tay từ ảnh trang 3–4]"). Cột "Thời lượng ECTS" là ô gộp "1 ECTS = 30 giờ" — lặp lại ở mỗi dòng; tiêu đề nhóm (HP lý thuyết…; HP thực tập, ĐAMH, ĐATN) thành cột "Loại học phần".
- Giữ nguyên bản gốc: "2.83 ECTS" (dấu chấm) cho 1(1-1-0-4) 85 giờ nhưng "2,84 ECTS" cho 2(2-0-0-4) 85 giờ; "440" không ghi "giờ" ở 8(0-0-16-16). Ghi trong notes/can-quyet-dinh.md.
- Trang 3 mục 1.2 (danh sách quốc gia, số giờ/ECTS) soát theo OCR (OCR sạch, chỉ sửa "I ECTS" → "1 ECTS").
- 14/11/2026: theo quyết định của người dùng (notes/can-quyet-dinh.md mục 10–11), giữ nguyên "2.83"/"2,84" và "440" và thêm dòng "Ghi chú biên tập" dưới bảng trong bản clean, nói rõ bản gốc ghi như vậy và có thể là lỗi gõ.
