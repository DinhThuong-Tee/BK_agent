# Nhật ký chuẩn bị dữ liệu cho GraphRAG

## Cách hiểu cấu trúc thư mục (14/11/2026)

Repo không có `data/raw/` và `data/clean/`. Tôi áp quy tắc lên cấu trúc đang dùng như sau:

| Quy tắc | Thư mục thực tế | Nội dung |
|---|---|---|
| `data/raw/` (không sửa) | `data/corpus_sources/<id>/` | `source.pdf`, `linked_from.html`, `meta.json` (URL, sha256, ngày tải) và `extracted.txt` (văn bản do máy trích: pdfplumber, hoặc OCR thô của Tesseract với bản scan). Không sửa tay. |
| `data/raw/` (không sửa) | `data/input_archive/original_20261022/` | 60 ghi chú tham khảo ban đầu, bất biến |
| `data/clean/` | `data/corpus_updates/<id>/` | Bản đã biên tập, mỗi topic một file `<id>__<topic>.md` có frontmatter metadata; bản OCR đã soát tay lưu ở `<id>.ocr.txt` |
| bản dựng cho GraphRAG | `input/` | Do `scripts/rebuild_input.py --publish` sinh ra, không sửa tay |

Metadata của mỗi mục:
- Nguồn: frontmatter `source_url`, `linked_from`, `decision_number`, `issued_on`, `validity`, `verification`.
- Dòng ngữ cảnh `> Văn bản / > Áp dụng / > Nguồn` được thêm vào đầu mỗi mục.
- Điều/khoản: tiêu đề `## Điều N — …`.
- Trang: ghi trong `verify.md` của từng nguồn.

## Đã làm trước lượt này (tóm tắt từ git log)

- Các lượt trước đã nhập: QĐ 5445 (Quy chế đào tạo 2025), QĐ 12333 (liêm chính học thuật), QĐ 7737 (kỹ sư chuyên sâu), QĐ 12006 (học phí 2026–2027), QĐ 10728 (ngoại ngữ K70), ngoại ngữ K71, Quy chế công tác sinh viên 2026, khung kỷ luật 2026, rèn luyện 2026.
- `5c00f05`:
  - Nhập quy định miễn giảm học phí 2025 (Phụ lục V có 152 dòng, đã so ảnh) và học bổng KKHT 2023.
  - Đối chiếu QĐ 4600 nhưng không index (lý do ở `can-quyet-dinh.md` mục 4).
  - Đánh dấu `superseded` mục "Miễn / Giảm học phí (theo NĐ 81/2021)" của ghi chú tham khảo `quy_dinh_hoc_phi`. Lý do: ghi chú này dựa trên căn cứ cũ, gộp đối tượng sai so với văn bản 2025.
- `b75d758`:
  - Nhập học bổng Trần Đại Nghĩa 2026 và quy định lưu học sinh 2025.
  - Sửa ba lỗi ở hàm dùng chung:
    - tiêu đề Điều bị nối cả câu đầu thân bài;
    - tên riêng bị viết thường;
    - số hiệu văn bản bị tách ("QĐ- ĐHBK").

## Lượt này

### Nhóm OCR 1: QĐ 1933/2021 (công nhận tín chỉ, requirement P0 `credit-recognition`)

- **Kiểm tra:**
  - So ảnh trang 2, 3 và 5 với bản OCR.
  - Phụ lục I (bảng quy đổi thang điểm) bị OCR đọc hỏng hoàn toàn. Tôi chép lại 48 ô từ ảnh, ghi "[đã chép tay từ ảnh trang 5]".
- **Sửa:**
  - Sửa lỗi dấu của OCR ("Giáo đục", "học phân", "đôi tác").
  - Sửa số khoản: OCR đọc "9." nhưng ảnh là "5.".
  - Ô gộp ở cột cuối của bảng được lặp lại ở mỗi dòng.
- **Lý do đặt `chua_xac_nhan_hieu_luc`:** căn cứ ban hành là quy chế 2018 đã bị thay; xem `can-quyet-dinh.md` mục 3.
- **Chuyển vị trí file:** bản soát tay chuyển từ `corpus_sources/…/extracted.txt` (raw) sang `corpus_updates/qd1933-2021/qd1933-2021.ocr.txt` (clean). `extracted.txt` trở lại là bản OCR thô.

### Nhóm OCR 2: thi trực tuyến QĐ 1791/2021 và dạy học trực tuyến QĐ 1515/2021

Hai requirement P1 `online-exam` và `online-teaching`.

**QĐ 1791 (8 trang):**
- **Kiểm tra:** so ảnh cả 8 trang. Ở trang 1 chỉ so phần căn cứ và hai Điều của quyết định.
- **Sửa theo ảnh:**
  - OCR đọc năm ban hành Luật sửa đổi là "2016", ảnh ghi 2018.
  - Sửa lỗi dấu trong toàn văn bản.
- **Giữ nguyên:** lỗi chính tả "thí viên" có sẵn trong bản gốc.
- **Ghi nhận:** quyết định chỉ có Điều 1–2. Đoạn trách nhiệm thi hành không được đánh số, đúng như ảnh.

**QĐ 1515 (7 trang):**
- **Kiểm tra:** so ảnh trang 2, 3, 6, 7. Trang 1, 4, 5 soát theo bản OCR vì OCR sạch, chỉ sửa các lỗi dấu hiển nhiên.
- **Sửa theo ảnh:** "điểm e khoản 2" thành "điểm c khoản 2" (ảnh trang 3).
- **Tự phát hiện:** phép thay "hệ thông" → "hệ thống" làm hỏng cụm "công nghệ thông tin", đã sửa lại.
- **Kiểm tra thêm:** so mọi từ trong bản soát với vốn từ của kho `input/`. Các từ chưa có trong kho chỉ là thuật ngữ (Arial, quiz, KPI…).

**Chung cho cả hai:**
- `validity: chua_xac_nhan_hieu_luc`; xem `can-quyet-dinh.md` mục 3.
- Rút gọn tiêu đề và trường `programs` để dòng ngữ cảnh không làm phần nội dung mỗi mục dưới 400 token.
- Thêm 3 câu kiểm tra; cổng kiểm tra độ phủ qua toàn bộ.

### Nhóm OCR 3: bốn văn bản năm 2023

Bốn văn bản:
- QĐ 5980: thực tập ngoài trường (`external-internship`);
- QĐ 6100: xác nhận văn bằng (`credential-confirmation`);
- QĐ 7323: quy đổi ECTS (`ects`);
- QĐ 5902: học phí GDTC (`gdtc-fee`).

**Số và ngày viết tay:**
- Cả bốn đều viết tay số và ngày; tôi đọc từ ảnh trang 1.
- Số QĐ khớp tên file PDF trên ctt.hust.edu.vn.
- Ngày "27" của QĐ 6100 chưa chắc chắn, ghi ở `can-quyet-dinh.md` mục 7.

**Bảng ECTS (QĐ 7323):**
- OCR đọc hỏng, tôi chép tay 90 ô từ ảnh trang 3–4 và ghi "[đã chép tay từ ảnh trang 3–4]".
- Ô gộp "1 ECTS = 30 giờ" được lặp lại ở mỗi dòng.
- Các điểm lạ của bản gốc giữ nguyên, ghi ở `can-quyet-dinh.md` mục 10.

**Đánh số giữ nguyên như bản gốc:**
- QĐ 5980 có hai mục "II." và hai khoản "2.".
- QĐ 6100 viết "ETCS".

**Đối chiếu với văn bản hiện hành:** QĐ 5902 (GDTC: 1 TCHT = 1,5 TCHP) khớp với QĐ 12006 (học phí 2026–2027). Không có mâu thuẫn.

**Kết quả:**
- Thêm 4 câu kiểm tra; cổng kiểm tra độ phủ qua toàn bộ.
- Requirement P0/P1 còn lại: 9.

### Nhóm 4: hướng dẫn công nhận học phần KSCS (`kscs-credit`)

- **Kiểm tra:**
  - Trang 1 lấy từ lớp text của PDF.
  - Trang 2–4 là ảnh chụp màn hình hệ thống ctt-sis. Tôi xem cả ba ảnh và chép tay phần hướng dẫn hiển thị trên giao diện (tên menu, điều kiện, lưu ý "KHÔNG được điều chỉnh lại", chú thích cột), ghi "[đã chép tay từ ảnh trang N]".
- **Không chép:** dữ liệu của sinh viên mẫu trong ảnh (mã sinh viên, điểm). Đây là thông tin cá nhân minh họa, không phải nội dung quy định.
- **Metadata:**
  - Văn bản không có số và ngày. `issued_on` để trống.
  - Năm trong `source_id` lấy theo metadata PDF (23/01/2025).
- **Sửa câu kiểm tra:** câu tôi vừa thêm có một kỳ vọng `section: ""` (khớp với mọi mục), quá lỏng. Đã bỏ phần kỳ vọng đó.

### Nhóm 5: quy định ngoại ngữ từ K68 (2024)

Văn bản này áp dụng cho khóa K68–K69; requirement tương ứng là `foreign-k68-k65` (phần K68).

**Nhập:**
- Điều 1–7 lấy từ lớp text PDF.
- Phụ lục 1–9: 23 bảng.

**Cách xử lý bảng:**
- Ô gộp được xác định theo hình học khung ô, nên đúng cho cả gộp dọc và gộp ngang.
- Lỗi phát hiện ở lần chạy đầu: ô "Bậc 4" (gộp ngang) bị điền nhầm "Bậc 3.5". Đã sửa nhờ cách xác định theo hình học.
- Tiêu đề hai tầng được ghép thành một.
- Bảng bị cắt sang trang sau được nối lại.
- Ghi chú chú giải [1]…[6] được giữ cùng bảng mà nó giải thích.

**Kiểm tra ảnh:**
- Đã so trang 5, 6, 17, 19, 20, 21 (các bảng có ô gộp hoặc ô trống): khớp.
- Các bảng lưới đơn còn lại lấy trực tiếp từ lớp text, chưa so từng ô.

**Mâu thuẫn (không đoán):**
- Phụ lục 2 có hai khoảng TOEIC Đọc lạ: "295÷215", "220÷340". Ghi ở `can-quyet-dinh.md` mục 11.
- Căn cứ ban hành ghi QĐ 4600 ngày 19/6/2023, khác với 09/6/2023. Ghi ở mục 6.

**Sửa sau khi chạy cổng kiểm tra:**
- Câu `nn68-1` ban đầu trả về nhầm phụ lục của chương trình tài năng và Elitech, vì mục bảng không còn tên phụ lục ("…chương trình đào tạo chuẩn").
- Đã thêm dòng "Thuộc Phụ lục N: …" vào đầu mỗi mục bảng. Sau đó cổng kiểm tra qua toàn bộ.

### Nhóm 6: quy định ngoại ngữ từ K65 (QĐ 119/2021)

- **Nguồn:** bản scan 22 trang. Lớp text gốc là OCR cũ hỏng font, không dùng được. Tôi OCR lại cả 22 trang bằng Tesseract.
- **Số và ngày:** 119/QĐ-ĐHBK-ĐT ngày 15/01/2021, viết tay, đọc từ ảnh trang 1 và 2.
- **Đổi tên:** thư mục tạo với tên tạm `hd-ngoaingu-k65-2020`, nay đổi thành `qd119-2021`.
- **Đã nhập:** Quyết định và Điều 1–7.
  - So ảnh và sửa một chỗ OCR: "tối thiểu § TC" là **8 TC**.
  - `validity: khoa_cu`, áp dụng cho K65–K67.
- **Chưa nhập:** Phụ lục 1–9 (18 trang bảng scan). Ghi ở `can-quyet-dinh.md` mục 12.
- **Bỏ mục giữ chỗ:** tôi bỏ mục "Phụ lục chưa nhập" khỏi kho, vì đó là thông tin quản lý dữ liệu, có thể sinh thực thể rác trong GraphRAG.

### Nhóm 7: kiểm tra toàn bộ nguồn và các nguồn của lượt trước

- **Script mới `scripts/audit_corpus_sources.py`** (chỉ đọc, ghi ra `reports/corpus_source_audit.md`). Với từng nguồn, script kiểm tra:
  - sha256 của file nguồn khớp `meta.json`;
  - có bản clean;
  - frontmatter đủ trường;
  - tỉ lệ câu khớp nguyên văn với nguồn;
  - tỉ lệ con số và ngày trong bản clean có mặt trong nguồn.
- **Báo động giả đã sửa:** K71 báo "sai sha256" vì thư mục có cả `source.html` lẫn `source.pdf`, script lấy nhầm file HTML. Đã sửa script.
- **Tám nguồn của lượt trước chưa có `verify.md`:** QĐ 5445, QĐ 12333, QĐ 7737, ĐATN SoICT, ngoại ngữ 2026, thư viện, đăng ký 2026.2, học phí 2026.1.
  - Kết quả: sha256 khớp, metadata đủ, số liệu có trong nguồn.
  - Soát tay từng số mà script không tìm thấy; tất cả đều giải thích được (định dạng ngày khác, số bị tách dòng, hoặc câu ghi chú biên tập).
  - Đã ghi `verify.md` cho cả tám, nói rõ đây là kiểm tra bổ sung, chưa so ảnh.
- **`qd3258-2022` (KKHT 2022, bản scan):** không nhập có chủ đích, vì bị KKHT 2023 (Điều 7) thay thế. Lý do ghi trong `verify.md`.

