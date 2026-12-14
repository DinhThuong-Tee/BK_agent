# Các điểm cần bạn quyết định

Những chỗ không chắc chắn, mâu thuẫn giữa các văn bản hoặc chữ không đọc được. Tôi không tự đoán. Ngày 14/11/2026 người dùng đã quyết định tất cả các mục 1–16 (xem dòng "ĐÃ QUYẾT"). Trước đó: mỗi mục ghi đang xử lý tạm thế nào và cần bạn quyết định điều gì.

## Nguồn và hiệu lực

1. **OneDrive của HUST có được tính là nguồn hợp lệ không?**
   - `hd-hoc-bong-kkht-2023` lấy từ `husteduvn-my.sharepoint.com`. Link nằm trực tiếp trên trang `ctsv.hust.edu.vn`.
   - Quy tắc đã chốt trước đây chỉ nói tới Google Drive.
   - Đang làm: đã nhập văn bản.
   - Cần quyết định: chấp nhận OneDrive như Google Drive, hay gỡ văn bản này ra.
   - **ĐÃ QUYẾT (14/11/2026): chấp nhận.** OneDrive/SharePoint của HUST (`husteduvn-my.sharepoint.com`), khi được link trực tiếp từ một trang `*.hust.edu.vn`, là nguồn hợp lệ như Google Drive. Giữ `hd-hoc-bong-kkht-2023`.
2. **Học bổng KKHT 2023 còn hiệu lực không?**
   - Văn bản ghi hiệu lực từ HK1 2023-2024. Không tìm thấy văn bản thay thế, nhưng cũng không xác nhận được hiệu lực cho năm học 2026-2027.
   - Đang làm: `validity: chua_xac_nhan_hieu_luc`.
   - **ĐÃ QUYẾT (14/11/2026):** coi là **hiện hành** (`validity: hien_hanh`) vì sổ tay CTSV vẫn dẫn.
3. **Các quy định năm 2021 có còn hiệu lực không?**
   - Gồm QĐ 1933/2021 (công nhận tín chỉ), QĐ 1791/2021 (thi trực tuyến) và QĐ 1515/2021 (dạy học trực tuyến).
   - Cả ba lấy Quy chế đào tạo 2018 (QĐ 66) làm căn cứ, mà quy chế này đã bị thay. Sổ tay CTSV vẫn dẫn cả ba.
   - Đang làm: `chua_xac_nhan_hieu_luc`.
   - **ĐÃ QUYẾT (14/11/2026):** coi cả ba là **hiện hành** (`validity: hien_hanh`).
4. **QĐ 4600/2023 (Quy chế đào tạo 2023) không được đưa vào chỉ mục.**
   - Lý do: QĐ 5445 thay thế nó cho mọi khóa. Khi đưa vào, nó đẩy quy chế hiện hành ra khỏi top-5 của câu kiểm tra `real-1`.
   - Bản đã đối chiếu nằm ở `data/corpus_review/qd4600-2023/`.
   - Cần quyết định: có muốn index để trả lời câu hỏi lịch sử không. Nếu có, chạy importer với `--index`.
   - **ĐÃ QUYẾT (14/11/2026):** để ngoài chỉ mục.

## Số và ngày văn bản

5. **Số QĐ 10370/QĐ-ĐHBK của Quy chế công tác sinh viên 2026.**
   - PDF để trống số quyết định.
   - Số này lấy từ căn cứ ban hành của ba văn bản ký số khác: khung kỷ luật, rèn luyện và học bổng Trần Đại Nghĩa 2026.
6. **Ngày ban hành QĐ 4600/2023 ghi không thống nhất.**
   - Văn bản ngoại ngữ K68 (2024) ghi "ngày 19 tháng 06 năm 2023".
   - Chính QĐ 4600 và QĐ 5445 đều ghi ngày 09/6/2023.
   - Đang làm: dùng 09/6/2023.
7. **Số và ngày viết tay trên bản scan.**
   - Đọc từ ảnh trang 1:
     - QĐ 5980 ngày 24/7/2023;
     - QĐ 6100 ngày 27/7/2023 (chữ số "27" viết tay, có thể là "21");
     - QĐ 7323 ngày 21/8/2023;
     - QĐ 5902 ngày 21/7/2023.
   - Số QĐ khớp với tên file PDF trên `ctt.hust.edu.vn` (QD5980DT2023, QD6100DT2023, QD7323DT2023). Ngày thì chỉ đọc được từ chữ viết tay.
