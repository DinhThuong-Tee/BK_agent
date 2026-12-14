# Đối chiếu hd-ctdt-sem-2026 — Kế hoạch học tập chuẩn Trường Kinh tế

- Nguồn: file Google Drive một trang "Kế hoạch học tập chuẩn" được trang chương trình trên sem.hust.edu.vn dẫn link, tải bằng `scripts/fetch_sem_ctdt.py` ngày 2026-11-25 (`files/` gitignored):
  - `em1_k70.pdf` (EM1, K70): https://drive.google.com/file/d/1ztiwfk05AylnNrd-QqPUte4UFJft_QFg/view, dẫn từ https://sem.hust.edu.vn/chuong-trinh-cu-nhan-quan-ly-nang-luong, SHA-256 `ce1f89e240112828…`
  - `em3_k70.pdf` (EM3, K70): https://drive.google.com/file/d/1TM3JONudz9zJsJYE62foFpmksI30m65R/view, dẫn từ https://sem.hust.edu.vn/chuong-trinh-tich-hop-quan-tri-kinh-doanh, SHA-256 `2408fab242cb7dd0…`
  - `em5_k70.pdf` (EM5, từ K70): https://drive.google.com/file/d/1nUlTf2dfdmOpHFAOKPc_Lr81hilOAFY1/view, dẫn từ https://sem.hust.edu.vn/chuong-trinh-cu-nhan-tai-chinh-ngan-hang, SHA-256 `2714c9cd07656b3d…`
  - `em-e14_k70.pdf` (EM-E14, K70): https://drive.google.com/file/d/1myFgQG-Dtoo8DCLyvlsxvk_PSh27K70r/view, dẫn từ https://sem.hust.edu.vn/chuong-trinh-tien-tien-logistics-va-quan-ly-chuoi-cung-ung, SHA-256 `6b95bdc6ffb24a3d…`
  - `em-e17_k71.pdf` (EM-E17, từ K71): https://drive.google.com/file/d/153LiRDYeuVPWSdmNiVnz8SQsXlt5c5lr/view, dẫn từ https://sem.hust.edu.vn/chuong-trinh-tien-tien-ke-toan, SHA-256 `62cd6dbea0247988…`
- sem.hust.edu.vn trả HTTP 406 cho script, nên trang chương trình (link Drive và nhãn khóa) được đọc trong đợt tìm nguồn ngoài 2026-11-25 bằng công cụ đọc web; chỉ file Drive được tải và băm ở đây.
- Đọc bằng `scripts/importers/_sem_plan.py`: lưới Năm/Học kỳ đọc từ vị trí chữ (mỗi dòng cắt thành đoạn theo khoảng trống ngang, đoạn gom thành cột theo mép trái), các bảng định hướng/thực tập theo ô pdfplumber và vị trí cột "Course ID". Mọi con số assert có trong lớp chữ của trang.
- Đã so ảnh trang (render 110–150 dpi) cho cả 5 file. Bốn chỗ máy không ghép được mã với tên, sửa theo ảnh (`FIXES` trong importer, mỗi chỗ assert đúng chuỗi máy đọc):
  - EM5 năm 3 kỳ 1: "(2TC)" nằm dưới EM4542 (x = 465), không thuộc EM3417.
  - EM-E14 năm 1 kỳ 1: mã "EM1420E -" đứng ở mép phải, tên "Introduction to the Major of Logistics & SCM" ở dòng dưới bên trái → EM1420E - Introduction to the Major of Logistics & SCM; EM1100 - Principles of Microeconomic.
  - EM-E14 năm 4 kỳ 2: "Graduation Thesis" là tên của EM4451E, không phải đuôi của EM4480E.
  - EM-E14 năm 3 kỳ 2: ô "Complementary … Electives / 4 credits" ghi thành "Complementary Electives 4 credits".
- Lỗi/chữ của bản gốc giữ nguyên: "EMEM3230E" (EM-E17), "TC/redits" (EM3), "Risk Management 2" không có cột tín chỉ (EM5 định hướng 4, ô để trống ghi "—"), EM5 không có "Concentration 3".
- Không nhập: EM2 (kế hoạch K69 chỉ xem được trên Drive, không có link K70), EM-E13 (không có link K68–K70).
