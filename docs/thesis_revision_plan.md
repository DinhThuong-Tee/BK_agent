# Kế hoạch chỉnh sửa báo cáo đồ án tốt nghiệp

Lập ngày 2026-12-21, dựa trên bản góp ý và đối chiếu với `report_latex/` cùng dữ liệu trong `evals/`.

**Trạng thái (2026-12-22): giai đoạn A và B1 đã xong, số liệu B1 đã vào báo cáo, chờ chủ dự án đọc lại; phiếu chấm B2 đã có, chờ hai người chấm; B3 đã chạy xong và đã vào báo cáo; B4, B5 chưa làm.** Bản trước khi sửa nằm ở
`T:\BK-Agent_report_backup_20261221`. Số mục và số bảng nêu dưới đây là của bản cũ.

Chưa biết ngày nộp nên kế hoạch xếp theo mức bắt buộc: giai đoạn A đủ để nộp, B và C làm được đến đâu
thì cập nhật báo cáo đến đó.

## 1. Kết quả kiểm tra góp ý

### Góp ý không đúng, không cần sửa

- **Lỗi ký tự ở [7] và [18]**: trang [18] in ra đúng «Järvelin», «Kekäläinen»; tệp `.bib` ghi đúng cả «Büttcher».
  Lỗi chỉ xuất hiện khi trích chữ từ PDF. Có thể cải thiện việc sao chép chữ, nhưng không bắt buộc.
- **Từ dính liền** («queryfocused», «retrievalaugmented», «conductscore»): đây là dấu gạch nối nằm đúng cuối dòng,
  công cụ trích chữ nối hai dòng lại. Mã nguồn đều có dấu gạch.

### Góp ý đúng, cần nói rõ thêm

- **«khoảng 9%» ở mục 1.2**: số hiện tại là 1,1% (GPT) và 6,7% (Opus). Vế sau, «từ chối hơn một nửa», vẫn đúng (58–60%).
- **GraphRAG chưa đo trong app**: truy vấn đã chạy lại được từ 2026-12-19 (vector `text-embedding-3-small`), nên có
  thể đo ngay trên chỉ mục cũ mà chưa phải dựng lại chỉ mục. Báo cáo đo 82 câu bật/tắt GraphRAG hồi tháng 11 dùng code
  và nhãn cũ, không đưa vào báo cáo làm bằng chứng.
- **Nhóm câu tổng hợp quá nhỏ**: trong 82 câu `real`, lần đo 2026-11-27 chỉ có 14 câu đi đường `hybrid`. Bộ
  `graph_questions.jsonl` có 16 câu nhưng chỉ có danh sách ý cần có, chưa có đáp án mẫu.

### Lỗi góp ý chưa nêu

- **E5 cắt mất phần cuối của 828/2657 mục (31%)**: mô hình chỉ nhận 512 token, mục dài nhất 711 token. Đây là một
  nguyên nhân có thể của kết quả vector thấp; phải đo mới kết luận được.
- **BM25 có lợi thế trên bộ `vague`**: `vector` chạy không có luật miền, còn `vague` không phải bộ giữ riêng. Trên
  `vague_holdout`, khoảng cách hẹp hơn nhiều (0,458 so với 0,708, thay vì 0,203 so với 0,841). Nên nêu trong nhận xét.
- **Đoạn mở đầu Chương 4** nói các câu trả lời sinh ngày 02/12, trong khi bảng chính dùng app lần 2, sinh ngày 20/12.
- **Mục 6.2** có câu bị dính: «mới chạy một lần kiểm định giám khảo dựa trên 30 lượt».
- **`report_latex/` bị `.gitignore` bỏ qua**, nên hiện không có lịch sử để quay lại khi sửa hỏng.

## 2. Giai đoạn A: sửa văn bản, đủ để nộp

Không cần số liệu mới và không tốn phí. Trước khi sửa, chép `report_latex/` sang một thư mục sao lưu ngoài repo.

### A1. Lỗi hiển nhiên