8. **Văn bản không ghi số, lấy ngày theo chữ ký số.**
   - Các văn bản: miễn giảm học phí 2025, KKHT 2023, TDN 2026, lưu học sinh 2025.
   - PDF để trống số và ngày, nên `issued_on` lấy theo ngày chữ ký số cuối trên trang 1.
   - **ĐÃ QUYẾT (14/11/2026):** chấp nhận cách xử lý ở mục 5–8 như hiện nay.

## Đánh giá (eval)

9. **Đáp án mẫu `kl001` và `kl002` trong `evals/regulations/real.jsonl` đã được viết lại** theo Quy chế công tác sinh viên 2026 (Điều 30, 31, 34). Bạn nên đọc lại hai đáp án này.
   - **ĐÃ QUYẾT (14/11/2026):** người dùng đã đọc và đồng ý.

## Bảng ECTS (QĐ 7323/2023)

10. **Các điểm lạ ngay trong bản gốc của bảng quy đổi ECTS (mục 2.2).** Tôi giữ nguyên, không tự sửa:
    - Cùng 85 giờ nhưng dòng 1(1-1-0-4) ghi "2.83 ECTS" (dấu chấm), còn dòng 2(2-0-0-4) ghi "2,84 ECTS".
    - Theo công thức 1 ECTS = 30 giờ thì 85/30 ≈ 2,83.
    - Dòng 8(0-0-16-16) ghi "440", không có chữ "giờ".
    - Cần quyết định: có ghi chú cảnh báo cho người dùng không, hay giữ nguyên như bản gốc.
    - **ĐÃ QUYẾT (14/11/2026):** giữ nguyên số và thêm dòng "Ghi chú biên tập" ngay dưới bảng (importer `import_qd7323-2023.py`).

## Quy định ngoại ngữ K68 (2024)

11. **Số liệu lạ trong Phụ lục 2 (Bảng quy đổi chứng chỉ tiếng Anh), cột TOEIC 4 kỹ năng – Đọc.** Ảnh trang 6 ghi đúng như sau, tôi giữ nguyên:
    - Bậc 3.3: "295÷215";
    - Bậc 3.4: "220÷340".
    - Hai khoảng này không tăng dần như các dòng khác, có thể bản gốc gõ nhầm (ví dụ 295÷315 và 320÷340).
    - Cần quyết định: giữ nguyên hay chờ văn bản đính chính. Chatbot không được tự sửa các con số này.
    - **ĐÃ QUYẾT (14/11/2026):** giữ nguyên số và thêm dòng "Ghi chú biên tập" dưới bảng (importer `import_hd-ngoaingu-k68-2024.py`).

## Quy định ngoại ngữ K65 (QĐ 119/2021)

12. **Phụ lục 1–9 của quy định K65 (trang 5–22, bảng scan) chưa được chép.**
    - Đã nhập: Quyết định và Điều 1–7.
    - Lý do chưa chép phụ lục: phải chép tay khoảng 18 trang bảng từ ảnh, trong khi quy định này chỉ áp dụng cho K65–K67. Phần lớn các khóa này đã ra trường; chỉ còn một số sinh viên K67 học chậm tiến độ.
    - Cần quyết định: có cần chép đầy đủ phụ lục không.
    - **ĐÃ QUYẾT (14/11/2026): chép đầy đủ.** Đã chép tay 25 bảng của Phụ lục 1–9 từ ảnh trang 5–22 và đưa vào `input/` (xem `data/corpus_sources/qd119-2021/verify.md`).