## Báo cáo tổng kết (14/11/2026)

**Phạm vi:** chỉ rà soát, bổ sung và kiểm tra dữ liệu. Không chạy indexing, không gọi API trả phí, không sửa `output/`, `cache/`, `data/input_archive/`. Chưa push.

**Cách hiểu thư mục:** raw = `data/corpus_sources/<id>/` và `data/input_archive/`; clean = `data/corpus_updates/<id>/`. Chi tiết ở đầu nhật ký.

**Kết quả: 30/30 thư mục raw đều đã được xử lý.** Cụ thể:
- **27 nguồn có bản clean trong `corpus_updates`**, mỗi nguồn có `verify.md`, đủ metadata (nguồn, số/ngày, hiệu lực, cách kiểm chứng), tiêu đề mục ghi Điều/Mục/Phụ lục.
  - Ghi chú trang: các bảng có dòng "Nguồn bảng: trang PDF …"; trang đã so ảnh ghi trong `verify.md`.
  - Ngoại lệ: K65 (`qd119-2021`) mới có Quyết định và Điều 1–7, phần phụ lục chưa chép.
- **1 nguồn chỉ lưu ở `data/corpus_review/`, không index:** QĐ 4600/2023 (Quy chế đào tạo 2023, đã bị QĐ 5445 thay thế).
- **1 nguồn không nhập:** QĐ 3258/2022 (KKHT 2022, đã bị thay thế).
- **60 ghi chú tham khảo trong `input_archive`** đi qua bộ build với danh sách loại trừ. Lượt này thêm hai mục `superseded`:
  - "Miễn / Giảm học phí (theo NĐ 81/2021)" của ghi chú `quy_dinh_hoc_phi`;
  - (lượt 2) các mục kỷ luật và rèn luyện.

**Nguồn mới nhập trong lượt này (14):**
- Miễn giảm học phí 2025;
- Học bổng KKHT 2023;
- Học bổng Trần Đại Nghĩa 2026;
- Lưu học sinh 2025;
- QĐ 1933/2021: công nhận tín chỉ;
- QĐ 1791/2021: thi trực tuyến;
- QĐ 1515/2021: dạy học trực tuyến;
- QĐ 5980/2023: thực tập ngoài trường;
- QĐ 6100/2023: xác nhận văn bằng;
- QĐ 7323/2023: quy đổi ECTS;
- QĐ 5902/2023: học phí GDTC;
- Hướng dẫn công nhận học phần KSCS;
- Ngoại ngữ K68 (đủ 9 phụ lục);
- Ngoại ngữ K65 (phần Điều).

**Bảng chép tay từ ảnh:** đều ghi "[đã chép tay từ ảnh trang X]".
- QĐ 1933 Phụ lục I: 48 ô.
- QĐ 7323 bảng ECTS: 90 ô.
- Hướng dẫn trên ảnh chụp màn hình KSCS.

**Số liệu cuối:**
- `input/` có 640 file, khoảng 318 nghìn token o200k, mỗi file tối đa 640 token.
- 82 `source_id` được index.
- 127 câu kiểm tra (thêm 25 câu); tất cả đều tìm đúng nguồn trong top-5.
- Requirement P0: 9 đã nhập, 1 `not_applicable` (QĐ 4600). Requirement P1: 10 đã nhập.
- Test offline: 415 test chạy; chỉ còn 29 lỗi thiếu `pytest` có từ trước.

**Còn lại:**
- 7 requirement P1 chưa có nguồn: `thesis-registration`, `graduation-check`, `grade-correction`, `degree-copy`, `degree-collection`, `gdqp`, `forms`.
  - Hầu hết là trang HTML trên ctt.hust.edu.vn hoặc biểu mẫu `.doc`. Link đã có trong `reports/corpus_coverage_hust.md`.
- Phụ lục 1–9 của quy định K65.
- 153 requirement P2.
- 12 điểm cần quyết định trong `notes/can-quyet-dinh.md`.

## 14/11/2026 (lượt tiếp) — Phụ lục 1–9 quy định ngoại ngữ K65 (QĐ 119/2021); OneDrive

**Quyết định của người dùng:** chấp nhận OneDrive/SharePoint của HUST (link trực tiếp từ trang `*.hust.edu.vn`) là nguồn hợp lệ → giữ `hd-hoc-bong-kkht-2023`; chép đầy đủ phụ lục K65. Ghi vào `notes/can-quyet-dinh.md` mục 1 và 12.

**Đã kiểm tra / chép:**
- Xem từng ảnh trang 5–22 (300 dpi) của `qd119-2021`; OCR không đọc được bảng nên chép tay 25 bảng vào `data/corpus_updates/qd119-2021/qd119-2021.ocr.txt`, mỗi trang mở đầu "[đã chép tay từ ảnh trang N]".
- Ô trống gốc ghi "—" có chú thích; ô gộp (DSD1, DSD2 ở Bảng 8.3) lặp lại trên từng dòng; giữ nguyên chỗ lạ của bản gốc ("TOEF iBT", "Northamton", "ĐH Đại học Griffith, Anh"). Chi tiết ở `data/corpus_sources/qd119-2021/verify.md`.
- `scripts/importers/import_qd119-2021.py`: thêm phần phụ lục — mỗi bảng một mục "## Phụ lục N Bảng X.Y …", bảng dài tự chia theo ngân sách 300 token (mỗi phần lặp tiêu đề cột) để builder không phải cắt từng dòng; mỗi mục ghi "Nguồn bảng: trang PDF N [đã chép tay từ ảnh trang N]". `verification: bang_tu_anh`.
- Tiêu đề cột hai tầng chỉ giữ "[1]…[5]", tiêu đề gộp gốc ghi trong dòng "Ghi chú chép" dưới bảng (giảm token, bảng không bị cắt vụn).
- Thêm `qd119-2021` vào `tests/test_corpus_tables.py`; thêm 4 câu kiểm tra `nn65-2`…`nn65-5`.

**Kết quả:** `input/` 707 file; 131 câu kiểm tra, 130 đạt top-5. Trượt `gap-foreign-appendix-i-k70` do bảng K65 chen hạng (giới hạn BM25, dữ liệu đúng) — ghi `notes/can-quyet-dinh.md` mục 13. Audit: qd119-2021 số liệu 200/200 có trong bản soát, 77 mục. Test: 415 chạy, chỉ 29 lỗi thiếu `pytest` có từ trước.

**Còn lại:** 7 requirement P1 (trang HTML/biểu mẫu) — làm tiếp ở các commit sau.

## 14/11/2026 (lượt tiếp) — 7 requirement P1 (trang CTT)

**Đã kiểm tra:** tải và đọc 11 trang ctt.hust.edu.vn mà `reports/corpus_coverage_hust.md` liệt kê cho 7 requirement P1 (bài viết 38038, 3179, 44, 43, 42, 35517, 35518, 41370, 96, 77, 95). Trang 38038 là ảnh; đã tách ảnh và xem.

**Đã nhập:** `tb-danh-gia-gdqp-2023` (bài viết 41370) — toàn văn 2 câu: GDQP-AN đánh giá ĐẠT từ mức D+, từ HK1 2023-2024, không áp dụng cho học phần đã tích lũy trước đó. `verify.md`, importer `scripts/importers/import_tb-danh-gia-gdqp-2023.py`, câu kiểm tra `gdqp-1`. `load_meta` trong `_vn_pdf.py` nay nhận cả `source.html`.

**Chưa nhập (lý do):** 10 trang còn lại không ghi ngày, có dấu hiệu cũ (cơ cấu "Viện", cổng ctt-daotao, CMND, phòng C1-202A) và hai trang nhận bằng mâu thuẫn nhau → không đoán năm/hiệu lực, ghi `notes/can-quyet-dinh.md` mục 14; lý do ghi vào `reason` của từng requirement trong `config/corpus_requirements.yaml`.

**Kết quả:** `input/` 708 file, 83 source_id; 132 câu kiểm tra, 131 đạt (trượt `gap-foreign-appendix-i-k70`, mục 13). Test: 415 chạy, chỉ 29 lỗi `pytest` có từ trước.

## Tổng kết cuối (14/11/2026, sau hai lượt bổ sung)

- Mọi thư mục nguồn trong `data/corpus_sources/` (31) đều có `verify.md` và bản clean (trừ qd3258-2022 cố ý không nhập; qd4600-2023 ở `data/corpus_review/`).
- Quy định ngoại ngữ K65 nay đủ Quyết định, Điều 1–7 và Phụ lục 1–9 (25 bảng chép tay từ ảnh).
- Quyết định của người dùng đã áp dụng: chấp nhận OneDrive/SharePoint HUST; chép đủ phụ lục K65.
- Còn mở: `notes/can-quyet-dinh.md` mục 2–11, 13, 14; 7 requirement P1 vẫn `todo` (6 cần quyết định mục 14, `gdqp` thiếu văn bản miễn/hoãn/học bù); 153 requirement P2.

## 14/11/2026 — Quyết định mục 13: phụ lục K65 ra khỏi chỉ mục

- Người dùng chọn phương án (c). `scripts/importers/import_qd119-2021.py` nay ghi Quyết định + Điều 1–7 vào `data/corpus_updates/` (index) và Phụ lục 1–9 (67 mục) vào `data/corpus_review/qd119-2021/` (không index; `--index` để đưa lại). Bản chép tay vẫn ở `qd119-2021.ocr.txt`.
- Bỏ 4 câu kiểm tra nhắm vào phụ lục (`nn65-2`…`nn65-5`); cập nhật `verify.md`, `config/corpus_requirements.yaml`, `notes/can-quyet-dinh.md` mục 13.
- Kết quả: `input/` 641 file; 128 câu kiểm tra đều đạt top-5 (kể cả `gap-foreign-appendix-i-k70`); gate chỉ còn 7 requirement P1.

## 14/11/2026 — Quyết định mục 14: nhập 9 trang CTT không ghi ngày

- `scripts/fetch_ctt_pages.py` (mới): tải trang DisplayBaiViet → `source.html` (gitignored), `meta.json` (kèm danh sách link, số ảnh nhúng), `extracted.txt`; ảnh base64 → `pages/`.
- `scripts/importers/_ctt_page.py` (mới): cắt thân mục **nguyên văn** từ `extracted.txt` giữa hai dòng mốc, chỉ nối mảnh HTML tách dòng; assert mọi số trong thân mục có trên trang; frontmatter chung `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`, năm 2026 = năm truy cập; mỗi mục một dòng "Ghi chú biên tập".
- Nhập: bài viết 3179 (kiểm tra điều kiện TN), 44 (đính chính điểm thi + 2 link .docx), 43 (bản sao bằng), 42, 35517, 35518 (nhận bằng / giấy chứng nhận thay bằng mất), 96, 77, 95 (danh sách biểu mẫu + link). `verify.md` từng nguồn ghi chỗ khác nhau giữa 35517 và 35518 và chỗ giữ nguyên chính tả gốc.
- Mâu thuẫn bài 42 với 35517/35518 (khóa phải trình chứng chỉ) giữ nguyên cả hai → `notes/can-quyet-dinh.md` mục 15.
- Requirement imported: graduation-check, grade-correction, degree-copy, degree-collection, forms. 9 câu kiểm tra mới (`ctt-*`) đều đạt top-5.
- Sửa định dạng: dòng tiêu đề không có dấu câu được tách đoạn (gate `hard_pdf_wraps` coi "Đ" hoa là chữ thường); bỏ dòng tên trang viết hoa bị lặp ở trang biểu mẫu.
- `nn68-1` rơi xuống hạng 6 do trang biểu mẫu ĐATN → `notes/can-quyet-dinh.md` mục 16 (không chỉnh dữ liệu để qua).
- Kết quả: `input/` 653 file, 92 source_id; 137 câu, 136 đạt; gate còn thesis-registration (bài 38038, làm tiếp) và gdqp. Test 415, chỉ 29 lỗi pytest có sẵn.

## 14/11/2026 — Bài viết 38038 (ảnh "Một số lưu ý khi sinh viên đăng ký ĐATN")

- Trang chỉ có tiêu đề và một ảnh PNG nhúng. Đã xem toàn bộ ảnh (phần bảng phóng to 1,5 lần) và chép tay vào `data/corpus_updates/hd-luu-y-dang-ky-datn-bv38038-2026/…ocr.txt`: sơ đồ 3 phương án ở năm thứ 4, khối "Một số lưu ý", bảng 42 mã học phần Đồ án nghiên cứu Cử nhân (8 TC), dòng "Chú ý".
- Importer `import_hd-luu-y-dang-ky-datn-bv38038-2026.py`: phần đại học → `06_datn_tot_nghiep` (bảng 42 dòng chia 10 phần theo ngân sách 360 token); phần thạc sĩ (thời gian, tín chỉ, học phí 2020-2021, hỗ trợ nghiên cứu) → `33_sau_dai_hoc`. `verification: bang_tu_anh`; thêm vào `tests/test_corpus_tables.py`.
- Ảnh tự ghi "năm học 2020-2021" và dùng tên "Viện …" — ghi trong verify.md và dòng ghi chú biên tập, không dùng để đoán ngày đăng.
- Requirement `thesis-registration` → imported. 2 câu kiểm tra mới đạt. `nn68-1` đạt lại (hạng 4) — cập nhật mục 16.

## Tổng kết cuối (14/11/2026, sau quyết định mục 13 và 14)