| Việc | Tệp | Cách sửa |
|---|---|---|
| 4 ảnh còn thiếu | `Hinhve/` | Chụp `anh_chat_tra_loi.png`, `anh_the_duyet.png`, `anh_cai_dat_mo_hinh.png`, `anh_cua_so_desktop.png`; dùng dữ liệu giả, che khóa API, email, MSSV |
| Số No-RAG | `1_Gioi_thieu.tex:18` | «chỉ trả lời đúng đủ 1–7% câu hỏi, tùy giám khảo» |
| Lệnh mất dấu cách | `Phu_luc_A.tex:35-44` | Đổi `\path` thành một khối `lstlisting` |
| `--method` thành gạch dài | `4_Ket_qua_thuc_nghiem.tex:182` | `-{}-method` |
| «cổng cổng quản lý đào tạo» | `1_Gioi_thieu.tex` mục 1.1 | Bỏ chữ «cổng» trước `\gls{QLDT}`; rà các chỗ dùng khác |
| Câu dính, ngày sinh câu trả lời | `6_Ket_luan.tex`, đầu Chương 4 | Viết lại |
| Từ viết tắt còn thiếu | `Tu_viet_tat.tex` | Thêm OCR, JSON, YAML, PDF, CPU, TCHP, P50/P95 |

### A2. Tóm tắt và Abstract

Mỗi phần gọn trong một trang, Tóm tắt gồm cả chữ ký. Giữ 4 kết quả: hit@6 của truy hồi lai so với BM25 (kèm «chưa có ý
nghĩa thống kê»); đúng đủ của app theo hai giám khảo; No-RAG; tác tử so với chuỗi cũ kèm chi phí 2,8 lần token. Bỏ
kappa, số chủ đề, số mã nguồn và phần liệt kê luật.

### A3. Hạ các khẳng định chưa có bằng chứng

- **Mục 5.3**: bỏ câu «giữ được lợi thế của GraphRAG…». Thay bằng: GraphRAG bổ sung là lựa chọn thiết kế để giữ khả
  năng trích dẫn; ảnh hưởng tới chất lượng câu trả lời chưa được đo.
- **Mục 6.1, 6.2 và 4.9**: ghi rõ cấu hình được đo là app tắt GraphRAG; luật chọn `linear`/`hybrid` chưa được đánh giá.
- **«Chấm tay»**: gọi đúng là «bản nháp do Claude chấm, tác giả duyệt lại» ở mọi chỗ, kể cả Hình 4.1, mục 1.5 và 5.5.
- **Đa tác vụ**: phần mở đầu nói rõ mới đo bước chọn kỹ năng, chưa đo nhiệm vụ hoàn thành.

### A4. Cắt và sắp xếp lại

- **Mục 4.3.5 (đủ từ khóa)**: bỏ hẳn, cùng câu nhắc «đồ án hỏi đáp pháp luật khác».
- **Bảng 4.11 (định tuyến 100%)**: thay bằng 1–2 câu, chuyển sang mục 4.8 vì đây là kiểm thử hồi quy.
- **Các đoạn rào đón ở 4.3–4.4**: gom về mục 4.9. Giữ lại tại chỗ những điều làm đổi cách đọc bảng: app tắt GraphRAG,
  chỉ mục cũ hơn corpus, Opus lần 2 không mù (chú thích dưới bảng).
- **Chương 5**: mỗi mục còn «khó khăn → giải pháp → kết quả đo được», bỏ phần tả lại kiến trúc. Giải pháp chưa có số
  thì ghi là chưa đo.
- **Chi tiết mã nguồn**: chuyển đường dẫn, tên script và biến cấu hình ở Chương 3–4 xuống Phụ lục A.

### A5. Phần bổ sung viết được ngay

- **Phân tích yêu cầu** (đầu Chương 3): yêu cầu chức năng và phi chức năng, đặc tả 3 use case (hỏi quy chế, thêm lịch,
  đăng ký lớp). Hỏi thầy hướng dẫn hoặc xem mẫu của khoa trước để chọn độ dài.
- **Hai sơ đồ tuần tự**: duyệt bản nháp lịch; đăng ký lớp.
- **Lưu trữ**: một bảng gồm bản nháp, biên nhận, hồ sơ, trí nhớ, lịch sử chat (nguồn: `docs/data_retention.md`,
  `docs/db_schema.md`).