13. **Bảng K65 làm một câu kiểm tra K70 rơi khỏi top-5 (`gap-foreign-appendix-i-k70`).**
    - Câu hỏi: "Theo Phụ lục I QĐ 10728, ngoại ngữ chính của chương trình Công nghệ thông tin Việt-Nhật từ K70 là gì?"
    - Trước khi thêm K65, đáp án đúng (QĐ 10728 Phụ lục I) đã chỉ đứng hạng 5, sau 4 đoạn bảng tiếng Nhật của K68. Bảng 9.4 K65 ("… Công nghệ thông tin Việt Nhật từ K65") có tiêu đề trùng cụm từ với câu hỏi nên được cộng điểm tiêu đề của BM25 và đẩy đáp án xuống hạng 8.
    - Dữ liệu đúng; đây là giới hạn xếp hạng của LinearRAG (không lọc theo khóa / hiệu lực `khoa_cu`). Tôi không sửa dữ liệu hay câu hỏi để "qua" bài kiểm tra.
    - Cần quyết định: (a) giữ K65 trong `input/` và chấp nhận câu này trượt; (b) thêm lọc/giảm điểm theo khóa hoặc `validity: khoa_cu` trong retriever (là sửa code, ngoài phạm vi dữ liệu); hoặc (c) chuyển phụ lục K65 sang `data/corpus_review/` (không index) như QĐ 4600.
    - **ĐÃ QUYẾT (14/11/2026): (c).** Importer ghi Phụ lục 1–9 vào `data/corpus_review/qd119-2021/` (không index; chạy importer với `--index` để đưa lại). Bỏ các câu kiểm tra `nn65-2`…`nn65-5`.
    - **ĐỔI (26/11/2026, chủ dự án yêu cầu bổ sung phụ lục): (b).** Retriever bỏ các đoạn "khóa cũ" khỏi kết quả (BM25 và vector) khi câu hỏi không nêu K65–K67, và không tính các bảng phụ lục khóa cũ vào thống kê BM25 (`regulations/retrieval.py`, `misses_old_cohort`). Phụ lục 1–9 trở lại `input/` (importer mặc định index; `--review` để giữ ở ngoài). Câu `gap-foreign-appendix-i-k70` hạng 1; truy hồi `real.jsonl` không đổi (lai 0,833/0,806; BM25 thuần 0,778/0,764 như trước khi thêm phụ lục).

## Các trang hướng dẫn cũ trên ctt.hust.edu.vn (requirement P1)

14. **Các trang CTT cho 6 requirement P1 không ghi ngày và có dấu hiệu đã cũ — chưa nhập.**
    - Trang đã tải và đọc ngày 14/11/2026 (chưa lưu vào `data/corpus_sources/`):
      - bài viết 38038 "Một số lưu ý khi sinh viên đăng ký ĐATN": một ảnh infographic. Dùng tên "Viện …" (cơ cấu trước 2022), mã ĐA nghiên cứu cử nhân 8(0-0-16-32), cổng `ctt-daotao.hust.edu.vn`.
      - bài viết 3179 "Hướng dẫn kiểm tra điều kiện tốt nghiệp": các bước trên `ctt-daotao.hust.edu.vn` (hệ thống cũ).
      - bài viết 44 "Quy trình đính chính, sửa sai điểm thi": quy trình cho giảng viên/Phòng ĐTĐH, kèm 2 mẫu `.docx`.
      - bài viết 43 "cấp bản sao bằng" và 35517/35518 "giấy chứng nhận thay bằng bị mất": nộp tại "nhà C1 phòng 202A – Bàn số 7", nhận sau 3 ngày; dùng CMND.
      - bài viết 42 và 35517/35518 "nhận bằng cho sinh viên khóa cũ": **mâu thuẫn** — bài 42 ghi "khóa 45 đến khóa 50 phải trình chứng chỉ GDTC và GDQP", bài 35517/35518 ghi "khóa 45 trở về trước phải trình chứng chỉ quân sự, thể dục".
      - bài viết 96, 77, 95: danh sách link biểu mẫu `.doc/.docx` (một link SharePoint).
    - Không trang nào có ngày đăng; quy tắc `source_id` cần năm. Tôi không đoán năm, không đoán hiệu lực.
    - Cần quyết định: (a) bỏ qua, chờ trang/hướng dẫn mới hơn (ví dụ trên sổ tay `sv-ctt.hust.edu.vn`); (b) nhập với `validity: chua_xac_nhan_hieu_luc` và năm = năm truy cập (2026) ghi rõ trong `verify.md`; hoặc (c) chỉ nhập những trang không mâu thuẫn (3179, 44, 96/77/95).
    - **ĐÃ QUYẾT (14/11/2026): (b).** Nhập cả 10 trang với `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`, năm 2026 trong `source_id` = năm truy cập; mỗi mục có dòng "Ghi chú biên tập" nêu trang không ghi ngày.
    - Đã nhập được phần có ngày rõ: `tb-danh-gia-gdqp-2023` (bài viết 41370 — GDQP-AN đánh giá ĐẠT từ D+, từ HK1 2023-2024).

