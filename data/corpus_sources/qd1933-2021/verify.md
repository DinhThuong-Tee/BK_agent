# Đối chiếu qd1933-2021 — Quy định công nhận tín chỉ và chuyển đổi kết quả học phần tương đương

- Nguồn: `source.pdf` (7 trang, **bản scan**, không có lớp text), SHA-256 `4c7bf81d2b2390f976fe5cc27d8cc51cb8e1d6d79d379b30dbe07e32b4a4b1d7`, trên `ctt.hust.edu.vn`;
  dẫn từ bài viết https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38101 và mục 6 sổ tay CTSV (trang 68).
- Số, ngày in trên văn bản: 1933/QĐ-ĐHBK-ĐT ngày 08/9/2021 (trang 1 và trang 2). Hiệu lực từ ngày ký, áp dụng từ năm học 2021-2022.
- `validity: chua_xac_nhan_hieu_luc`: căn cứ ban hành là Quy chế đào tạo 2018 (QĐ 66/QĐ-ĐHBK-ĐT), đã được thay thế; chưa thấy
  văn bản bãi bỏ hay thay thế Quy định này. Sổ tay CTSV (2026) vẫn dẫn. QĐ 5445/2025 Điều 11 cũng quy định công nhận kết quả học tập.
- Kiểm tra ngày 14/11/2026.

## Cách lấy văn bản (verification: ocr_da_soat)

- `scripts/ocr_pages.py`: Tesseract 5.5 `vie`, ảnh 300 dpi (`ocr/`, không commit). Bản OCR thô (giữ nguyên, không sửa tay)
  ở `extracted.txt`; có nhiều lỗi dấu
  ("Giáo đục", "học phân", "đôi tác", "9." thay "5.") và không đọc được bảng Phụ lục I.
- Bản **soát tay từng dòng theo ảnh** ở `data/corpus_updates/qd1933-2021/qd1933-2021.ocr.txt`: đã so trực tiếp ảnh trang 2 (Điều 1–2), trang 3 (Điều 3–5) và trang 5
  (Phụ lục I, gõ lại toàn bộ 8 dòng × 6 cột = 48 ô từ ảnh, ghi "[đã chép tay từ ảnh trang 5]"). Trang 1 và 4 soát theo OCR + ngữ cảnh văn bản (số QĐ, ngày lặp lại ở trang 2).
- Phụ lục II–III (trang 6–7) là mẫu đơn: chỉ ghi tóm tắt các mục, giữ nguyên văn đoạn "Chú ý". Bỏ chữ ký, con dấu.

## Số liệu

- Kết quả đạt từ 4,0 (thang 10) hoặc điểm D trở lên mới được xét; học phần "đạt" ghi điểm R, không tính CPA; tối đa 30 tín chỉ/sinh viên.
- Phụ lục I: cột "chia thang A, B, C, D" là ô gộp hai dòng (9.3; 7.7; 6.2; 4.7) — lặp lại ở mỗi dòng. Bản gốc dùng dấu chấm thập phân
  ở hai cột cuối ("9.5") và dấu phẩy ở cột thang 10/thang 4 ("4,0"): giữ nguyên.
- 14/11/2026: `validity` đổi từ `chua_xac_nhan_hieu_luc` sang `hien_hanh` theo quyết định của người dùng (notes/can-quyet-dinh.md mục 2–3; sổ tay CTSV vẫn dẫn văn bản này). Không có văn bản mới xác nhận hiệu lực.