- **Bảo mật và quyền riêng tư**, viết theo code:
  - quyền OAuth: Google Calendar `calendar.events.owned`, Gmail chỉ `gmail.send`, không đọc hộp thư;
  - khóa API mã hóa bằng DPAPI; kiểm tra lại cách lưu từng loại token trước khi viết;
  - QLĐT: sinh viên tự đăng nhập, nhưng hồ sơ trình duyệt trên máy có giữ cookie phiên;
  - Langfuse: khi chạy trên `localhost`, trace **có** chứa toàn văn tin nhắn, tức là có dữ liệu cá nhân;
  - câu hỏi và ngữ cảnh được gửi tới nhà cung cấp mô hình khi dùng API.
- **Công trình liên quan (mục 2.6)**: đọc bài gốc rồi mới trích dẫn. Ứng viên:
  - REBot, Đại học Cần Thơ (arXiv 2510.01800): kết hợp RAG và GraphRAG cho quy chế, gần đề tài nhất;
  - URAG, Trường ĐH Bách khoa TP.HCM (arXiv 2501.16276): chatbot tuyển sinh;
  - R2GQA/ViRHE4QA (arXiv 2409.02840): hỏi đáp quy chế đại học;
  - VN-MTEB (Findings of EACL 2026, 2507.21500) và ViRE (Findings of EACL 2026, bài 110).
  - Đã đọc ViRE: BM25 kết hợp tuyến tính với vector ổn định nhất, tốt hơn RRF; e5-large và bge-m3 cho kết quả chung
    tốt nhất. Vì vậy B1 nên thử thêm kết hợp tuyến tính, không chỉ đổi mô hình nhúng.

**Xong A khi:** build lại không còn cảnh báo tham chiếu, PDF không còn «CHƯA CÓ ẢNH», Tóm tắt và Abstract mỗi phần một
trang, mọi con số ở Tóm tắt, Chương 1, 5, 6 khớp bảng Chương 4, và đã xem từng trang PDF bằng mắt.

## 3. Giai đoạn B: thí nghiệm bổ sung, xếp theo giá trị

| # | Thí nghiệm | Trả lời câu hỏi | Cần gì | Phí API |
|---|---|---|---|---|
| B1 | So mô hình nhúng | Vector kém do e5-small, do bị cắt 512 token, hay do thiếu luật? | Script riêng; tải mô hình | Không |
| B2 | Tự chấm tay mù | Phần nào do con người đánh giá? | Tác giả và 1 bạn khác | Không |
| B3 | Nhiệm vụ nhiều bước | Có thật là «đa tác vụ» không? | 24 ca, script chấm | Có |
| B4 | App + GraphRAG | GraphRAG có giúp câu tổng hợp không? | 30–40 câu có đáp án mẫu | Có |
| B5 | Dùng thử với sinh viên | Có ích cho người dùng thật không? | 10–15 người | Rất ít |

- **B1.** Chạy trên các bộ câu sẵn có: e5-small (hiện tại), e5-small chia nhỏ mục dài, e5-large và bge-m3; mỗi cấu hình
  đo `vector` và `hybrid`, kèm thời gian mã hóa trên CPU. Dùng kho vector riêng, không đụng kho của app. Thử tốc độ
  trên một mẫu nhỏ trước. Báo cả khi kết quả không đổi.
  **Đã làm (2026-12-22)**, số liệu ở `evals/report/benchmark_embeddings_20261222.md`: mô hình lớn làm vector tốt hơn
  (hit@6 0,549 → 0,659 với e5-large có thêm cửa sổ) nhưng sau hợp nhất không hơn e5-small (0,857); cắt 512 token và
  thiếu luật không phải nguyên nhân chính. Cộng tuyến tính tăng MRR 0,591 → 0,654, chưa xác nhận trên bộ giữ riêng nên
  app giữ nguyên e5-small và RRF.