15. **Hai trang CTT về nhận bằng tốt nghiệp mâu thuẫn nhau (đã nhập cả hai, giữ nguyên).**
    - `hd-nhan-bang-tn-bv42-2026` (bài viết 42): "Đối với sinh viên từ khóa 45 đến khóa 50 phải trình chứng chỉ giáo dục thể chất và giáo dục quốc phòng."
    - `hd-nhan-bang-mat-bang-bv35517-2026` / `-bv35518-2026`: "Đối với sinh viên từ khoá 45 trở về trước phải trình chứng chỉ quân sự, thể dục."
    - Không trang nào ghi ngày nên không biết trang nào mới hơn. Bài 35517 và 35518 gần trùng nhau (35518 có thêm CCCD và "Giấy thanh toán ra trường").
    - Cần quyết định: giữ cả hai như hiện nay, hay hỏi Ban Đào tạo để biết quy định đang áp dụng rồi đánh dấu trang cũ.
    - **ĐÃ QUYẾT (14/11/2026):** giữ cả ba trang trong chỉ mục.

16. **Trang biểu mẫu ĐATN (bài viết 95) làm câu `nn68-1` rơi khỏi top-5.**
    - Câu hỏi: "Sinh viên chương trình chuẩn khóa K68 cần trình độ tiếng Anh nào để được xét nhận đồ án tốt nghiệp?" Đáp án đúng (K68 Phụ lục 3 Bảng 3.2) trước đó chỉ đứng hạng 5; nay hạng 6.
    - Trang `hd-bieu-mau-datn-tn-bv95-2026` có tên "Biểu mẫu về xét nhận Đồ án (Khóa luận) tốt nghiệp…" nên được BM25 cộng điểm tiêu đề. Đã bỏ dòng tên trang viết hoa bị lặp và không thêm cụm từ vào tiêu đề mục; vẫn trượt. Không sửa thêm dữ liệu để "qua" bài kiểm tra.
    - Cần quyết định (giống mục 13): (a) chấp nhận; (b) sửa retriever (ví dụ giảm điểm mục chỉ chứa danh sách link biểu mẫu) — sửa code; (c) để trang biểu mẫu ở `data/corpus_review/`.
    - Cập nhật 14/11/2026: sau khi nhập thêm bài viết 38038 (nhiều đoạn chứa "đồ án", làm IDF của các từ này giảm), `nn68-1` đạt lại ở hạng 4. Kết quả này phụ thuộc vào toàn bộ kho nên còn mong manh; vẫn nên quyết định hướng xử lý.
    - **ĐÃ QUYẾT (14/11/2026):** chấp nhận hiện trạng; nếu sau này trượt thì xử lý ở retriever (việc code, làm riêng).

## Sổ tay CTSV (đợt nhập 14/11/2026)

17. **Bài KTX ghi chỗ ở cho "sinh viên khóa 70" trong năm học 2026-2027.**
    - `hd-ktx-nha-tro-2026` (sổ tay CTSV, DocumentID 48, tạo 09/8/2026): "Năm học 2026-2027, Nhà trường dành khoảng 1.000 chỗ ở trong KTX cho sinh viên khóa 70 …". Tân sinh viên năm học này là K71.
    - Đang làm: giữ nguyên câu, thêm ghi chú biên tập. Cần quyết định: giữ nguyên hay chờ Ban CTSV cập nhật bài.
18. **Hai bài sổ tay ghi hai địa chỉ khác nhau cho Trung tâm Dịch vụ và hỗ trợ Bách khoa (thẻ gửi xe).**
    - `hd-the-gui-xe-xe-buyt-2026` (tạo 09/9/2026): "Phòng 102 nhà D3-5, ĐT: 024.3623.0523".
    - `hd-gui-xe-the-sv-2025` (tạo 15/9/2025): văn phòng Trung tâm "P101-B9 KTX".
    - Đang làm: giữ cả hai, có ghi chú. Cần quyết định: có muốn chuyển bài 2025 ra `data/corpus_review/` không.