- `input/` 667 file, 93 source_id; 139 câu kiểm tra, **tất cả đạt top-5**. Gate chỉ còn 1 lỗi: requirement P1 `gdqp` (chưa có văn bản miễn/hoãn/học bù GDQP-AN).
- Test: 415 chạy, chỉ 29 lỗi thiếu `pytest` có từ trước. Audit: mọi nguồn mới sha khớp, đủ metadata; số liệu trong nội dung đều có trong nguồn.
- Đã áp dụng quyết định của người dùng: OneDrive/SharePoint HUST hợp lệ (mục 1); chép đủ phụ lục K65 (mục 12) nhưng để ngoài chỉ mục (mục 13); nhập 10 trang CTT không ghi ngày với hiệu lực chưa xác nhận (mục 14).
- Còn mở trong `notes/can-quyet-dinh.md`: mục 2–11, 15 (hai trang nhận bằng mâu thuẫn), 16 (độ mong manh của `nn68-1`).

## 14/11/2026 — Requirement P1 cuối: GDQP-AN miễn, tạm hoãn

- Nguồn: Thông tư liên tịch 18/2015/TTLT-BGDĐT-BLĐTBXH (PDF có lớp chữ, bản Công báo) lưu trên ctt.hust.edu.vn; sổ tay CTSV (DocumentID 68) mục 15 dẫn tới, ghi "quy định tại Điều 4". Thêm vào `scripts/fetch_hust_sources.py` (kiểm tra link có trên trang sổ tay).
- Importer `import_hd-ttlt18-gdqp-an-2015.py`: toàn văn Điều 1–15, topic `32_gdqp_gdtc`, `verification: toan_van_pdf`, `validity: chua_xac_nhan_hieu_luc` (văn bản nhà nước 2015, chưa đối chiếu văn bản thay thế).
- `_vn_pdf.article_sections`: regex tiêu đề chương nhận thêm ký tự "&" (Chương III "…CHỨNG CHỈ GDQP&AN" bị bỏ sót, Điều 9–10 bị gắn nhầm Chương II); thêm "GDQP&AN" vào PROPER_NOUNS. Chạy lại toàn bộ importer: không file nào khác thay đổi.
- Requirement `gdqp` → imported. 3 câu kiểm tra mới.
- Kết quả: **gate đạt hoàn toàn** — `input/` 682 file, 94 source_id, 142 câu kiểm tra đều top-5, không còn requirement P0/P1 thiếu. Test 415, chỉ 29 lỗi pytest có sẵn.

## 14/11/2026 — Áp dụng quyết định của người dùng cho các mục còn mở

- Mục 2–3: `hd-hoc-bong-kkht-2023`, `qd1933-2021`, `qd1791-2021`, `qd1515-2021` → `validity: hien_hanh` (sửa importer, chạy lại; ghi vào verify.md và reason của requirement).
- Mục 10–11: giữ nguyên số lạ, thêm dòng "Ghi chú biên tập" dưới bảng ECTS (`import_qd7323-2023.py`) và bảng quy đổi tiếng Anh K68 Phụ lục 2 (`import_hd-ngoaingu-k68-2024.py`).
- Mục 4 (QĐ 4600 ngoài chỉ mục), 5–8 (cách lấy số/ngày), 9 (đáp án kl001/kl002), 15 (giữ cả ba trang nhận bằng), 16 (chấp nhận xếp hạng hiện tại): giữ như hiện nay, ghi "ĐÃ QUYẾT" trong `notes/can-quyet-dinh.md`. Người dùng chọn chưa commit `CLAUDE.md`.
- Lưu ý kỹ thuật: `scripts/importers/_runner.py` (importer đời đầu của qd5445-2025, qd12333-2025, qd7737-2024) ghi lại `extracted.txt` mỗi lần chạy (chỉ khác khoảng trắng). Khi chạy lại tất cả importer, cần `git checkout` ba file này để raw không đổi.
- Kết quả: gate đạt (`passed: true`), 682 file, 142 câu kiểm tra; test 415, chỉ 29 lỗi pytest có sẵn. Không còn mục nào trong `notes/can-quyet-dinh.md` chờ quyết định.

## 14/11/2026 — Bước 2A: đối soát requirement P2 với nguồn đã có

- 41 mục `inventory-*` trỏ tới văn bản/trang đã nhập → `status: imported` với `source_id` của nguồn đó (ví dụ inventory-086 → hd-ngoaingu-k71-2026; inventory-005 "ACADEMIC REGULATIONS 2025" → qd5445-2025, bản tiếng Việt).
- 34 mục → `not_applicable`, chỉ khi tiêu đề cho thấy rõ: học phí năm học cũ (đã có QĐ 12006 năm 2026–2027), quy chế 2018/2021/2023 đã bị QĐ 5445 thay, quy định tiếng Anh cho khóa đã ra trường (K62–K64), thông báo theo đợt đã qua (lịch phát bằng 20173, khám sức khỏe K66…), biểu mẫu/quy trình dành cho giảng viên, danh sách trúng tuyển KSCS theo đợt. Lý do ghi ở từng mục.
- Mục không chắc (ví dụ inventory-051/068 chuẩn ngoại ngữ chương trình đặc biệt, inventory-083 liên thông 2012) để nguyên `todo`.
- Requirement: 72 imported, 40 not_applicable, 78 todo. Gate đạt.

## 14/11/2026 — Bước 2B: nhập mới các mục P2 sinh viên hay hỏi

- Xem 13 ứng viên (9 trang CTT, 4 văn bản trong sổ tay CTSV). Nhập 5 nguồn:
  - `tb-deo-the-sv-bv40325-2026` (đeo thẻ sinh viên, mốc 01/05/2023), `tb-khung-gio-len-lop-bv33321-2026` (14 tiết, theo QĐ 80; bảng trích từ trang, assert đủ tiết 1–14);
  - `hd-hoc-kscs-180tc-bv41372-2026` (hướng dẫn KSCS đặc thù 180 TC, PDF có lớp chữ, không số/ngày);
  - `qd5743-2022` (bổ sung VSTEP vào Phụ lục 2 QĐ 119; số/ngày lấy từ dòng in ở phụ lục; bảng để ở corpus_review như mục 13; câu "không tiếp nhận APTIS thi sau 15/1/2023" lấy từ trang dẫn);
  - `qd6126-2023` (hỗ trợ sinh viên khuyết tật, scan 5 trang, OCR rồi soát cả 5 trang theo ảnh; số viết tay **6126** — OCR thô đọc nhầm "626").
- Không nhập (lý do ghi ở requirement): quy đổi thang 4→10 và điểm liệt (QĐ 5445 Điều 12, Điều 5 đã quy định → `not_applicable`); đội tuyển Olympic và CLB (SharePoint báo "cannot access this document"); hướng dẫn đăng ký học tập (link PDF hỏng); tra cứu điểm phúc tra (cổng cũ); gửi câu hỏi Phòng Đào tạo (trang JavaScript); giấy thanh toán ra trường (chỉ link .doc).
- `scripts/fetch_hust_sources.py`, `scripts/fetch_ctt_pages.py`: thêm 5 nguồn. 6 câu kiểm tra mới.
- Kết quả: gate đạt — `input/` 704 file, 99 source_id, 148 câu; requirement 77 imported, 42 not_applicable, 71 todo. Test 415, chỉ 29 lỗi pytest có sẵn.

## 14/11/2026 — Sổ tay CTSV: KTX, BHYT, y tế, giấy tờ, xe buýt/gửi xe, tư vấn tâm lý, liên hệ

- Quét tiêu đề sổ tay CTSV qua API HUST (DocumentID 1–200, 121 bài). Chọn 10 bài đang dùng (tạo 2025–2026) cho các topic còn thiếu nguồn: 19 nhà ở, 20 BHYT, 21 tư vấn tâm lý, 22 di chuyển, 17 liên hệ, 16 giấy tờ.
- `scripts/fetch_ctsv_handbook.py` (mới): lấy bài qua API, lưu `source.html` (gitignored), `meta.json` (DocumentID, TimeCreate, link), `extracted.txt` tách chữ theo khối HTML, bảng HTML → Markdown.
- `scripts/importers/_ctsv_handbook.py` (mới) + 10 importer mỏng: cắt nguyên văn theo dòng mốc, chuẩn hóa NFC (HTML có chữ dạng NFD), assert mọi số có trên trang; `issued_on` = TimeCreate của bài.
- Bỏ bài trùng: 99 (nhà trọ, trùng 48), 75 (xe buýt, trùng 74), 53/79 (liên hệ bản cũ). Ghi `notes/can-quyet-dinh.md` mục 17 (KTX "khóa 70" năm 2026-2027), 18 (hai địa chỉ Trung tâm Dịch vụ), 19 (câu kiểm tra sinh tự động `q-22_di_chuyen-2` ghép lệch chủ đề, trượt sau khi có nguồn xe buýt chính thức).
- Requirement imported: topic-17, 19, 20, 21, 22. 12 câu kiểm tra mới (`sv-*`) đều đạt.
- Kết quả: `input/` 730 file, 109 source_id; 160 câu, 159 đạt (trượt `q-22_di_chuyen-2`, mục 19). Test 415, chỉ 29 lỗi pytest có sẵn.

## 14/11/2026 — Sổ tay CTSV đợt 2: thủ tục Ban Đào tạo, ra trường, hồ sơ, NVQS, email, cảnh giác lừa đảo

- 9 bài: bảng 42 hạng mục thủ tục của Ban Đào tạo (cập nhật 17/10/2026; nơi nộp, email người tiếp nhận, mẫu đơn), thanh toán ra trường, trả hồ sơ ra trường, lễ tốt nghiệp tháng 9/2026, di chuyển NVQS (2025), học bạ, email sinh viên (2025), lưu ý làm thẻ (2024), góc cảnh giác.
- `_ctsv_handbook.py`: thêm mục "cả bài" và tự chia bảng dài theo ngân sách 330 token (mỗi phần lặp tiêu đề cột). Bài 2024–2025 và bài lễ tốt nghiệp đã qua → `chua_xac_nhan_hieu_luc`.
- Bỏ: 126 (bản cũ của 69), 81 (lời khuyên lập kế hoạch, không phải lịch năm học), 46 (chỉ có link dịch vụ công).
- Requirement imported: topic-16, topic-18, topic-25, inventory-034. 8 câu kiểm tra mới; `sv-bdt-3` trượt vì trang CTT cũ về nhận bằng đứng trên đáp án mới → `notes/can-quyet-dinh.md` mục 20 (đề xuất chuyển 4 trang CTT cũ ra corpus_review).
- Kết quả: `input/` 766 file, 118 source_id; 168 câu, 166 đạt (trượt `q-22_di_chuyen-2` mục 19, `sv-bdt-3` mục 20). Test 415, chỉ 29 lỗi pytest có sẵn.

## 14/11/2026 — Mục 19 và 34 requirement `review-*`

- Mục 19 (người dùng chọn viết lại): `q-22_di_chuyen-2` → "Khi gặp một tin tuyển dụng thực tập, việc làm, sinh viên cần kiểm tra những gì và không được cung cấp thông tin gì?" — S009 mục 3 đạt hạng 1.
- `review-*` = các mục ghi chú tham khảo cũ bị `rebuild_input.exclusion()` giữ ở trạng thái "review" (không index). Đã đối chiếu với văn bản chính thức trong kho:
  - Ghi chú cũ **mâu thuẫn** với văn bản: KKHT "150%/120% học phí" (Quy định KKHT 2023: 1,5/1,2 lần mức loại khá); "Bậc 3.1 = IELTS 5.0" (bảng K71: IELTS 5.0 thuộc Bậc 3.2); điểm ĐATN "trung bình cộng 3 điểm" (QĐ 5445: quá trình = TB hướng dẫn + phản biện, cuối kỳ do hội đồng); phòng Ban Đào tạo "C1-202A" (2026: phòng 109 C1); số "QĐ 2048/2024" cho K68 không đối chiếu được.
  - Trùng khớp: quy đổi TCHT→TCHP (QĐ 12006 Phụ lục II), quỹ KKHT 8%, 12–24 TC/học kỳ.
- `scripts/rebuild_input.py`: thêm `REVIEWED_SUPERSEDED` (22 khóa; "$" = khớp tiêu đề chính xác) → các mục này thành `superseded` với lý do nêu văn bản thay thế. Exclusions: superseded 29 → 54, review 34 → 9.
- Requirement: 25 `review-*` → imported (gắn văn bản chính thức thay thế); 9 giữ `todo` có lý do (NĐ 179/2026 ×2, thông báo TDN 2026.1, phòng 102 thư viện, tìm giảng viên ×2, ĐATN tiếng Anh/LaTeX, hoàn học phí, phần mở đầu danh bạ).
- Kết quả: 168 câu, 167 đạt (còn `sv-bdt-3`, mục 20). Requirement 111 imported, 42 not_applicable, 37 todo. Test 415, 29 lỗi pytest có sẵn.

## 14/11/2026 — Đợt 3: chương trình tài năng K71, CLB sinh viên, thi tiếng Anh đầu vào K71