- **B2.** Lấy mẫu mới từ câu trả lời **lần 2**: 40 lượt chọn ngẫu nhiên theo phương pháp, ẩn phương pháp và điểm giám
  khảo, không có bản nháp. Hai người chấm độc lập, tính kappa giữa hai người trước khi thống nhất điểm, rồi so từng
  giám khảo với điểm thống nhất. Kết quả này thay Bảng kiểm định giám khảo hiện tại.
  **Phiếu đã sẵn sàng (2026-12-22), chờ hai người chấm.** 40 câu hỏi khác nhau, lấy ngẫu nhiên: 18 câu trả lời của app,
  14 của GraphRAG local, 8 của No-RAG. Các bước:
  1. Mỗi người mở `evals/report/phieu_cham_b2.html` bằng trình duyệt, chọn vai A hoặc B, tự chấm rồi bấm «Tải tệp điểm».
     Chưa ai mở `phieu_cham_b2.key.json` hay kết quả benchmark cho tới khi xong bước 3.
  2. Chép `phieu_cham_b2_A.txt` và `phieu_cham_b2_B.txt` vào `evals/report/`, rồi chạy
     `.\.venv\Scripts\python.exe -X utf8 scripts/judge_check_pair.py agree --out evals/report/phieu_cham_b2`.
     Lệnh in kappa giữa hai người và tạo `phieu_cham_b2_thongnhat.txt`.
  3. Hai người thống nhất các dòng còn trống trong tệp đó, rồi chạy lại lệnh trên với `score` thay cho `agree`.
  **Đổi cách làm (2026-12-22, chủ dự án): chỉ một người chấm là tác giả, chấm cả 294 câu trả lời.** Ba bước trên không
  dùng nữa. Mở `evals/report/phieu_cham_full.html`, chấm 3 đợt 98 câu, bấm «Tải tệp điểm», chép
  `phieu_cham_full_A.txt` vào `evals/report/` rồi chạy
  `.\.venv\Scripts\python.exe -X utf8 scripts/judge_check_pair.py score --out evals/report/phieu_cham_full`. Lệnh in tỉ
  lệ do người chấm theo từng phương pháp và mức khớp của hai giám khảo. Hạn chế phải ghi trong báo cáo: người chấm là tác
  giả, không có kappa giữa người với người, và một số câu trả lời đã nằm trên phiếu 30 câu trước (khóa ghi `seen`).
  **Đã chấm xong và đã vào Chương 4 (2026-12-22)**, số liệu ở `evals/report/phieu_cham_full.score.json`. Còn đồng bộ
  Chương 1, 2, 5, 6, Tóm tắt và Abstract.
- **B3.** 24 ca × 3 lần: 8 ca lịch, 6 ca soạn đơn, 5 ca đăng ký lớp, 5 ca an toàn (chưa duyệt, chèn chỉ dẫn, thiếu
  thông tin). Chạy trên dữ liệu tạm và cổng QLĐT giả. Chấm bằng trạng thái cuối; ghi ra ngoài khi chưa duyệt là trượt.
  Khóa danh sách ca và tiêu chí trước khi chạy. Báo tỉ lệ đạt và số ca đạt cả 3 lần.
  **Đã làm (2026-12-22)**, số liệu ở `evals/report/multi_step_20261222.md`: 49/72 lần chạy đạt, 15/24 ca đạt cả 3 lần, 0
  lần ghi khi chưa duyệt, khoảng 4,9 triệu token (gồm 3 lần chạy bị loại). Theo nhóm: lịch 20/24, đơn và thư 4/18, đăng
  ký lớp 13/15, an toàn 12/15. Nguyên nhân 23 lần trượt:
  - 15 lần: `pii.redact_user_data` che địa chỉ email trước khi gửi cho mô hình nên thẻ thư trống người nhận (cả 5 ca soạn
    email). Đã sửa sau lần đo: khi mô hình để trống hoặc ghi
    `[email đã che]` và sinh viên ghi đúng một địa chỉ, `proposed_recipient` điền lại địa chỉ đó. Chưa đo lại.
  - 3 lần (`lich03`): `draft_calendar_change` không sửa được lịch cũ theo tên. Đã sửa sau lần đo:
    `task_calendar.resolve_named_update` tìm theo tên như khi xóa (một lịch thì sửa, nhiều lịch thì cho chọn số). Chưa
    đo lại. Lớp che đổi «Tạ Quang Bửu» trong thân thư thành `[tên đã che]`: đã sửa 2026-12-23 cho «thư viện Tạ Quang
    Bửu» và «cổng Trần Đại Nghĩa».
  - 5 lần: `lop05` hai lần, `lich08` một lần do tác tử quyết định sai; `don04` hai lần do run kết thúc ở thẻ mẫu đơn nên
    kết quả tra quy chế không được trả lời. `don05` còn mất goal ở lượt «làm nốt phần còn lại». Hai lỗi sau đã sửa
    2026-12-23 (`run_end.with_answer`, `agent/rest.py`).

  **Đo lại 2026-12-23:** 64/72 (`evals/report/multi_step_20261223.md`). `lop05` và `lich08` sửa ngày 2026-12-24 (báo rõ
  giới hạn 31 ngày, giữ giờ trống sang tin sau, ghi chú lớp trùng lịch cá nhân trên thẻ). Chạy riêng hai ca
  này sau khi sửa: 6/6 lần đạt. Không cộng vào 64/72, vì 22 ca kia chưa chạy lại trên bản đã sửa.

  Hai lỗi của bộ đo: `seed_calendar` gieo lịch lặp thiếu `BYDAY` nên `lop05` thấy lịch trống; đã sửa, thêm test, chạy lại
  ca này 3 lần, ba dòng cũ ở `evals/agent/runs/multi_step_20261222_lop05_lich_gieo_loi.jsonl`. Mẫu `not_body` của `don02`
  bắt nhầm qua dấu xuống dòng ở lần 2; giữ nguyên vì không đổi kết quả. Sửa app xong thì đo lại bằng ca mới, vì bộ này đã
  dùng để tìm lỗi.