19. **Câu kiểm tra sinh tự động `q-22_di_chuyen-2` trượt sau khi nhập nguồn xe buýt chính thức.**
    - Câu hỏi: "Trong Vé xe buýt và gửi xe, mục 3. Tìm thực tập và việc làm quy định điều gì?" — mẫu câu ghép tên topic 22 với một mục về việc làm của ghi chú tham khảo cũ S009.
    - Sau khi nhập `hd-the-gui-xe-xe-buyt-2026`, các đoạn chính thức về xe buýt khớp phần "Vé xe buýt và gửi xe" nên đứng trên; mục S009 ra khỏi top-5.
    - Dữ liệu đúng; câu hỏi tự nó ghép lệch chủ đề. Không sửa để qua.
    - Cần quyết định: (a) viết lại câu theo đúng nội dung mục S009 (bỏ tiền tố tên topic); (b) bỏ câu; (c) giữ và chấp nhận trượt.
    - **ĐÃ QUYẾT (14/11/2026): (a).** Câu mới: "Khi gặp một tin tuyển dụng thực tập, việc làm, sinh viên cần kiểm tra những gì và không được cung cấp thông tin gì?" — S009 mục 3 đứng hạng 1.
20. **Trang CTT cũ (không ghi ngày) về nhận bằng lấn thông tin mới của Ban Đào tạo (`sv-bdt-3` trượt).**
    - Câu hỏi: "Người nhà có thể nhận bằng tốt nghiệp thay không, cần giấy gì?" Đáp án mới: bảng thủ tục Ban Đào tạo (sổ tay CTSV, cập nhật 17/10/2026) dòng 35 và bài trả hồ sơ (30/9/2026): người khác nhận thay cần giấy ủy quyền có xác nhận của phường/xã (chính quyền địa phương).
    - Top-5 hiện là các trang CTT không ghi ngày (bài viết 42, 35517, 35518, 43 — nhập theo quyết định mục 14), các trang này không nói gì về ủy quyền; đáp án mới đứng hạng 7.
    - Đề xuất: vì đã có nguồn 2026 cho nhận bằng (dòng 35), bản sao văn bằng (dòng 38), đính chính/phúc tra điểm (dòng 9–11), chuyển 4 trang 42, 35517, 35518, 43 sang `data/corpus_review/` (hoặc đánh dấu `superseded`). Cần bạn quyết định vì mục 14–15 đã chọn giữ cả ba trang nhận bằng.
    - **ĐÃ QUYẾT (14/11/2026): chuyển.** 4 trang ở `data/corpus_review/`; requirement degree-copy, degree-collection, inventory-042/063/081/082 trỏ sang hd-thu-tuc-ban-dao-tao-2026; bỏ câu kiểm tra `ctt-bang-3` (giấy chứng nhận thay bằng bị mất không còn nguồn trong chỉ mục).
    - Sau khi chuyển: `sv-bdt-3` đạt (hd-tra-ho-so-ra-truong-2026 hạng 1). Bỏ thêm `ctt-bang-2` (lịch phát bằng cho khóa cũ chỉ có ở trang cũ). `ctt-bang-1` (bản sao bằng) trượt: đáp án ở dòng 38 bảng Ban Đào tạo nhưng đoạn bảng chứa nhiều thủ tục khác nên BM25 xếp thấp — giới hạn truy hồi với bảng dài, dữ liệu không sửa.

## Trang CTT inventory cũ (kiểm tra 14/11/2026)

21. **Năm trang CTT có nội dung nhưng là văn bản/hướng dẫn cũ, chưa nhập.**
    - `inventory-031` (bài viết 38055): hướng dẫn cài SEB để thi trắc nghiệm online, dẫn nhóm Yammer `hustexam2021`, ảnh trên cla.hust.edu.vn/xmedia/2021/08, file cấu hình trên SharePoint cá nhân.
    - `inventory-051` (bài viết 35495) và `inventory-068` (bài viết 3191 → PDF `QDTA-CTDB.pdf`): chuẩn ngoại ngữ đầu ra cho ĐTTN, KSCLC PFIEV, Tiên tiến, CNTT Việt-Nhật, ICT "căn cứ theo Quyết định số 38/QĐ-ĐHBK-ĐTĐH ngày 06 tháng 3 năm 2017". Kho đã có chuẩn ngoại ngữ K65 (QĐ 119/2021), K68, K71.
    - `inventory-072` (bài viết 1141 → PDF `QD _QuiDinhDaoTaoThS-KS-CLC_2016.pdf`): xét tuyển thạc sĩ cho SV tốt nghiệp Kỹ sư chất lượng cao, 2016.
    - `inventory-083` (bài viết 41 → PDF `QD_dao_tao_lien_thong_2012.pdf`): đào tạo liên thông chính quy 2012.
    - Tôi chưa xác minh văn bản nào đã bị thay thế chính thức, nên không tự đánh dấu.
    - Cần quyết định: (a) đánh dấu `not_applicable` (văn bản cũ, không còn khóa áp dụng hoặc đã có quy định mới); (b) nhập vào `data/corpus_review/` (không index) để lưu đối chiếu; (c) nhập vào chỉ mục với `validity: khoa_cu`.
    - **ĐÃ QUYẾT (14/11/2026): (a).** inventory-031/051/068/072/083 → `not_applicable`.