- Nguồn mới (file do bài sổ tay CTSV dẫn tới, kiểm tra link bằng `fetch_hust_sources.py`):
  - `tb-xet-tuyen-tai-nang-k71-2026` (thông báo 15/08/2026, 4 trang) và `hd-xet-tuyen-tai-nang-k71-2026` (quy định 5 trang): 7 CTĐT tài năng, chỉ tiêu, CTĐT được đăng ký, điểm sàn, xếp hạng Diện A/B, kế hoạch, liên hệ; học bổng NĐ 179/2026 cho CTĐT tài năng (cử nhân 5.500.000 đ/tháng, thạc sĩ 7.400.000 đ/tháng). So ảnh trang 1, 3 (quy định) và 3 (thông báo): khớp. Viện dẫn lệch của bản gốc (Điều 4/6, Điều 7) giữ nguyên, có ghi chú.
  - `hd-quy-dinh-clb-2023` (10 trang; số/ngày trống, chữ ký số 25–26/07/2023): chính là văn bản mà link SharePoint ở mục 68 không mở được → `inventory-103` imported.
  - `hd-quy-dinh-thi-ta-dau-vao-k71-2026` (clc.hust.edu.vn, 12 điều khoản).
- `scripts/importers/_pdf_tables.py` (mới): bảng PDF có lớp chữ → Markdown, lấp ô gộp theo tọa độ (dùng `resolve_merged` của importer K68), gộp tiêu đề nhiều tầng, nối bảng qua trang.
- Sửa `_vn_pdf.article_sections`: dòng "a) …" ngay sau tiêu đề điều không còn bị nối vào tiêu đề (gate `broken_starts`). Chạy lại toàn bộ importer: không file nào khác đổi.
- Sửa lỗi do chính tôi gây ở đợt 2: chức năng chia bảng của `_ctsv_handbook.py` chỉ bật cho bài có `split_tables` (bài Ban Đào tạo); trước đó nó làm đổi bài liên hệ và hỏng bài thẻ gửi xe khi chạy lại.
- `tests/test_corpus.py`: kiểm tra "không có 179/2026" chỉ áp dụng cho file từ ghi chú tham khảo cũ (`S…`), vì nay có nguồn chính thức nêu NĐ 179.
- Requirement imported: topic-08, topic-10, topic-28, inventory-103; review-19/21 ghi thêm phần đã có. 6 câu kiểm tra mới đều đạt.
- Kết quả: `input/` 805 file, 122 source_id; 174 câu, 173 đạt (còn `sv-bdt-3`, mục 20). Requirement 115 imported, 42 not_applicable, 33 todo. Test 415, 29 lỗi pytest có sẵn.

## 14/11/2026 — Quyết định mục 20: trang CTT cũ về nhận bằng/bản sao ra khỏi chỉ mục

- Importer bài viết 42, 43, 35517, 35518 ghi vào `data/corpus_review/` (`--index` để đưa lại); xóa bản cũ ở `data/corpus_updates/`.
- Requirement degree-copy, degree-collection, inventory-042/063/081/082 → hd-thu-tuc-ban-dao-tao-2026. Bỏ câu kiểm tra `ctt-bang-2`, `ctt-bang-3` (nội dung chỉ có ở trang cũ).
- Kết quả: `sv-bdt-3` đạt; còn `ctt-bang-1` trượt (đáp án nằm trong đoạn bảng dài của Ban Đào tạo). `input/` 800 file, 118 source_id; 172 câu, 171 đạt.

## 14/11/2026 — Phụ lục Khung kế hoạch năm học 2026-2027

- Nguồn: PDF 1 trang khổ ngang (Google Drive, dẫn từ sổ tay CTSV mục 77), có lớp chữ; số/ngày quyết định để trống.
- `import_hd-khung-ke-hoach-nam-hoc-2026.py`: bảng tuần 1–53 → (a) mốc đại học theo tuần; (b) mã hoạt động theo tuần cho K71 nhóm 1–6, K69–K70, K68, K66–K67 (3 phần); (c) lịch QPAN K71 theo nhóm (tổng hợp từ cột K71); (d) xét tốt nghiệp đại học; (e) thu học phí; (f) ngày lễ; mốc sau đại học → topic 33.
- Khối tô màu chỉ in nhãn một lần: ô trống lấy nhãn của dải cùng màu liền kề trong cột; ô vàng trống bị tuần Tết cắt khỏi nhãn ghi "QPAN" vì ô ký hiệu QPAN cùng màu (1, 1, 0) (assert). Hai lần thử trước (chỉ dựa màu vàng; đọc chữ trong hình chữ nhật) cho kết quả sai ở tuần 25–26, 44–48 — đã so ảnh và sửa.
- So ảnh: toàn trang, vùng tuần 40–53, bảng cuối trang — khớp. Lịch QPAN: nhóm 1 tuần 2–4, 22, 25–26, 44–46; nhóm 2 tuần 5–7, 27–29, 47–49; nhóm 3 tuần 8–10, 30–32, 50–51 và tuần 1 năm học sau; nhóm 4 tuần 11–13, 33–35; nhóm 5 tuần 14–16, 36–38; nhóm 6 tuần 17–19, 39–41.
- Requirement topic-15 imported. 4 câu kiểm tra mới đều đạt. `input/` 833 file, 119 source_id; 176 câu, 175 đạt (còn `ctt-bang-1`). Test 415, 29 lỗi pytest có sẵn.

## 14/11/2026 — Trang CTT inventory còn lại + requirement theo topic

- Xem trước 11 trang CTT inventory còn `todo` (chỉ đọc). Kết quả:
  - Nhập (không ghi ngày, `chua_xac_nhan_hieu_luc`, quy ước mục 14): bài viết 35798 → `hd-chuyen-truong-du-hoc-sinh-bv35798-2026` (topic 26; PDF liên kết trùng chữ với trang, CreationDate 2021-05-04); 34476 → `tb-tra-cuu-diem-ky-moi-nhat-bv34476-2026` (topic 04); 16149 → `hd-thu-bao-ctt-dao-tao-bv16149-2026` (topic 18). Đã kiểm tra `ctt-daotao.hust.edu.vn` vẫn trả 200 (thay cho ghi chú cũ "hệ thống cũ" ở inventory-052).
  - `inventory-029` (bài viết 10149) chỉ dẫn tới sổ tay mục 69 = `hd-thu-tuc-ban-dao-tao-2026` đã nhập → imported.
  - `not_applicable`: `inventory-046` (bài viết 35630 trống), `inventory-067` (bài viết 6129: link tài liệu 404, chỉ còn video).
  - Văn bản cũ 2012–2021 (inventory-031/051/068/072/083) → `notes/can-quyet-dinh.md` mục 21, để nguyên `todo`.
- `_ctt_page.join_bare_links`: nối dòng chỉ chứa URL/email và đường dẫn menu `-->` vào câu trước (không đổi chữ).
- Requirement theo topic có nguồn chính thức đầy đủ → imported: topic-12 (KKHT, TĐN, tài năng K71), topic-13 (rèn luyện, có minh chứng và khiếu nại), topic-24 (QĐ 5980/2023), topic-26 (lưu học sinh, chuyển trường, trao đổi thực tập). topic-32 để `todo`: GDQP-AN đã có, GDTC chưa có nguồn riêng.
- 3 câu kiểm tra mới đều đạt. `input/` 837 file, 122 source_id; 179 câu, 178 đạt (còn `ctt-bang-1`). Requirement 124 imported, 44 not_applicable, 22 todo. Test 415, 29 lỗi pytest có sẵn. Audit: số duy nhất không thấy trên trang là năm truy cập 2026 trong phạm vi.

## 14/11/2026 — Sổ tay CTSV đợt 3 (kỹ năng học, việc làm, khuyết tật, cổng thông tin)

- Liệt kê tiêu đề toàn bộ bài sổ tay (API, DocumentID 1–180, chỉ đọc) để tìm nguồn cho topic còn thiếu.
- Nhập 5 bài (`hien_hanh`, `issued_on` = TimeCreate):
  - 127 `hd-notebooklm-hoc-tap-2026`: NotebookLM để tự học, tìm hiểu quy chế (Ban Đào tạo), topic 29.
  - 67 `hd-tai-lieu-hoc-tap-2026`: Thư viện Tạ Quang Bửu, NXB Bách khoa, topic 29.
  - 138 `hd-tim-thuc-tap-viec-lam-2026`: work.hust.edu.vn, topic 25 (2 mục).
  - 144 `hd-ho-tro-sv-khuyet-tat-2026`: miễn học phí, miễn thực hành GDQP-AN, miễn giảm GDTC, sức khỏe tinh thần, topic 32. Bài dẫn QĐ 8460/QĐ-ĐHBK ngày 20/8/2024 Điều 61 — kho chưa có văn bản này, ghi chú.
  - 58 `hd-cong-thong-tin-sv-2026`: chỉ hai phần đăng nhập (sinh viên, phụ huynh), topic 18. Phần giải thích kết quả học tập khác QĐ 5445 (bảng xếp loại có "TB yếu"; "Mức 3 không được tiếp tục học") → không nhập, `notes/can-quyet-dinh.md` mục 22. Đã xem ảnh bảng xếp loại (TypeImg=5) để đối chiếu.
- Không nhập: 143 (gói đọc sách điện tử, hết hạn 05/10/2026), 65 (Office 365, còn nói giãn cách Covid), 72 (trang mục lục link), 31 (dự án V2WORK 2017–2020), 116 (đã có PDF hd-luu-hoc-sinh-2025).
- Requirement imported: topic-29, topic-32 (GDTC chỉ có phần miễn giảm cho SV khuyết tật/không đủ sức khỏe); topic-25 ghi thêm nguồn việc làm.
- 5 câu kiểm tra mới đều đạt. `input/` 847 file, 127 source_id; 184 câu, 183 đạt (còn `ctt-bang-1`). Requirement 20 todo. Test 415, 29 lỗi pytest có sẵn.

## 14/11/2026 — Làm nốt: đề cương FAMI, TĐN 2026.1, NCKH; ghi các điểm cần chọn

- `scripts/fetch_fami_syllabi.py` (mới): trang fami.hust.edu.vn/de-cuong-mon-hoc có 56 link mã học phần, đa số là thư mục Google Drive; đọc danh sách công khai của thư mục, lấy PDF đề cương (bỏ slide/bài tập/đề minh họa). 55 PDF có lớp chữ; 1 link hỏng (MI2020 KSTN, 404).
- `import_hd-de-cuong-hoc-phan-fami-2025.py`: mỗi đề cương 2 mục (thông tin chung + mô tả; bảng đánh giá). Bảng lấy bằng pdfplumber, ô nguyên văn; ô gộp dọc lặp lại (file 6, 9, đã xem ảnh); bảng sang trang được ghép (file 51–56; lỗi cắt bảng phát hiện nhờ assert tổng tỉ trọng = 100). Bỏ danh sách chương vì trích tự động thiếu ở một số file. So ảnh: trang 1 file 41 khớp; file 3 (MI2020E) bản gốc không ghi số tín chỉ. `chua_xac_nhan_hieu_luc`. topic-31, course-31 imported.
- CTT bài viết 51636 → `tb-hoc-bong-tdn-20261-bv51636-2026` (xét học bổng TĐN học kỳ 2026.1, dẫn từ sổ tay mục 61) → review-20 imported; review-19/21 ghi thêm tên học bổng NĐ 179.
- topic-27 imported (QĐ 10370 Điều 14–15); không tìm thấy quy định NCKH sinh viên cấp Đại học.
- Dò thêm, không có kết quả: sổ tay mục 64 (thư viện) không có P.102; mục 126 không có hoàn học phí; trang SoICT mẫu ĐATN chỉ có link.
- `nn68-1` trượt lại (hạng 6) do IDF thay đổi — không sửa dữ liệu (mục 16, 23).
- Điểm cần chọn: `notes/can-quyet-dinh.md` mục 21–27.
- Kết quả: `input/` 965 file, 129 source_id; 188 câu, 186 đạt (`nn68-1`, `ctt-bang-1`). Requirement 130 imported, 44 not_applicable, 16 todo. Test 415, 29 lỗi pytest có sẵn.

## 14/11/2026 — Áp dụng quyết định 21a, 26a, 27a

- inventory-031/051/068/072/083 (văn bản CTT cũ), review-04/07/08/14/19/21/27/33 (ghi chú cũ không có nguồn), inventory-101 (Olympic, SharePoint không công khai) → `not_applicable`, lý do ghi trong requirement. Không đổi dữ liệu chỉ mục.

## 14/11/2026 — Quyết định 22b: phần kết quả học tập của bài cổng thông tin (sổ tay mục 58)

- `_ctsv_handbook.py`: thêm `inserts` (chèn bảng chép tay từ ảnh sau một dòng; số trong bảng chép tay không kiểm theo chữ trang mà đã so với ảnh). Chạy lại toàn bộ importer sổ tay: chỉ file bài 58 đổi.
- Bài 58 thêm mục "Các mục kết quả học tập trên cổng…": nguyên văn phần 4, bảng xếp loại "[đã chép tay từ ảnh TypeImg=5 của bài]", ghi chú biên tập nêu khác QĐ 5445 (TB yếu; cảnh báo Mức 3).
- Câu kiểm tra mới `xl-5445-1` (xếp loại theo quy chế) — QĐ 5445 vẫn trong top-5.

## 14/11/2026 — Quyết định 25c: tên chương trong đề cương FAMI

- Importer FAMI: trích tên chương từ cột nội dung (cả bảng nối trang sau, tiêu đề "Topics" của mẫu tiếng Anh 2024, số La Mã), bỏ "Bài tập Chương N", cắt trước mục con/phần A, B/tiêu đề tiếng Anh.
- Lần thử đầu sai ở: MI2034 ("Chương 6" lấy từ "Bài tập Chương 6"; chương thật là "Chương VI. Phân tích hồi quy"), MI2110 KSTN (nhiều chương trong một ô), MI1111 tài năng (mục con La Mã dính vào tên). Đã sửa; assert số chương = số lớn nhất trong lớp chữ cho cả 55 file; đọc lại toàn bộ 253 tên.
- Ba tên mất ký hiệu toán chép từ ảnh: MI1144/MI1144E chương 5 (ℝⁿ), MI2110 chương 3 (f(x) = 0).

