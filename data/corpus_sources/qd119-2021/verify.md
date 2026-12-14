# Đối chiếu qd119-2021 — Quy định ngoại ngữ áp dụng từ K65

- Nguồn: `source.pdf` (22 trang, **bản scan**; lớp text gốc là OCR cũ hỏng font), SHA-256 `b1529ce07003568dd8458b84b149d0d681eb1b35ab485e0c3e61ca931b0a0223`, trên `ctt.hust.edu.vn`;
  dẫn từ bài viết https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38018 và sổ tay CTSV ("Áp dụng từ khóa K65").
- Số, ngày: **119/QĐ-ĐHBK-ĐT ngày 15/01/2021** — viết tay, đọc từ ảnh trang 1 và trang 2 (hai chỗ cùng số); tên file "…-1501" khớp ngày 15/01.
  (Thư mục được tạo với tên tạm `hd-ngoaingu-k65-2020`, đổi thành `qd119-2021` sau khi đọc được số.)
- Điều 7: áp dụng từ năm học 2020-2021 cho khóa 65 trở về sau. Từ khóa 68 áp dụng quy định 2024 (hd-ngoaingu-k68-2024)
  → `validity: khoa_cu`, `cohorts: K65–K67`.
- Kiểm tra ngày 14/11/2026.

## Đã nhập (verification: ocr_da_soat)

- OCR Tesseract 5.5 `vie` (raw ở `extracted.txt`); bản soát `data/corpus_updates/qd119-2021/qd119-2021.ocr.txt` cho **trang 1–4**:
  Quyết định Điều 1–3, Quy định Điều 1–7. So ảnh: trang 1 (số/ngày), trang 2 (đến Điều 2 khoản 1a), trang 3 (Điều 4 khoản 2 – Điều 5 khoản 2:
  OCR đọc "tối thiểu § TC" → ảnh là **8 TC**). Phần còn lại soát theo OCR (sạch), chỉ sửa lỗi dấu.
- Số liệu có assert: tối đa 14 TC, tối thiểu 8 TC/học kỳ khi chưa đạt chuẩn; gỡ hạn chế khi đăng ký ít nhất 90 tiết tiếng Anh bổ trợ,
  chuyên cần tối thiểu 80%.

## Phụ lục 1–9 (trang 5–22) — chép tay từ ảnh, ngày 14/11/2026 (verification: bang_tu_anh)

- OCR Tesseract không đọc được bảng scan → từng trang 5–22 được **chép tay từ ảnh 300 dpi** (`ocr/page-N.png`, gitignored) vào
  bản soát `qd119-2021.ocr.txt`; mỗi trang mở đầu bằng "[đã chép tay từ ảnh trang N]", mỗi mục phụ lục trong bản clean ghi
  "Nguồn bảng: trang PDF N [đã chép tay từ ảnh trang N]".
- Đã so: mọi ô số, mã học phần, thời lượng, ký hiệu M/H của 25 bảng (Phụ lục 1; 2 mục 1; 3.1–3.2; 4.1–4.2; 5.1–5.2; 6.1–6.3;
  7.1–7.4; 8.1–8.3; 9.1–9.6) và các ghi chú [1]…[5], (*) dưới bảng. Bảng 5.1 nối từ trang 9 sang trang 10 (dòng 17–18).
- Ô trống trong bản gốc ghi "—" kèm chú thích: Phụ lục 1 (dòng tiêu đề nhóm "tiên tiến", "hợp tác quốc tế"), Bảng 8.1
  (cột [1]–[3] của QT1524/QT1528/QT1529), Bảng 8.3 (TestDaF A1–B1, C2; DSD A1, C2).
- Ô gộp lặp lại trên mỗi dòng: Bảng 8.3 "DSD1" (A2, B1) và "DSD2" (B2, C1). Ô nhiều dòng: dấu ";" thay xuống dòng (ghi "Ghi chú chép").
- Phụ lục 1: tên nhóm ("Tiên tiến", "Hợp tác quốc tế") được thêm trước số thứ tự của mỗi chương trình để dòng còn nghĩa khi bảng bị cắt
  thành 3 phần; bảng dài (> 10 dòng: Phụ lục 1, Bảng 5.1) được cắt thành phần, mỗi phần lặp tiêu đề cột.
- Giữ nguyên như bản gốc, không sửa: "TOEF iBT" (tiêu đề cột Phụ lục 2), "Northamton", "ĐH Đại học Griffith, Anh" (Phụ lục 1),
  Bảng 9.6 "N5 = A2 … N1 = C2".
- Tiêu đề hai tầng ("Học phần được miễn/cần học [theo chứng chỉ đạt được]" gộp trên các cột [1]…[5]) chỉ giữ tầng dưới "[1]"…"[5]";
  tiêu đề gộp gốc của từng bảng ghi ở dòng "Ghi chú chép: Cột …" ngay dưới bảng.
- Bỏ dòng "(Ban hành/kèm theo Quyết định số 119/QĐ-ĐHBK-ĐT ngày 15/01/2021 …)" lặp ở đầu mỗi phụ lục, chữ ký nháy và con dấu.

## Index lại phụ lục (26/11/2026, notes/can-quyet-dinh.md mục 13, phương án b)

- Phụ lục 1–9 trở lại `input/`; mỗi bảng có dòng "Áp dụng" ghi đúng chương trình (Phụ lục 3 CTĐT chuẩn … Phụ lục 9 tiếng Nhật)
  và tên chương trình trong tiêu đề. Retriever chỉ trả các đoạn này khi câu hỏi nêu K65, K66 hoặc K67.

## Không index phụ lục (quyết định 14/11/2026, thay bằng mục trên)

- Phụ lục 1–9 (bản chép tay ở trên) được importer ghi vào `data/corpus_review/qd119-2021/` thay vì `data/corpus_updates/`, nên không vào `input/`.
  Lý do: trong LinearRAG các bảng K65 (khóa cũ) đẩy đáp án của khóa hiện hành (K70) ra khỏi top-5.
- `data/corpus_review/` không được commit (giống QĐ 4600); bản chép tay vẫn nằm trong `data/corpus_updates/qd119-2021/qd119-2021.ocr.txt`
  (đã commit) và tạo lại được bằng `scripts/importers/import_qd119-2021.py`; `--index` đưa phụ lục trở lại chỉ mục.
- Bản index: Quyết định Điều 1–3 và Quy định Điều 1–7, `verification: ocr_da_soat`.