## Sổ tay CTSV (đợt 3, 14/11/2026)

22. **Bài "Hướng dẫn sử dụng Cổng thông tin sinh viên" (sổ tay mục 58, tạo 09/8/2026) giải thích kết quả học tập khác Quy chế đào tạo 2025.**
    - Bảng xếp loại học lực (ảnh trong bài): <1,0 Kém; 1,0-1,49 Yếu; 1,5-1,99 TB yếu; 2,0-2,49 Trung bình; 2,5-3,19 Khá; 3,2-3,59 Giỏi; 3,6-4,0 Xuất sắc. QĐ 5445/2025: < 1,0 Kém; 1,0-1,99 Yếu; 2,0-2,49 Trung bình; 2,5-3,19 Khá; 3,2-3,59 Giỏi; 3,6-4,0 Xuất sắc.
    - Bài: "Sinh viên bị cảnh báo Mức 3 sẽ không được tiếp tục học tập tại trường." QĐ 5445: buộc thôi học khi "bị cảnh báo học tập mức 3 lần thứ hai liên tiếp".
    - Đang làm: chỉ nhập hai phần đăng nhập (sinh viên, phụ huynh); phần "4) Màn hình sau khi đăng nhập xong" không nhập.
    - Cần quyết định: (a) giữ như hiện tại; (b) nhập cả phần đó với ghi chú biên tập nêu khác biệt; (c) nhập phần đó vào `data/corpus_review/`.
    - **ĐÃ QUYẾT (14/11/2026): (b).** Phần 4 nhập thành mục thứ ba, bảng xếp loại chép tay từ ảnh, ghi chú biên tập nêu khác biệt và nói rõ trả lời theo QĐ 5445.

## Đợt "làm nốt" 14/11/2026 — các điểm cần chọn

23. **`nn68-1` lại trượt (hạng 6) sau khi nhập 110 mục đề cương FAMI.**
    - Câu: "Sinh viên chương trình chuẩn khóa K68 cần trình độ tiếng Anh nào để được xét nhận đồ án tốt nghiệp?" Đáp án (K68 Phụ lục 3 Bảng 3.2) không đổi; top-5 hiện là trang biểu mẫu ĐATN (bài viết 95), QĐ 5445 Điều 22, K68 Phụ lục 2 Bảng 1, ghi chú tham khảo ĐATN, K68 Phụ lục 4 Bảng 4.2. Nguyên nhân: IDF toàn kho thay đổi khi thêm nhiều văn bản.
    - Mục 16 đã quyết: "nếu sau này trượt thì xử lý ở retriever (việc code, làm riêng)". Không sửa dữ liệu.
    - Cần chọn: (a) làm việc code ở retriever (ví dụ ưu tiên mục có khóa/bảng khớp câu hỏi, hoặc giảm điểm mục chỉ là danh sách link); (b) chấp nhận trượt; (c) đưa trang biểu mẫu bài viết 95 ra `data/corpus_review/`.
    - **ĐÃ QUYẾT (14/11/2026): (a).** `app/tools/regulations/retrieval.py`: khi câu hỏi nêu khóa (Kxx), đoạn không nhắc khóa đó chỉ nhận một nửa điểm cộng tiêu đề (BM25 giữ nguyên). So offline trên 198 câu (gate + golden + holdout, limit 5): hit@5 194 → 194, hit@1 158 → 159; `nn68-1` hạng 2, `nn68-3` hạng 1; `q-08_tai_nang_k71-2` (câu sinh tự động trỏ ghi chú S005) bị văn bản chính thức K71 đẩy xuống → bổ sung đáp án chấp nhận tb-/hd-xet-tuyen-tai-nang-k71-2026 "Danh mục chương trình". Các phương án khác đã thử và bỏ: nhân điểm tiêu đề theo độ phủ (hit@5 191), chặn 0,5×BM25 (189), ngưỡng độ phủ 0,6 (193), căn độ phủ (192), giảm cho trang danh sách link (không đổi). Test mới `tests/test_retrieval_cohort.py`.