## 14/11/2026 — Quyết định 23a: retriever ưu tiên đúng khóa khi câu hỏi nêu khóa

- Phân tích `nn68-1`: trang biểu mẫu ĐATN có BM25 22 nhưng điểm cộng tiêu đề 20,5 (khớp "đồ án", "tốt nghiệp", "xét nhận"), trong khi bảng K68 BM25 ~30, tiêu đề 5,5. Điểm tiêu đề không phân biệt khóa.
- Đo offline 6 phương án (script tạm, chỉ dùng retriever, không gọi mô hình) trên 198 câu: chọn phương án "khóa": đoạn không chứa khóa được hỏi (k68, k71…) nhận 0,75 thay vì 1,5 × IDF cho mỗi cặp từ trùng tiêu đề. hit@5 194/198 không đổi, hit@1 +1; 4 phương án dựa độ phủ/chặn đều giảm hit@5.
- `q-08_tai_nang_k71-2` thêm đáp án chấp nhận là văn bản chính thức K71 (mục "Danh mục chương trình").
- Test mới `tests/test_retrieval_cohort.py` (bật quy tắc → bảng đúng khóa đứng đầu; tắt → trang tiêu đề khớp đứng đầu; câu không nêu khóa giữ nguyên).
- Gate 189/190 (còn `ctt-bang-1`). Test 417, 29 lỗi pytest có sẵn. Không cần build lại `input/` (chỉ đổi code xếp hạng).

## 14–15/11/2026 — Quyết định 24b: học phần SoICT từ các quyển CTĐT

- `scripts/fetch_soict_ctdt.py` (mới): 8 trang chương trình đại học của SoICT → quyển CTĐT (link "tại đây"). Link DS-AI có tên file tiếng Việt: lần đầu tải bằng URL chưa mã hóa trả trang 404, mã hóa đúng thì tải được (PDF 1 trang tổng quan). Bản tiếng Pháp của quyển Việt-Pháp không nhập.
- `import_hd-ctdt-hoc-phan-soict-2026.py`: chỉ mã IT.
  - Danh mục: khối lượng và kỳ theo tọa độ chữ (gán cột kỳ gần nhất; nhận "x" của mô-đun tự chọn; ghép khối lượng xuống dòng "3(0-0-6-"/"12)"). Lần thử đầu bỏ sót HEDSPI 14 mã ("2 (2-0-0-4)" có dấu cách) và IT3940/IT4995 (khối lượng xuống dòng) — đã sửa. So ảnh: trang 13 Việt-Pháp, trang 11 KHMT khớp từng dòng; IT2030/IT3170 "—" đúng như bảng (không ghi kỳ).
  - Tên: từ phần mô tả cùng quyển; 11 tên chỉ có trong danh mục bị dính dòng bên cạnh → chép tay từ ảnh.
  - Mô tả: tiêu đề, gạch đầu dòng, Mục tiêu, Nội dung (tiếng Việt); gộp bản giống hệt nhau; thêm dòng kỳ học chuẩn từ danh mục cùng quyển.
  - Lỗi build "context < 400 token" do tiêu đề/programs dài → dùng tên chương trình ngắn (KHMT, KTMT…).
- Câu kiểm tra mới soict-1..3 đạt (`soict-2` chấp nhận mục danh mục hoặc mục mô tả IT3070 — cả hai ghi kỳ 4).
- `kh27-3` trượt (hạng 6, đồng điểm hạng 5) → `notes/can-quyet-dinh.md` mục 28.
- Kết quả: `input/` 1364 file, 130 source_id; 193 câu, 191 đạt (`ctt-bang-1`, `kh27-3`). Requirement 132 imported, 58 not_applicable, 0 todo. Test 417, 29 lỗi pytest có sẵn.

## 15/11/2026 — Quyết định 28b: retriever ưu tiên đúng mã học kỳ

- `app/tools/regulations/retrieval.py`: `SEMESTER` nhận "2026.2"/"20262" (không nhận "2023.1.0", MSSV, "2026-2027"); mã học kỳ của từng đoạn tính một lần khi nạp. Khi câu hỏi nêu mã học kỳ hoặc khóa mà đoạn không có, điểm cộng tiêu đề còn 0,75 thay vì 1,5 × IDF (BM25 không đổi).
- So offline bật/tắt trên 273 câu: hit@5 252 → 253, hit@1 không đổi; chỉ `kh27-3` thay đổi (trượt → hạng 4).
- Test thêm 2 ca (nhận diện mã học kỳ; bật quy tắc → đoạn đúng học kỳ đứng đầu, tắt → đoạn khớp tiêu đề đứng đầu).

## 15/11/2026 — Cải thiện `ctt-bang-1` (bản sao bằng), mục 29

- Chẩn đoán: câu hỏi "giấy tờ gì, bao lâu" nhưng nguồn chính thức (bảng Ban Đào tạo dòng 38) chỉ có nơi nộp/email/mẫu đơn; đoạn dòng 38 hạng 34 vì tiêu đề chung chung và nguồn viết "bản sao văn bằng".
- `fetch_hust_sources.py`: hỗ trợ file .docx (lưu `source.docx`, chữ đoạn văn từ `word/document.xml` bằng thư viện chuẩn); `_vn_pdf.load_meta` nhận `source.docx`.
- Nguồn mới `hd-mau-don-ban-sao-van-bang-2026` (mẫu đơn dòng 38 dẫn tới, ctt-sis.hust.edu.vn): 3 mục (giấy tờ nộp kèm; người được yêu cầu/nhận thay; mục cần khai). Không có thời gian xử lý.
- `_ctsv_handbook.py`: `heading_column` — tiêu đề mỗi đoạn bảng Ban Đào tạo ghi nhãn "[…]" của cột "Hạng mục viết tắt" (chỉ nhãn trong ngoặc vuông; ô lệch cột bị bỏ qua). Chạy lại các importer sổ tay: chỉ file Ban Đào tạo đổi.
- `ctt-bang-1` viết lại (bỏ phần "bao lâu"), thêm `ctt-bang-4`. Gate 194/194.

## 15/11/2026 — Chuẩn bị trích xuất thực thể (bước 2–6) và mẫu có trả phí

- Prompt trích xuất: cách đọc dòng ngữ cảnh, Ghi chú biên tập, bảng, danh mục học phần, trang link; tên chuẩn đơn vị đổi tên; cổng không được gộp; bắt buộc ghi "Khác <văn bản>" khi ghi chú nêu mâu thuẫn; nhóm hành vi bị cấm; không MocThoiGian chỉ là ngày; không dải khóa.
- Schema v4: bí danh có căn cứ (Phòng Đào tạo → Ban Đào tạo, Viện CNTT&TT → SOICT, Viện Toán ứng dụng/Khoa Toán - Tin → FAMI, Phòng CTSV → Ban CTSV) + `alias_evidence`, `do_not_merge`. `json_to_records` chuẩn hóa tên khi khớp nguyên tên bí danh; tên lặp nguyên văn vẫn bị từ chối như cũ.
- `scripts/check_entity_grounding.py` (mới): chỉ mục cũ 282/311 (90,7%) thực thể tên riêng có trong nguồn; lộ các tên chung chung/sai schema.
- Prompt báo cáo community: giữ hiệu lực, nêu cả hai khi văn bản lệch nhau, tín chỉ/kỳ theo từng CTĐT, tên chuẩn, hạn đã qua.
- `evals/regulations/graph_questions.jsonl`: 16 câu tổng hợp/mâu thuẫn cho chế độ graph (đã đối chiếu dữ kiện).
- `repair_index.py --sample`. Mẫu lần 1 (7 file): nhà cung cấp trả 402 "giá model đổi" — dừng ngay, không lượt nào được chấp nhận. Mẫu 15 file (sau khi giá được chấp nhận): qua mọi cổng; thực thể tên riêng có trong nguồn 33/34; báo cáo giữ AND/OR, hiệu lực. Lỗi: thực thể bảng xếp loại (bài cổng thông tin) không kèm cảnh báo khác QĐ 5445; đoạn kỷ luật chỉ 1 thực thể; "31/8/2026"; "K67-K70". Sửa prompt → 3/4 hết.
- Nguyên nhân lỗi còn lại: mục dài bị builder chia làm 3 phần, ghi chú biên tập chỉ ở phần cuối. `corpus_builder_v4.render_group`: khi chia mục, ghi chú biên tập đi kèm mọi phần (như dòng ngữ cảnh). `input/` 1367 → 1409 file; gate 194/194; test 430.
- Đo tốc độ: 20–90 giây/lượt trích xuất.
- Mẫu 16 file lần 3: một phản hồi bị cắt (`finish_reason=length`, mặc định của nhà cung cấp) → cả lượt dừng, 6 đoạn trống. Sửa: `max_tokens: 16384` cho model trích xuất; phản hồi bị cắt vì độ dài được thử lại một lần với yêu cầu JSON gọn (mô tả ≤ 25 từ); lý do khác vẫn dừng ngay; ghi `finish_reason` vào attempts. Mẫu lần 4: qua mọi cổng, 118 thực thể, tên riêng có trong nguồn 100%, cả hai thực thể xếp loại kết thúc bằng "Khác Quy chế đào tạo 2025 (QĐ 5445/QĐ-ĐHBK)…", bảng SoICT 5/5 mã, không ngày trần, không dải khóa.
- Chạy toàn bộ (1409 file) bắt đầu 01:42 → `output_runs/repair-full-20261115-014257-254389`.
- E5 cục bộ dựng lại (1677 đoạn, mã hóa mới 661). So BM25 và lai (rrf60), top 5: câu thật (real, 82) lai +4/−0 (hv007, kl001, ct001, ng008); holdout −1 (h003); corpus_questions 187 → 182 (mất q-08_tai_nang_k71-1, q-13_ren_luyen-1, q-25_viec_lam-1, fee-khoa-hoc-may-tinh-2026, nn68-1). Tổng +4/−6, thêm ~830 MB RAM, ~2× độ trễ → giữ tắt.
- Chạy toàn bộ: lần 1 dừng ở 1190/1409 (một lượt sửa đầu mút bị từ chối được coi là lỗi cuối) → lượt sửa bị từ chối nay rơi về lượt thử lại thường; cổng nhãn quan hệ bỏ qua nhãn giữa câu như "[TOEIC]". Lần 2 qua cổng đồ thị, dừng trước embedding: 14 ID báo cáo trùng (GraphRAG băm chỉ full_content; cụm cha/con cùng thành viên) → ID = cụm + nội dung; 1 cụm (503, MI1111E/MI1121E) hai lượt không có findings hợp lệ → lượt cuối giữ 10 findings đầu hoặc lấy title/summary của chính mô hình làm 1 finding, thay cả `formatted_response` mà GraphRAG đọc.
- Kết quả: `output_runs/repair-full-20261115-091225-416924`, mọi cổng đạt, `ready_to_activate: true`, vector entity/text unit/report đủ. 1409 tài liệu, 4735 thực thể, 8829 quan hệ, 1081 cụm/báo cáo (cũ: 115 / 966 / 975 / 161). Tên riêng có trong nguồn 989/1110 (89,1%); 120/121 còn lại chỉ thêm phần ngoặc hoặc ≥60% từ có trong nguồn, 1 tên sai dạng "BAN_DAO_TAO". Không MocThoiGian chỉ là ngày, không dải khóa. Còn tách tên: BAN_DAO_TAO/BAN ĐÀO TẠO, 3 biến thể CTT-SIS, "KHOA TOÁN - TIN (FAMI)"/FAMI, "KHÓA 68"/K68.
- Sửa chế độ graph trong app: `default_completion_model` thiếu `api_base` (gửi khóa DeepSeek tới OpenAI); subprocess `graphrag query` in tiếng Việt qua cp1252 → lỗi. `eval_graph_questions.py --vectors`: `query --data` vẫn đọc vector của output/ → câu trả lời "dữ liệu trống".
- Đánh giá 16 câu graph (chấm tay các câu bị đánh dấu): chỉ mục cũ 48/53 ý (proxy) nhưng trả lời "không có dữ liệu" ở g01, g03, g07, g13, g14 và sai số học ở g14 (1,7 "giữa 1,0 và 1,5"). Chỉ mục mới 50/53, cả 5 câu đó có câu trả lời đúng nguồn: g01 đủ KKHT/TĐN Nhóm 1/tài năng 5.500.000 đ; g03 tuần 22 (25/1/2027), Tết tuần 23–24, học phí 22/2–7/3 và 10/5–23/5/2027; g07 ba văn bản theo khóa; g13 bảng 10/10/30/50 đúng ở MI1016/MI1110Q/MI1112/MI1141; g14 "Yếu" theo QĐ 5445, cổng hiển thị "TB yếu". Không câu nào khẳng định điều bị cấm.

## 2026-11-15 — Kích hoạt chỉ mục mới + gộp tên