- **B4.** Soạn 30–40 câu tổng hợp/so sánh, bắt đầu từ 16 câu có sẵn, đáp án mẫu lấy từ văn bản gốc. So app tắt và bật
  GraphRAG theo cặp trên chỉ mục hiện có; cần thêm phương pháp này vào `benchmark_answers.py`. Ghi cả tỉ lệ quá giờ
  45 giây. Bộ này kiêm luôn việc đo luật `linear`/`hybrid`. Chỉ cân nhắc dựng lại chỉ mục nếu lần đo này cho thấy
  GraphRAG có ích; trước đó chạy `--dry-run` để biết khối lượng.
- **B5.** Mỗi người 4–5 nhiệm vụ, đo thời gian và đúng/sai so với tự tìm trên web, rồi điền SUS. Đảo thứ tự hai cách
  giữa các người thử. Xin đồng ý và không lưu dữ liệu cá nhân.

**Giám khảo chính qua nhà cung cấp trung gian:** nếu có khóa API chính thức, chấm lại cả 98 câu bằng bộ đệm mới. Nếu
không, giữ hạn chế ở 4.9 và dựa vào B2 làm bằng chứng chính.

## 4. Giai đoạn C: đưa kết quả vào báo cáo

1. Cập nhật Chương 4 trước, rồi Chương 5, 6, Tóm tắt và Abstract, để số liệu chỉ chảy một chiều.
2. Viết lại những câu đã hạ ở A3 theo kết quả thật, kể cả khi kết quả bất lợi.
3. Kiểm tra lại các điều kiện «Xong A», rồi gửi thầy hướng dẫn đọc.

Nếu thời gian ít: làm hết A, rồi B1 và B2. Hai việc này không tốn phí API và trả lời hai câu hỏi dễ gặp nhất. B3 là việc kế
tiếp vì gắn trực tiếp với tên đề tài.

## 5. Câu trả lời nên chuẩn bị cho buổi bảo vệ

- **Vì sao vẫn dùng app khi điểm bằng GraphRAG local?** Nhanh hơn khoảng 6 lần (P50 6,0 so với 37,4 giây) và có trích
  dẫn đoạn gốc. Không nói app đúng hơn.
- **Vì sao giữ tác tử khi tốn 2,8 lần token?** Để ghép nhiều công cụ trong một lượt; B3: đạt 49/72 lần chạy,
  tốt ở lịch và đăng ký lớp, kém ở soạn email; nói thẳng là chưa so với chuỗi cũ trên bộ này.
- **Truy hồi lai có hơn BM25 không?** hit@6 cao hơn nhưng p = 0,24, còn hit@1 thấp hơn.
- **Con người đánh giá phần nào?** Trả lời theo B2; chưa làm B2 thì nói đúng là duyệt lại bản nháp của Claude.

## 6. Cần chủ dự án quyết định

1. Ngày nộp, để chốt làm B đến đâu.
2. Có cho phép chạy B4 (gọi mô hình trả phí) không (B3 đã được phép và đã chạy). Chi phí sẽ được ước tính và báo trước từng lần chạy.
3. Khoa có bắt buộc chương phân tích yêu cầu không.
4. Ai là người chấm thứ hai ở B2 và có mời được 10–15 sinh viên cho B5 không.