24. **Học phần SoICT (`topic-30`, `course-30`): chưa nhập — cần chọn phạm vi.**
    - SoICT không đăng đề cương từng học phần như FAMI. Nguồn có trên soict.hust.edu.vn: các quyển CTĐT theo ngành có "Danh mục học phần" và "Mô tả tóm tắt học phần" (ví dụ `CTDT-CN.KHMT-K70-V2025.03.28.pdf`, 66 trang, nhưng trang bìa ghi "Chương trình giáo dục đại học 2017"; `CTDT-CNKT-TaiNang-2025.03.30.pdf`; `Quyen_CTDT_CNTT_VietPhap-v9-20251230_UPDATE-LOG_k70-1.pdf`; khung 2019 KHMT/KTMT), và QĐ cập nhật CTĐT cử nhân Trường CNTT&TT K68–K69 (12 trang, áp dụng từ HK2 2024-2025, có 73 mã IT).
    - Không rõ: khóa áp dụng của từng quyển; quyển nào hiện hành cho K69–K71.
    - Cần chọn: (a) chỉ nhập QĐ cập nhật K68–K69 (rõ hiệu lực); (b) nhập danh mục học phần + mô tả tóm tắt của các quyển CTĐT, ghi `chua_xac_nhan_hieu_luc` và ghi rõ chữ trên bìa; (c) chỉ ngành KHMT/KTMT; (d) chờ nguồn rõ hơn.
    - **ĐÃ QUYẾT (14/11/2026): (b).** `hd-ctdt-hoc-phan-soict-2026`: 7 quyển CTĐT (KHMT, KTMT, An toàn KGS, Tài năng KHMT, Việt-Pháp, Global ICT, HEDSPI) + tổng quan DS-AI; chỉ học phần mã IT: 21 mục danh mục (mã, tên, khối lượng, kỳ học chuẩn) và 213 mục mô tả (gộp mô tả giống hệt nhau, mỗi mục có dòng kỳ học chuẩn theo danh mục của cùng quyển). `chua_xac_nhan_hieu_luc`.
25. **Đề cương FAMI (`hd-de-cuong-hoc-phan-fami-2025`, đã nhập 55 đề cương).**
    - MI2020E: bản gốc ghi "Credits – 3.25 ECTS", **không ghi số tín chỉ** (đã xem ảnh) → giữ nguyên + ghi chú.
    - Link "MI2020_Xacsuatthongke_KSTN" trên trang FAMI trả 404 → không có đề cương này.
    - Đặt `chua_xac_nhan_hieu_luc` vì tên file ghi "năm học 2025 - 2026"/"2025.1" (một số bản 2024) trong khi đang là năm học 2026-2027.
    - Không nhập danh sách chương (trích tự động thiếu ở một số file), CLO, kế hoạch tuần.
    - Cần chọn: (a) giữ như hiện tại; (b) coi là hiện hành (`hien_hanh`); (c) bổ sung nội dung chương (cần chép/soát từng file).
    - **ĐÃ QUYẾT (14/11/2026): (c).** Thêm tên chương cho cả 55 đề cương (assert số chương khớp lớp chữ; 3 tên chép từ ảnh). Hiệu lực vẫn `chua_xac_nhan_hieu_luc`.