- Kích hoạt `output_runs/repair-full-20261115-091225-416924` vào `output/` (người dùng đồng ý). Bản cũ chuyển nguyên vẹn sang `output_runs/backup-output-20261115-151002` (quay lại: đổi tên thư mục). Audit trên `output/`: passed, đủ 3 bộ vector; câu graph thử qua adapter trả lời đúng học bổng K71 (28 s).
- Thêm alias khớp nguyên tên vào `config/entity_schema.json`: BAN_DAO_TAO→BAN ĐÀO TẠO; "CTT-SIS (CTT-SIS)", "CTT-SIS (ctt-sis.hust.edu.vn)"→CTT-SIS; "Khoa Toán - Tin (FAMI)"→FAMI; "Khóa 68/69/70"→K68/K69/K70 (nguồn: "khóa 68 trở về sau" trong QĐ ngoại ngữ K68); CTSV→BAN CÔNG TÁC SINH VIÊN; "Đại học Bách khoa Hà Nội (HUST)/(ĐHBK)"→HUST; "Trường CNTT và Truyền thông (SOICT)"→SOICT. Không gộp CTSV.HUST.EDU.VN với ICTSV (chưa xác minh là một hệ thống). Chạy lại full vào staging; trích xuất từ cache.
- Kết quả chạy lại có alias (`output_runs/repair-full-20261115-151155-854036`): mọi cổng đạt, đủ 3 bộ vector, `ready_to_activate`. 4724 thực thể / 8805 quan hệ / 1097 cụm (bản đang dùng: 4735 / 8829 / 1081). Cả 11 tên đã gộp; CTT-SIS 15 đoạn (trước 8+4+3).
- Đánh giá 16 câu graph: 52/53 (bản đang dùng 50/53). g03 thêm đủ mốc học phí, g08 thêm ý còn thiếu; chỉ g02 còn thiếu "cấp bản sao văn bằng". 9 câu bị cờ must_not_claim đã đọc tay: đều là câu phủ định/giới hạn đúng (vd. rút/hủy học phần "chỉ nhận qua email, không nhận trực tiếp"; GDQP-AN chỉ miễn phần thực hành kỹ năng quân sự). Chưa kích hoạt — chờ người dùng.
- Kích hoạt bản có alias vào `output/` (người dùng đồng ý). Bản trước đó (repair-full-20261115-091225) sao lưu ở `output_runs/backup-output-20261115-174901`; bản gốc tháng 10 vẫn ở `output_runs/backup-output-20261115-151002`. Audit `output/`: passed, đủ 3 bộ vector; câu thử "Quên mật khẩu CTT-SIS" trả lời đúng (19 s).

## 2026-11-15 — Eval 82 câu real.jsonl: graph tắt vs bật (chỉ mục mới)

- `scripts/eval_regulations.py` trước luôn tắt graph; thêm `--graph` (cần `--with-model`) để chạy như chế độ auto của app, và ghi `graph_used`/`graph_message` mỗi câu. Kết quả: `evals/regulations/real82_graph_off.json`, `real82_graph_on.json`.
- 63/82 câu route sang hybrid; 62 có ngữ cảnh graph, 1 hết hạn 45 s.
- Câu cần xem lại (rule check): 35 → 30. Graph sửa 12 (hb002, hp001, hs001, hs005, ng001, ng004, rl003, tn001, tn003, ts002, ts004, ts005), làm lệch 7: hv005, hv008 là trả lời dự phòng do model rỗng (ngẫu nhiên); hv009, rl004, ng_control_01 bỏ chi tiết (mốc đăng ký K70, phòng 101–105 C1, nhóm "CTĐT chuẩn khác"), không sai; u007 vẫn từ chối đúng (đổi cách diễn đạt); ng_clarify_01 thiếu câu "không nêu mức TOEIC chung".
- Trả lời rỗng do `reasoning_tokens=1600` hết hạn mức: 13 (tắt) / 7 (bật) — vấn đề riêng của model trả lời, không do chỉ mục.
- Độ trễ truy xuất trung vị: ~0 s (tắt) → 17,3 s (bật); tối đa 45 s.
- Địa chỉ Ban Đào tạo: "C1-202A" chỉ có trong 7 ghi chú archive không ngày (original_20261022) + 1 trang ctt không ngày; bảng thủ tục chính thức (17/10/2026) ghi phòng 109 nhà C1. g02 thiếu "bản sao văn bằng" là do truy xuất: dòng 38 có trong input.

## 2026-11-15 — max_tokens model trả lời; địa chỉ Ban Đào tạo

- `ADVISORY_MAX_TOKENS` (mặc định 4000, kẹp 1600–8000) thay cho 1600 cố định: proxy bỏ qua `thinking=disabled`, ở 1600 model có lúc dùng hết cho suy luận và trả rỗng (13/82 khi tắt graph). Lượt kiểm chứng 82 câu KHÔNG dùng được: tiến trình khởi chạy bằng `&` vẫn sống nên hai lượt cùng ghi một log/file, và từ câu 71 proxy trả 503 "No available channel for model deepseek-v4-flash" (gọi thử riêng một lần cũng 503). Đã xóa file kết quả hỏng; chạy lại khi proxy hoạt động. Phần đã chạy trước lỗi: 1 câu rỗng (dùng hết 4000 token suy luận) trong ~70 câu.
- Địa chỉ Ban Đào tạo: nguồn chính thức không thống nhất — hd-lien-he-don-vi-2026 (29/7/2026) "Phòng 106 – 108 nhà C1"; hd-thanh-toan-ra-truong-2026 (29/7/2026) "Ban Đào tạo - 202 Nhà C1"; hd-thu-tuc-ban-dao-tao-2026 (17/10/2026) "phòng 109 nhà C1" ở mọi dòng. Ghi chú archive ghi "C1-202A".
- Đánh dấu superseded 4 mục archive chỉ chứa liên hệ (lien_he_cac_phong_ban / Ban Đào tạo; faq_phuc_khao_diem / liên hệ điểm chưa lên; quy_dinh_hoc_phi / liên hệ học phí; so_tay_tan_sinh_vien / liên hệ nhanh). Giữ mục "Thủ tục" bảo lưu/thôi học (còn "C1-202A") vì là văn bản từng bước duy nhất — bỏ đi làm hỏng 3 test truy xuất bảo lưu/thôi học và mất ý công nợ chưa có nguồn chính thức khác.
- `input/`: 8 file thamkhao đổi, vẫn 1409 file. Câu coverage q-17_don_vi_lien_he-1 (sinh từ tiêu đề mục S033 vừa bỏ) đổi nhãn sang hd-lien-he-don-vi-2026 / hd-thu-tuc-ban-dao-tao-2026; gate 194/194. Chỉ mục graph (`output/`) chưa dựng lại cho thay đổi này.

## 2026-11-15 — Đổi nhà cung cấp model trả lời: tongkhoapi → api.xah.io

- key.tongkhoapi.com: deepseek-v4-flash/deepseek-chat 503 "No available channel … group tietkiem"; catalog công khai (/api/pricing) không còn DeepSeek/Qwen; 47 model còn liệt kê đều 503/500, một lần 401 "Tài khoản đã hết credit". INTENT_MODEL=deepseek-v4-flash trên xah.io trả 404 (không có id đó) từ trước.
- Thử 17 model DeepSeek trên xah.io với 6 câu real (prompt + ngữ cảnh thật; hv001, bl001 trượt ở mọi model): chọn `deepseek-v4.1-flash` (4/6, trung vị 4,8 s, tối đa 12 s, 0 token suy luận); dự phòng `h2ketnoi/DeepSeek-V4.1-Flash-1017` (3/6, tối đa 5,7 s). Loại: model bỏ qua thinking=disabled (tranhieu13102003, tuanxedich28 ×2, dungcsnd113 — có câu rỗng sau 4000 token suy luận), model lỗi toàn bộ (nghiaphan0633/deepseek-v4.1-flash, phuocanh421994/DeepSeek-V4-Pro-0813).
- Code: `is_deepseek()` nhận id có tiền tố người bán; `ADVISORY_FALLBACK_MODELS` (thử khi model chính lỗi/rỗng; log tên model + loại lỗi). `.env` cũ: `.env.bak-tongkhoapi-20261115` (gitignored).
- Eval 82 câu, bật graph, chỉ mục đang dùng (`real82_graph_on_v41flash.json`) so với deepseek-v4-flash/tongkhoapi (`real82_graph_on.json`): câu cần xem lại 30 → 23; trả lời dự phòng 7 → 0; từ chối câu ngoài phạm vi 0,7 → 0,8; hỏi lại 1,0 → 0,89 (ng_clarify_04 vừa hỏi lại vừa liệt kê mức N3 theo khóa); thời gian model trung vị 7,5 s → 4,2 s (tối đa 18 s); graph hết hạn 1 → 0. 5 cờ mới đọc tay, không sai: ts005 bị cờ vì expected_answer trong real.jsonl còn ghi "C1-202A" và "C1-101 đến 105" (ghi chú archive); câu trả lời mới nêu phòng 109 kèm ghi chú mâu thuẫn.
- ts005 (real.jsonl) đổi nhãn: expected_answer bỏ phòng ("C1-202A", "C1-101 đến 105" từ ghi chú archive; câu hỏi không hỏi phòng; nguồn chính thức mâu thuẫn về phòng Ban Đào tạo) và bỏ KTX (không có trong danh sách thủ tục của Ban CTSV ở hd-lien-he-don-vi-2026); acceptable_sources/expected_sections chuyển từ S048 "5. Liên hệ hỗ trợ nhanh" (đã superseded) sang hai mục Ban Đào tạo / Ban CTSV của hd-lien-he-don-vi-2026. Truy xuất: hit cả nguồn và mục; câu trả lời v4.1-flash đã lưu chấm lại offline: đạt.
- Chỉ mục có ghi chú phòng Ban Đào tạo: `output_runs/repair-full-20261115-190129-648829` — mọi cổng đạt, đủ 3 bộ vector; 1412 tài liệu, 4736 thực thể, 8812 quan hệ, 1102 báo cáo. "202A" còn trong 3 text unit (hai mục thủ tục bảo lưu/thôi học giữ lại + trang du học sinh) và mô tả thực thể BAN ĐÀO TẠO (P.202-C1 trong phiếu thanh toán ra trường).
- Eval 16 câu graph với deepseek-v4.1-flash: chỉ mục đang dùng 49/53, chỉ mục mới 49/53 (với deepseek-chat/tongkhoapi trước đây: 52/53 — chênh do model). Không khẳng định cấm (đọc tay 8 câu bị cờ). g02 bản mới: "Nơi nộp theo bài mới nhất là phòng 109 nhà C1 (một số bài khác ghi phòng khác)"; bản đang dùng: "109-C1, tầng 1 nhà C1". g03 bị chấm thiếu "nghỉ Tết" dù câu trả lời có tuần 23–24 (1/2 và 8/2/2027).
- Kích hoạt `repair-full-20261115-190129-648829` vào `output/` (người dùng đồng ý); bản trước (alias) ở `output_runs/backup-output-20261115-215927`. Audit `output/`: passed, đủ 3 vector. Câu thử "Ban Đào tạo ở phòng nào, nộp đơn thôi học ở đâu?": phần phòng nêu đúng 109 (bài 17/10/2026) kèm 106–108 và 202; nhưng phần nộp đơn thôi học vẫn dẫn "C1-202A bàn 6" từ mục archive FAQ thôi học / Thủ tục (giữ lại có chủ ý).
- Ghi chú biên tập cho mục archive giữ lại: `REVIEWED_NOTES` + `archive_note()` trong rebuild_input.py, builder nối vào thân mục. Hai mục FAQ Bảo lưu & Thôi học / Thủ tục giờ kèm ghi chú: "C1-202A bàn 6" là ghi chú cũ; bảng 17/10/2026 ghi phòng 109 nhà C1; văn bản 29/7/2026 ghi 106–108 và 202. `input/`: 4 file kb_05 thamkhao đổi/thêm (1413 file); gate 194/194; test mới `tests/test_archive_notes.py`.

## 2026-11-15 — Truy xuất: đoạn sau đại học và "bảo lưu"