26. **Ghi chú tham khảo cũ chưa có văn bản chính thức (8 mục `review-*`).**
    - review-04 (phần giới thiệu danh bạ S008), review-07/08 (cách tìm giảng viên, gợi ý email), review-14 (ĐATN bằng tiếng Anh/LaTeX theo chương trình; trang SoICT "Template và quy cách quyển đồ án tốt nghiệp" chỉ có link mẫu), review-19/21 (văn bản NĐ 179/2026 và danh sách chương trình — không có trên *.hust.edu.vn; đã có mức học bổng tài năng và tên học bổng NĐ 179), review-27 (hoàn 50% học phí khi rút học phần trong 7 tuần đầu — không thấy trong QĐ 5445, QĐ 12006, sổ tay mục 69, 126), review-33 (Phòng 102 thư viện — sổ tay mục 64 và trang thư viện không nhắc P.102).
    - Các phần này đang bị giữ ngoài chỉ mục (status review trong `rebuild_input.exclusion`).
    - Cần chọn cho từng mục hoặc cả nhóm: (a) đánh dấu `not_applicable` (bỏ hẳn); (b) để `todo` chờ nguồn; (c) bạn cung cấp nguồn chính thức.
    - **ĐÃ QUYẾT (14/11/2026): (a)** cả nhóm → `not_applicable`; các mục ghi chú cũ vẫn bị loại khỏi chỉ mục qua `exclusion()`.
27. **`inventory-101` Quy định tổ chức đội tuyển Olympic môn học**: link SharePoint trên sổ tay mục 68 trả "cannot access" (không công khai). Cần chọn: (a) `not_applicable` (không truy cập được); (b) để `todo`; (c) bạn tải file và đặt vào `data/corpus_sources/`.
    - **ĐÃ QUYẾT (14/11/2026): (a)** → `not_applicable`.

28. **`kh27-3` (lịch thu học phí học kỳ 2026.2) trượt sau khi nhập học phần SoICT.**
    - Đáp án (khung kế hoạch năm học, bảng thu học phí) đứng hạng 6, đồng điểm với hạng 5 (bảng thủ tục Ban Đào tạo); top-4 là thông báo học phí kỳ 2026.1 và ghi chú tham khảo học phí. Nguyên nhân: IDF của "kỳ", "học" giảm khi thêm ~260 đoạn SoICT. Dữ liệu đúng; không sửa tiêu đề để qua bài kiểm tra.
    - Cần chọn: (a) chấp nhận (giới hạn xếp hạng, như `ctt-bang-1`); (b) việc code ở retriever: ưu tiên đoạn có cùng mã học kỳ với câu hỏi ("2026.2") — tương tự quy tắc khóa ở mục 23; (c) chuyển ghi chú tham khảo học phí (S042) ra khỏi chỉ mục nếu đã có văn bản chính thức thay thế.
    - **ĐÃ QUYẾT (15/11/2026): (b).** `retrieval.py`: mã học kỳ trong câu hỏi ("2026.2", "20262"; không nhận số phiên bản "2023.1.0") — đoạn không nhắc mã đó chỉ nhận nửa điểm cộng tiêu đề, như quy tắc khóa. So offline 273 câu (gate + golden + holdout + real, limit 5): chỉ `kh27-3` đổi (trượt → hạng 4), không câu nào kém đi. Test trong `tests/test_retrieval_cohort.py`.

29. **`ctt-bang-1` (bản sao bằng) — câu hỏi hỏi điều nguồn chính thức không có.**
    - Câu cũ hỏi "cần những giấy tờ gì và bao lâu thì nhận được"; bảng Ban Đào tạo dòng 38 chỉ có nơi nộp/email/mẫu đơn; giấy tờ và thời gian chỉ có ở trang CTT cũ bài viết 43 (đã ra khỏi chỉ mục, mục 20).
    - **ĐÃ QUYẾT (15/11/2026, "làm đi"):** (1) nhập mẫu đơn dòng 38 dẫn tới (`hd-mau-don-ban-sao-van-bang-2026`: giấy tờ nộp kèm, người được yêu cầu/nhận thay; không có thời gian xử lý); (2) tiêu đề các đoạn bảng Ban Đào tạo ghi nhãn viết tắt của nguồn ("[Bản sao văn bằng]"…) — dòng 38 từ hạng 34 lên hạng 4 với câu hỏi nơi nộp; (3) viết lại câu thành "cần nộp kèm những giấy tờ gì và nộp đơn ở đâu" (chấp nhận mẫu đơn hoặc dòng 38), thêm `ctt-bang-4` (nơi nộp, email).
    - Còn mở: thời gian xử lý cấp bản sao — chưa có văn bản chính thức nào nêu.