- hv001, bl001 trượt ở mọi model (17 model). Nguyên nhân: chunk sau đại học (topic 33) chen vào câu hỏi đại học — "bảo lưu kết quả học tập" chỉ có trong tiêu đề Điều 35 (thạc sĩ) nên Điều 35 đứng đầu (39,3) và câu trả lời bl001 dùng quy định thạc sĩ (nghỉ tối đa 12 tháng); Điều 16 (đại học) đứng hạng 57 vì không chứa chữ "bảo lưu" (quy chế viết "nghỉ học tạm thời").
- Sửa `LinearGraphRetriever.search`: chunk `kb_33_*` giữ 0,5 điểm lexical khi câu hỏi không nêu bậc sau đại học (thạc sĩ/tiến sĩ/cao học/sau đại học/nghiên cứu sinh/học viên/NCS); `QUERY_ALIASES` {"bảo lưu" → "nghỉ học tạm thời"} thêm từ với trọng số 0,5 và cặp từ cho thưởng tiêu đề.
- Đo offline: 187 câu corpus — hit@1/3/5 157/173/187 không đổi, 1 câu lên hạng (real-1 3→2), không câu nào xuống. 82 câu real — source recall 0,6192→0,6424, section recall 0,6204→0,6412, section hit 0,75→0,7639; chỉ có cải thiện (hv001, bl001, bl002, tn001). Câu bảo lưu: Điều 16 hạng 57→4; câu "học viên thạc sĩ bảo lưu" vẫn Điều 35 đầu.
- Model thật: bl001 đạt (Điều 16, 04 học kỳ chính, phòng 109). hv001 vẫn hỏi lại khóa/chương trình do system prompt ("điều kiện phụ thuộc khóa và chương trình") — chưa sửa, cần chạy lại nhóm ng_clarify nếu đổi prompt.
- Dọn `output_runs/` (người dùng đồng ý, quyền `Bash(rm -rf output_runs/*)` trong `.claude/settings.local.json`, gitignored): xóa 24 thư mục chạy thử/mẫu/hỏng/dở và hai lần dựng 091225, 151155 (đã so từng byte giống `backup-output-20261115-174901` và `-215927`). Còn: 3 backup, 190129 (nguồn của `output/`), 220755 (đang dựng). 581 MB → 325 MB.
- So model truy vấn graph (16 câu, chỉ mục đang dùng 190129, `eval_graph_questions.py --model`): rouyea98/deepseek-flash 51/53 (thiếu g02 hoãn thi, bản sao văn bằng; 9 cờ must_not_claim đọc tay — đều phủ định/giới hạn đúng; trung vị 21 s, tối đa 32 s); deepseek-v4.1-flash 49/53 (22 s/30 s); rouyea98/deepseek-v4-pro 47/53 (g02 hết hạn 45 s); vantoanbk57/deepseek-v4.1-flash-1017 lỗi cả 16 câu.
- Đổi model truy vấn graph (`settings.yaml` default_completion_model) sang rouyea98/deepseek-flash (người dùng đồng ý); chatbot chính giữ deepseek-v4.1-flash. Thử "Ban Đào tạo ở phòng nào?": 20 s, phòng 109 theo văn bản 17/10/2026.
- System prompt model trả lời: thêm ngoại lệ — câu hỏi không liên quan ngoại ngữ mà quy chế có mức chung cho đại học (tín chỉ, học phí, thủ tục) thì nêu mức chung trước rồi các trường hợp khác, thay vì chỉ hỏi lại. Bản đầu (thu hẹp quy tắc hỏi lại chỉ còn ngoại ngữ) làm hỏi lại đúng 0,89→0,67, hỏi thừa 0→0,25 (ng_clarify_01/02, ng_control_02) nên bỏ; bản giữ nguyên câu cũ + ngoại lệ: 10 câu (hv001 + 9 câu hỏi lại, tắt graph) ×2 lượt — hỏi lại đúng 0,89 và 1,0, hỏi thừa 0; hv001 nêu 12–24 TC, năm cuối không áp ngưỡng, hè 8 TC (còn thiếu Điều 19).
- Sửa lỗi do chính phiên này gây ra: `graph_used`/`graph_message` thêm vào eval_regulations (commit df9b8f2) làm hỏng `test_regulations_clarification_detector.test_saved_ng_clarify_04_…` (SimpleNamespace không có `graph`); các lần so test sau đó dùng mốc chụp sau commit đó nên không thấy. Nay dùng getattr; bộ test về lại đúng 29 lỗi import pytest có sẵn.
- CLAUDE.md (không commit, theo lựa chọn người dùng) cập nhật: chạy/kích hoạt chỉ mục, quyền dọn output_runs, các eval (`--graph`, `--model`, `--vectors`), REVIEWED_NOTES, mâu thuẫn phòng Ban Đào tạo, điều chỉnh truy xuất, nhà cung cấp và model.
- g02 (graph-only) luôn thiếu "hoãn thi cuối kỳ", "cấp bản sao văn bằng" ở mọi model: graph có đủ thực thể (mô tả ghi nộp đơn trực tiếp, phòng 109) nhưng local search chỉ đưa 4 thực thể giống nghĩa nhất vào ngữ cảnh (thôi học có "nộp trực tiếp" ngay trong tên; mô tả bản sao mở đầu bằng email); thực thể gom nhóm "NỘP TRỰC TIẾP HOẶC BIỂU MẪU RIÊNG…" degree 0. BM25 cho đúng câu đó đưa lên TT 22, 24–26, 31, 38. Hỏi qua app chế độ auto (router chọn linear, 10,5 s): 5/5 ý, đúng phòng 109 kèm ghi chú mâu thuẫn phòng, nêu rõ tiếp nhận trở lại thì ngược lại (chỉ email); cờ must_not_claim là trùng từ (câu trả lời không nói rút/hủy nộp trực tiếp). Không sửa dữ liệu.
- Chế độ truy xuất luôn `auto` (người dùng yêu cầu): giao diện vốn đã gửi cố định `mode:'auto'` (không có ô chọn); nay `ChatRequest.mode` bị ép về auto (client cũ gửi giá trị khác vẫn được nhận, giá trị bị bỏ qua) và tool `search_regulations` của agent không còn tham số mode. Test: agent (tool gọi không có mode → router chọn linear cho "nộp ở đâu?"), test API mới `test_requested_mode_is_ignored_and_auto_is_used`; các test API dạng pytest tắt graph để không gọi GraphRAG trả phí; chạy thủ công đạt. Bộ test: 29 lỗi import có sẵn.
- Giao diện theo kiểu Claude web (người dùng yêu cầu): lớp CSS mới cuối `app/web/styles.css` (nền ngà ấm, thanh bên #f3f1ea, nhấn #c4633f, chữ có chân cho lời chào/câu trả lời; tin người dùng bong bóng phải, câu trả lời không khung, ẩn avatar; khung soạn thảo nổi bo 22px); màn hình trống đặt lời chào + khung soạn thảo giữa trang bằng `:has()`, lời chào biến mất khi gửi tin đầu; `app/web/layout.js` dùng chung 5 trang: thu gọn thanh bên (nhớ trong localStorage), ≤860px thành ngăn kéo có nền mờ, Esc/bấm ngoài để đóng (trước đây điện thoại không có điều hướng). Sửa lỗi cũ: Georgia thiếu chữ Việt dựng sẵn trên Windows ("Trình kê´t nô´i") → dùng Palatino Linotype; thẻ dự án nền trắng có viền. Dòng chú thích dưới khung soạn thảo: "BK-Copilot có thể nhầm. Hãy kiểm tra nguồn trích dẫn trước khi làm thủ tục." Kiểm tra bằng ảnh chụp Playwright (Chrome hệ thống) desktop/điện thoại; không có test giao diện; bộ test 29 lỗi import có sẵn.
- Chế độ tối: script dùng một lần chuyển 182 màu viết cứng (nền/chữ/viền) trong styles.css, project-home.css, planner.css thành biến `--c-<bg|fg|bd>-<hex>`; `app/web/theme-tokens.css` giữ giá trị sáng gốc và giá trị tối suy ra (đảo độ sáng màu trung tính về dải tối ấm, giữ màu nhấn, chữ trắng trên nút giữ trắng, nền trắng → #363430 sáng hơn nền trang #1e1d19). Mặc định theo hệ thống; nút "Giao diện: Tự động/Sáng/Tối" cuối thanh bên (localStorage `bk-theme`, áp trong <head> trước khi vẽ). Kiểm tra: ảnh chế độ sáng so từng pixel với trước — trùng, chỉ khác ở nút giao diện mới; ảnh tối 8 trạng thái; nút `.skill-upload` (Dự án mới/Thêm skill) sửa riêng thành nền sáng chữ tối; chu kỳ nút và lưu lựa chọn qua tải lại đều đúng.
- 16/11/2026 — Nhà bán `mainnewnol/text-embedding-3-large` rời xah.io (404 giữa bước embedding của lần dựng 220755). Đổi sang `haiphu95pdp/text-embedding-3-large`: vector của 3 đoạn văn so với vector cũ có cosine 0,99992–0,99999, nên cùng model, không phải dựng lại. `embed_existing_index.py --execute` tạo đủ 4741/1413/1089 vector; `audit_full` đạt; eval graph 51/53 (bằng bản 190129; được g02, hụt một ý ở g03 và g08).
- 16/11/2026 — Kích hoạt `repair-full-20261115-220755-190090` vào `output/` (người dùng đồng ý). Bản cũ (190129) lưu ở `output_runs/backup-output-20261116-021043`. `audit_full` trên `output/` đạt; truy vấn graph thật trả lời phòng 109 nhà C1 kèm ghi chú thay "C1-202A". Cần khởi động lại app để nạp chỉ mục và cấu hình embedding mới.
- 16/11/2026 — Định tuyến: luật từ khóa trước mô hình phân loại ý định viết lại theo nguyên từ (`app/core/routing_text.py`); 211 câu có nhãn trong `evals/routing/`. Hai bộ do agent viết độc lập: luật cũ 61% và 63%, lần sửa đầu 81% và 80%; câu hỏi kiến thức không còn bị hiểu thành lệnh.
- 16/11/2026 — Cấu trúc: mỗi skill có sẵn một thư mục `app/skillset/<skill>/` (code + skill.yaml/SKILL.md/handler); phần dùng chung ở `app/core/`; bỏ toàn bộ module chuyển tiếp, sửa thẳng import. Chạy toàn bộ test bằng pytest (cài ngoài .venv): 897 đạt.
- 16/11/2026 — Eval 82 câu có graph (code cũ, chỉ BM25, chỉ mục 220755): trúng nguồn/mục 77,8%/76,4% (trước 76,4%/75,0%), độ phủ nguồn 64,2% (61,9%); hỏi lại đúng 6/9 (trước 8/9), hỏi thừa 0,25, từ chối câu ngoài phạm vi 0,7 (0,8); 24 câu cần xem (trước 23). Báo cáo `evals/regulations/real82_graph_on_220755.json`.
- 16/11/2026 — Hỏi đáp sinh viên (người dùng yêu cầu sửa hết và "không bao giờ tắt hybrid"): hybrid BM25 + vector E5 (RRF, A3) luôn bật, bỏ công tắc env; chỉ mục vector cũ so với `input/` (hybrid thật ra vẫn đang rơi về BM25) nay tự dựng lại phần đổi, chỉ cho kho `input/` thật (test với thư mục tạm đã từng ghi đè `.cache/embeddings/regulations.npz`; đã dựng lại đủ 1676 đoạn, 439 s). Câu gõ không dấu: BM25 có thêm không gian từ đã gập dấu, rồi khôi phục dấu bằng cặp từ của kho trước khi tìm. 72 câu có nhãn (chỉ truy xuất, không gọi model): có dấu BM25 77,8% → hybrid 81,9% trúng nguồn; không dấu 9,7% (cũ) → 81,9%. Bộ chọn đường so nguyên từ trên văn bản gập dấu, tra cứu trực tiếp chỉ dùng linear (không gọi GraphRAG trả phí); câu nối tiếp ("Còn K67 thì sao?") dùng chủ đề câu trước (`app/core/follow_up.py`); bỏ đường trả lời trùng lặp (`REGULATIONS_TOOL_ENABLED`); `ADVISORY_TIMEOUT_SECONDS` riêng (60 s); GraphRAG chạy trong tiến trình, bảng nạp sẵn lúc khởi động (4 s), lỗi thì lùi về CLI. 952 test đạt.
- 16/11/2026 — Lịch cá nhân (skill 2/10, người dùng yêu cầu "sửa tất cả" A–H). Thử trên DB tạm xác nhận 2 lỗi: (1) một lịch có giờ hỏng làm `tick()` ném `ScheduleDataMissing` nên không lịch nào được nhắc nữa; (2) xóa lịch lặp chỉ thêm `excluded_starts` (xóa cả năm → 53 buổi loại trừ, chuỗi vẫn nhắc sau đó). Đã sửa: bộ nhắc bỏ qua lịch hỏng và báo qua `last_error`; gửi Telegram ngoài `lock` (chỉ giữ khóa khi ghi sổ); "xóa cả chuỗi" (`delete_series`, nhận diện nguyên từ trên văn bản gập dấu, kèm gợi ý trong bản xem trước xóa) xóa hẳn dòng sự kiện; bản xem trước chỉ hiện lịch cùng ngày với lịch mới (lịch lặp: 2 tuần đầu) và ghi số lịch ẩn; "xem lịch" gộp thời khóa biểu trong hồ sơ học tập, có ghi nguồn, không xóa/sửa được qua lịch Telegram; sửa theo số thứ tự ("sửa lịch số 2 sang 14h") giữ các trường khác, giữ thời lượng, và giữ các ngày đã bỏ của chuỗi; bảng ghi "(hôm sau)" cho lịch qua đêm, lặp hiển thị "hàng tuần T2…" thay RRULE. Gỡ `/v1/planner/*`, `POST /v1/google/sync`, `planner.py`, `app/web/planner.js` (không trang nào nạp), `scripts/archive/check_planner_browser.py`; `Lesson` + `parse_text` sang `personal_calendar/models.py` (lớp contracts), bớt 4 ngoại lệ phân lớp (58 → 54). `data/planner.sqlite3` (0 dòng) giữ nguyên. Prompt ý định có thêm 2 câu (delete_series, sửa theo target_index); chưa chạy eval ý định có model (tốn phí). 12 test mới `tests/test_calendar_review_fixes.py`; 950 test đạt.
- 16/11/2026 — Đăng ký học phần/lớp (skill 4/10, người dùng yêu cầu "làm tất cả"). Trước đây một tin "đăng ký lớp 123456" là app bấm đăng ký thật (test cũ xác nhận), không có bản xem trước; nay mọi đăng ký/hủy hiện bảng (mã, học kỳ, buổi học đọc từ cổng, dữ kiện hồ sơ chưa kiểm tra được) và chỉ gửi sau "chốt"; `_interact` không còn bấm được nút đăng ký/hủy/xác nhận. Đăng ký lớp không còn bắt buộc Google: kiểm tra trùng với hồ sơ + lịch nhắc trên máy (Google chỉ đọc thêm nếu đã kết nối); lớp đăng ký thành công lưu vào hồ sơ (`portal-confirmed`) rồi đưa bảng chờ "chốt lịch" nhắc qua lịch mặc định; hủy lớp gỡ buổi học khỏi hồ sơ và lịch nhắc Telegram. Hồ sơ thiếu dữ kiện chỉ cảnh báo (trước: đòi 4 dữ kiện mỗi môn mới mở cổng); biết chắc không đạt vẫn chặn. "Thử lại mã X" cho mã có kết quả chưa xác định (chỉ mã ghi trong `state['hust_unknown']`, vẫn đọc lại cổng và cần chốt). Adapter: chọn học kỳ thống nhất (`semester_is_select`), quét lịch/liệt kê lớp kiểm tra `audited` + đăng nhập trước; đọc TKB theo thứ + tuần học (`schedule_weekday`, `schedule_weeks`, `week1_monday`). Khóa hồ sơ dùng học kỳ chuẩn hóa. `config/hust_adapter.json` vẫn `audited: false`, selector null: cần buổi khảo sát cổng với tài khoản người dùng (kể cả ngày thứ Hai tuần 1 — kho dữ liệu không ghi). 13 test mới `tests/test_registration_review_fixes.py`; 963 test đạt.
- 16/11/2026 — Đăng ký học phần/lớp đổi hướng theo "Hướng dẫn đăng ký lớp học 2026" (người dùng gửi PDF): trên QLĐT, sinh viên tích lớp ở Bước 1 rồi gửi cả lô ở Bước 2; bước gửi có reCAPTCHA; không có ô chọn học kỳ; tiết ghi theo buổi "T5 (C) Tiết 4-6". Người dùng chọn: chỉ cần mã lớp + mã học phần, sinh viên tự gửi trên cổng, không lưu TKB/nhắc lịch sau đăng ký, không cần bảng giờ tiết. Đã làm: gỡ adapter Playwright (`hust_browser.py`, `config/hust_adapter.json`, `/v1/chat/hust/inspect|screenshot`, công cụ `browser_*`, sổ `attempt`, thẻ hust_login/ảnh kết quả trong chat.js; bảng hust_attempts cũ giữ nguyên, `data/hust-browser/` không đụng); `task_registration` trả bảng mã lớp/mã học phần + các bước trên cổng (đăng ký, hủy), không chờ "chốt" vì không gửi gì; `class_table.py` đọc bảng lớp dán/chụp ở Bước 1 (ô nhiều buổi xuống dòng vẫn ghép đúng), điền mã học phần, báo lớp đủ chỗ, quy tắc TN và LT/BT, trùng lịch giữa các lớp chọn theo thứ + buổi S/C + tiết + tuần (không đổi tiết ra giờ); chỉ có mã học phần thì liệt kê lớp từ bảng để chọn số. Hồ sơ học tập chỉ cảnh báo khi biết chắc không đạt. Ngoại lệ phân lớp 54 → 48. 11 test mới `tests/test_registration_checklist.py` (thay test adapter); 959 test đạt.
- 16/11/2026 — Đăng ký lớp: người dùng muốn app làm thay ("tôi cần bạn làm cho tôi"). App giờ tự chọn lớp và thao tác QLĐT; sinh viên chỉ đăng nhập Office 365 và tích reCAPTCHA (app không giải/vượt reCAPTCHA). `timetable.py` đọc file TKB của kỳ (.xlsx bằng thư viện chuẩn, không cần openpyxl; .csv; hoặc dòng dán từ Excel) theo tên cột, gộp các buổi theo Mã_lớp, đọc Mã_lớp_kèm, Cần_TN, SLĐK/SL_Max, Kíp, BĐ/KT; file đặt ở `data/tkb/` (gitignored). `class_table.plan_classes`: mỗi học phần một lớp chính (LT+BT, hoặc BT khi LT/BT tách, tính cả lịch lớp kèm) + lớp TN khi cần, bỏ lớp đủ chỗ, ưu tiên Ghi_chú đúng khóa (K70S… lấy từ tin nhắn), tìm tổ hợp không trùng lịch. `qldt_portal.py` (Playwright, Chrome của sinh viên, hồ sơ `data/hust-browser/`): Học tập → Đăng ký lớp học phần, kiểm tra kỳ trên tiêu đề, Bước 1 tích lớp (TN trước), cổng báo trùng/thiếu thì "Hủy thay đổi" và dừng, Bước 2 "Xác nhận đăng ký" ×2 rồi dừng ở reCAPTCHA; "tiếp tục" mới bấm "Xác nhận" (chỉ khi g-recaptcha-response có giá trị) và đọc "KQ đăng ký"; hủy lớp tương tự. Tìm phần tử theo chữ trong hướng dẫn của trường, chỉ phần tử đang hiện, không đúng một phần tử thì dừng. Lỗi tìm ra khi thử: tiêu đề ẩn làm tưởng đã vào trang; "khoá" ≠ "khóa"; so URL theo chuỗi làm tải lại trang và đóng hộp xác nhận (nay so theo tên miền); lớp TN có Mã_lớp_kèm là lớp chính bị tính trùng với chính nó. Trang QLĐT thật sau đăng nhập chưa được thử; test chạy trên trang mô phỏng `tests/fixtures/qldt_mock.html` bằng Chrome chạy ngầm. Đăng ký học phần vẫn chỉ là danh sách (hướng dẫn không mô tả). 969 test đạt.
- 16/11/2026 — Link mẫu đơn không tới được chatbot (người dùng hỏi "mẫu đơn phúc tra lấy ở đâu", bot trả lời "ngữ cảnh không chép địa chỉ link"). Hai chỗ làm mất link: (1) `fetch_ctsv_handbook.py`/`fetch_ctt_pages.py` bỏ `href` khi chuyển HTML sang `extracted.txt`; (2) `rebuild_input.py::clean_body` cố ý xóa mọi URL khỏi `input/`. Sửa: `scripts/_html_links.py` giữ link dạng "chữ (https://…)" (gộp các thẻ liền nhau cùng địa chỉ, giữ khoảng trắng, bỏ qua mailto/#); hai script có `--reextract` dựng lại `extracted.txt` từ `source.html` đã lưu (đã kiểm tra trước: không đổi gì thì ra đúng y 40/40 nguồn); `clean_body` giữ URL cho nguồn chính thức, ghi chú THAM_KHAO vẫn bỏ. Chạy lại importer của 21 nguồn (sửa phép so dòng trang biểu mẫu và hàm nối "Tại đây" của học bổng TĐN; ghi chú bảng Ban Đào tạo nay nói địa chỉ chép trong ngoặc). Chỉ thêm địa chỉ: so từng chữ, ngoài link chỉ khác ghi chú và tiêu đề lặp do bảng chia lại. `rebuild_input.py --publish`: 1428 file (trước 1418), trạng thái mục không đổi, 137 URL. Chỉ mục vector cập nhật 89 đoạn. Prompt trả lời: chép nguyên link mẫu đơn/cổng khi nguồn có. Chỉ mục GraphRAG (`output/`) vẫn dựng từ `input/` cũ (không có link) — dựng lại là việc tốn phí, chưa làm. 974 test đạt.
- 16/11/2026 — Server treo (câu hỏi chờ 5 phút, `/health` không trả lời): py-spy cho thấy worker cũ của `uvicorn --reload` kẹt khi thoát — `litellm` `AsyncHTTPHandler.__del__` import module lúc Python đóng (khóa import). litellm vào tiến trình app do thay đổi "GraphRAG chạy trong tiến trình" (b878be8). Đưa GraphRAG về CLI trong tiến trình con (giới hạn 45 s cứng, cô lập); test mới bảo đảm app không nạp graphrag/litellm. Cần dừng hẳn và chạy lại uvicorn (worker treo không tự thoát).
- 16/11/2026 — Nguồn dưới câu trả lời (người dùng: chiếm quá nhiều chỗ, tên file `kb_…md` không cho biết lấy ở đâu): trích dẫn có thêm `source_id/title/url/verified` lấy từ `data/source_registry.json` (`regulations/source_labels.py`), ví dụ "Quy chế đào tạo 2025 (QĐ 5445/QĐ-ĐHBK)" + link PDF gốc; ghi chú THAM_KHAO hiện "Ghi chú tổng hợp S014 · tham khảo · chưa đối chiếu văn bản gốc". Giao diện: một nút "Nguồn · N tài liệu" thu gọn, mở ra mỗi văn bản một dòng (tên có link ↗, tên miền, các Điều/mục dùng), văn bản chính thức trước; bỏ đoạn trích và nút tự hỏi lại theo tên file. Link trần trong câu trả lời bấm được, hiện gọn "host/…/file.doc", xuống dòng trên điện thoại. Link có dấu cách trong kho (Upload/Nguyen Quoc Dat/…) nay mã hóa %20 như bảng biểu mẫu; dựng lại `input/` (3 file đổi). Kiểm tra ảnh Playwright sáng/tối/điện thoại. 977 test đạt.
- 16/11/2026 — Link mẫu phúc tra (giảng viên) gãy ở "Nguyen Quoc Dat": kho giữ `%20` đúng, nhưng model tự giải mã thành dấu cách khi viết. Thêm `app/skillset/student_qa/links.py::restore_links`: bản giải mã của một link có trong ngữ cảnh được thay lại bằng đúng link gốc sau khi model trả lời (cả link tiếng Việt, cả dạng [chữ](url)).
- 16/11/2026 — Người dùng muốn câu hỏi "mẫu đơn lấy ở đâu" trả về trang chứa mẫu đơn, không phải link tải file. Mỗi đoạn ngữ cảnh ghi thêm `| Trang: <source_url>`; prompt: đưa link "Trang:" và nói mục/dòng trên trang, dạng [tên trang](link), không đưa link tải file; sau khi model trả lời, `links.page_links` thay link file (.doc/.docx/.pdf/.xls/SharePoint/Drive) có trong một đoạn nguồn bằng link trang của đoạn đó (giữ nguyên link cổng như qldt, PDF quy chế là chính trang nguồn, và file trong ghi chú THAM_KHAO không có trang). Ví dụ thật: DonPhucTraQuaEmail.doc → sổ tay CTSV mục 69 (Ban Đào tạo).
- 16/11/2026 — "bạn có đơn bảo lưu không": chỉ ra ghi chú THAM_KHAO (lặp chữ "bảo lưu", không có mẫu), bot nói chưa có đường dẫn. Văn bản chính thức gọi là "nghỉ học dài hạn (bảo lưu)" (bảng Ban Đào tạo dòng 23, "Tải tại đây"). Sửa: câu hỏi xin đơn/mẫu đơn/biểu mẫu/form (`search.wants_form`, không tính "đơn vị", "đơn giản") có thêm lượt tìm trong các đoạn nêu mẫu đơn kèm link, 2 đoạn tốt nhất đưa lên đầu ngữ cảnh và trích dẫn. Từ đồng nghĩa "bảo lưu" thêm "nghỉ học dài hạn": 72 câu có nhãn không giảm chỉ số nào, câu không dấu 81,9% → 83,3% trúng nguồn. Còn thấy: "Điều kiện bảo lưu là gì?" chỉ ra ghi chú tổng hợp, không ra QĐ 5445 Điều 16 — chưa sửa (đổi thứ hạng ghi chú/văn bản chính thức cần đo riêng).
- 16/11/2026 — "Điều kiện bảo lưu là gì?" trả lời chỉ từ ghi chú S011: BM25 có QĐ 5445 Điều 16 ở hạng 3 nhưng hybrid đầy 6 chỗ bằng ghi chú THAM_KHAO. Thử hạ điểm ghi chú toàn kho: ×0,85 làm trúng nguồn 81,9% → 55,6% (nhãn eval phần lớn trỏ vào ghi chú) và câu thử ra Điều 35 sau đại học — bỏ. Cách giữ: `search.with_official_passages` bảo đảm ≥2 đoạn văn bản chính thức trong 6 đoạn khi điểm BM25 của chúng ≥ 60% điểm cao nhất, thay vào ghi chú xếp cuối; prompt: có cả hai thì trả lời theo văn bản chính thức (nêu Điều, số văn bản), ghi chú chỉ bổ sung. 72 câu có nhãn qua đúng đường của app: có dấu 81,9/69,6 → 81,9/68,9 (trúng/độ phủ nguồn), không dấu 83,3/70,0 → 81,9/67,9; câu thử nay có Điều 16 và Điều 25.
- 16/11/2026 — Câu trả lời ghi "nguồn THAM_KHAO (S011)" (người dùng: sinh viên không biết đó là gì). Ngữ cảnh gửi model không còn mã nội bộ: ghi chú lưu trữ có tiêu đề "Tài liệu tổng hợp tham khảo (chưa đối chiếu với văn bản gốc của Trường)" thay tên file, "Nguồn: S011; THAM_KHAO." đổi thành câu đó; prompt cấm nhắc tên file/mã S0xx/THAM_KHAO và bảo khuyên xác nhận với đơn vị phụ trách khi phải dùng tài liệu tổng hợp. Sau khi model trả lời, `links.public_wording` vẫn thay các mã còn sót. Danh sách nguồn: các ghi chú gộp một dòng "Tài liệu tổng hợp tham khảo · chưa đối chiếu với văn bản gốc của Trường".
