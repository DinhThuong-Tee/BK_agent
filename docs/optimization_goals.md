# Goal tối ưu hệ thống BK-Agent

Danh sách việc tối ưu viết sẵn thành câu lệnh để dán vào Claude Code (chủ dự án yêu cầu, 2026-12-15). Nguồn: tracker
[bk_agent_progress.md](bk_agent_progress.md), [remaining_work.md](remaining_work.md) và những gì thấy khi đọc code.
Làm xong goal nào thì ghi vào nhật ký của tracker như mọi việc khác và đánh dấu ở bảng dưới.

## Cách dùng

- **`/goal …`**: Claude tự làm tới khi đạt điều kiện «Xong khi». Bật auto mode và mỗi lần chỉ chạy một goal. Nếu
  Claude Code báo không có lệnh `/goal`, dùng `/loop` thay vào: `/loop` không ghi khoảng thời gian thì tự chạy vòng
  lặp tới khi xong.
- **Tin nhắn thường** (không có `/`): cho việc cần chủ dự án làm tay, duyệt kế hoạch hoặc duyệt chi phí model. Chạy
  vòng lặp tự động với những việc này thì hoặc bị chặn ở bước hỏi, hoặc có nguy cơ chạy lệnh tốn tiền.
- Phần «Xong khi» là điều kiện để chấm, đừng bỏ. Các goal `/goal` không gọi model trả phí (quy tắc trong
  `CLAUDE.md`). Goal 19 và 20 tải thư viện từ PyPI vào `.venv`; muốn giữ `.venv` nguyên thì thêm «cài vào thư mục
  scratch, không vào .venv» vào cuối câu.

## Bảng tổng hợp

| # | Việc | Cách chạy | Tốn phí model | Trạng thái |
|---|---|---|---|---|
| 1 | Dọn cây làm việc thành commit theo chủ đề | `/goal` | không | chưa |
| 2 | Thử đăng ký học phần trên ctt-sis thật | tin nhắn thường, trong đợt đăng ký | không | chưa |
| 3a | Giảm chi phí mỗi lượt của vòng agent (đo offline) | `/goal` | không | xong (2026-12-16, [tracker](bk_agent_progress.md)) |
| 3b | Đo độ trễ vòng agent bằng model thật | tin nhắn thường | **có** | chưa |
| 4 | Gỡ chuỗi cũ sau khi agent là đường chính | tin nhắn thường | **có** (eval) | chưa |
| 5 | Tăng tốc bộ test | `/goal` | không | chưa |
| 6 | Gỡ ngoại lệ import (F3) | `/goal` | không | chưa |
| 7 | Tách module dài trên 600 dòng | `/goal` | không | chưa |
| 8 | Migration cho một kho SQLite | `/goal` | không | chưa |
| 9 | Hợp nhất manifest corpus | `/goal` | không | chưa |
| 10 | Hiệu năng giao diện web | `/goal` | không | xong (2026-12-16, [tracker](bk_agent_progress.md)) |
| 11 | Dọn tài liệu còn nhắc lệnh `/` đã bỏ | `/goal` | không | xong (2026-12-16, [tracker](bk_agent_progress.md)) |
| 12 | Dọn ảnh bản đồ chỉ đường cũ | `/goal` | không | chưa |
| 13 | Dọn dữ liệu tạm khác trong `data/` | `/goal` | không | chưa |
| 14 | Lấp các lỗ che PII đã biết | `/goal` | không | chưa |
| 15 | Telegram worker không gửi trùng, không bỏ sót sau restart | `/goal` | không | chưa |
| 16 | Đồng bộ đầu mối trong mẫu đơn | `/goal` | không | chưa |
| 17 | Tinh chỉnh truy hồi quy chế bằng chỉ số miễn phí | `/goal` | không | chưa |
| 18 | Thời gian khởi động app desktop | `/goal` | không | xong (2026-12-16, [tracker](bk_agent_progress.md)) |
| 19 | Kiểm kiểu tĩnh cho `app/core` | `/goal` | không | chưa |
| 20 | Tìm và gỡ code chết | `/goal` | không | xong |

Thứ tự nên làm: goal 1 trước (cây làm việc sạch thì các goal sau dễ kiểm), rồi các goal `/goal` theo nhu cầu. Goal 2
chờ tới đợt đăng ký. Goal 3b và 4 chờ chủ dự án duyệt chi phí.

## Câu lệnh

### 1. Dọn cây làm việc

```
/goal Chia các thay đổi chưa commit trong working tree thành các commit theo chủ đề (tách tới từng khối dòng khi một tệp có nhiều chủ đề), dựa vào nhật ký docs/bk_agent_progress.md để biết chủ đề; message tiếng Việt; không commit .env, data/, output/, cache/. Xong khi: git status sạch trừ tệp gitignore, toàn bộ pytest pass ở commit cuối, tracker ghi danh sách commit.
```

### 2. Thử đăng ký học phần trên ctt-sis thật (tin nhắn thường)

```
Goal: Kiểm chứng luồng course_register (app/skill_runtime/academic_registration/sis_courses.py) trên trang ctt-sis thật trong đợt đăng ký. Mình sẽ chạy app, đăng ký 1 học phần thử rồi dán lại câu trả lời và HTML vùng nút «Đăng ký», «Gửi đăng ký», bảng đăng ký. Đối chiếu với giả định trong docstring sis_courses.py (hộp thoại, lời báo, chữ «TT đăng ký»), sửa MARK_SCRIPT/TABLE_SCRIPT nếu khác, cập nhật tests/registration/sis_fake.py theo trang thật. Xong khi: một lần đăng ký và một lần hủy chạy trọn trên trang thật; tracker ghi kết quả.
```

### 3a. Giảm chi phí mỗi lượt của vòng agent (không tốn phí)

```
/goal Giảm chi phí mỗi lượt của vòng agent (AGENT_MAIN_PATH) mà không đổi hành vi và không chạy bất kỳ lệnh --with-model hay gọi model trả phí nào: đo offline số lần gọi model, số token prompt (đếm bằng tokenizer) và số tool đọc chạy tuần tự trên các ca trong tests/agent; làm cache phần stable của system prompt, cho tool đọc độc lập chạy song song, dùng lại earlier_reads. Không đổi golden prompt. Xong khi: có bảng trước/sau (token prompt mỗi lượt, số lần gọi model) trong tracker và toàn bộ pytest pass.
```

### 3b. Đo độ trễ vòng agent bằng model thật (tin nhắn thường, tốn phí)

```
Goal: Vòng agent (AGENT_MAIN_PATH) chậm hơn chuỗi cũ khoảng 49 %. Dùng trace Langfuse cục bộ (docs/tracing.md) tìm bước tốn thời gian nhất trong một lượt: số lần gọi model, token prompt, tool đọc chạy tuần tự. Đề xuất và làm các cách không đổi hành vi. Ràng buộc: không đổi golden prompt khi chưa có eval trả phí được duyệt; hỏi tôi trước khi chạy bất kỳ lệnh --with-model nào. Xong khi: có bảng trước/sau (p50/p95 giây, token/lượt) trên cùng ~20 câu; đo trả phí chỉ chạy khi tôi đồng ý.
```

### 4. Gỡ chuỗi cũ (tin nhắn thường, cần eval trả phí)

```
Goal: Bước 5 còn việc "xóa chuỗi cũ". Lập danh sách code chỉ chạy khi AGENT_MAIN_PATH tắt (route từ khóa, mô hình ý định, agent_decide_prompt_legacy…), cái nào vẫn cần (lượt không có phiên, chờ ID Telegram, uncertain_task) và cái nào gỡ được. Viết kế hoạch gỡ theo từng commit nhỏ kèm test thay thế. Chưa xóa gì trước khi tôi duyệt kế hoạch và eval scripts/eval_agent_main_path.py --with-model. Xong khi: kế hoạch được duyệt, gỡ xong, toàn bộ test pass, số dòng code giảm được ghi trong tracker.
```

### 5. Tăng tốc bộ test

```
/goal Giảm thời gian chạy toàn bộ pytest (hiện khoảng 4–5 phút): đo bằng --durations=30, sửa test chậm bằng fixture dùng chung, patch đồng hồ, giảm thời gian chờ trong test; được thêm pytest-xdist vào requirements-dev.txt; không xóa hay nới assert nào. Xong khi: thời gian chạy giảm ít nhất 40 %, số test pass không đổi, tracker ghi số trước/sau.
```

### 6. Gỡ ngoại lệ import (F3)

```
/goal Giảm KNOWN_VIOLATIONS trong tests/structure/test_architecture_imports.py theo quy tắc CLAUDE.md (không façade re-export; sửa mọi import, mock.patch và tài liệu trong cùng commit; patch ở nơi tên được tra), mỗi commit một nhóm. Xong khi: KNOWN_VIOLATIONS giảm ít nhất một nửa, toàn bộ pytest pass, tracker ghi số trước/sau.
```

### 7. Tách module dài

```
/goal Tách mọi module trong app/, skills/, desktop/ dài trên 600 dòng theo chủ đề (như tasks/intents.py → intent_schema.py + calendar_rules.py), giữ nguyên điểm patch của test, sửa tài liệu hiện hành theo tên mới, xếp module mới vào tầng trong test_architecture_imports.py. Xong khi: không module nào trên 600 dòng và toàn bộ pytest pass.
```

### 8. Migration cho một kho SQLite

```
/goal Viết docs/db_schema.md mô tả mọi bảng SQLite app tạo khi chạy (chat, lịch, skill, graph hồ sơ), rồi thêm cơ chế migration nhỏ (bảng schema_version, migration đánh số) cho riêng kho lịch, không bỏ nhánh PostgreSQL, giữ receipt cũ. Xong khi: test chạy migration trên fixture DB kiểu cũ pass, toàn bộ pytest pass, các kho khác chưa đổi.
```

### 9. Hợp nhất manifest corpus

```
/goal Hợp nhất reports/input_rebuild_manifest.json và evals/regulations/corpus_manifest.json thành một nguồn sự thật (tệp còn lại sinh từ nó hoặc bỏ), thêm test báo lỗi khi hash lệch; không chạy index, không đụng output/, cache/, input/. Xong khi: test lệch hash pass, toàn bộ pytest pass, docs/remaining_work.md cập nhật.
```

### 10. Hiệu năng giao diện web

```
/goal Giảm kích thước bundle và thời gian render của web/: lazy-load các trang ít dùng (Skills, MCP, Cài đặt), ảo hóa danh sách tin nhắn, memo các card nặng; màu chỉ dùng biến CSS. Xong khi: bảng kích thước chunk trước/sau ghi trong tracker, npm test và npm run build pass.
```

### 11. Dọn tài liệu còn nhắc lệnh `/` đã bỏ

```
/goal Tìm trong docs/ (trừ docs/archive/, docs/task_briefs/), skills/*/SKILL.md, skills/*/references/ và web/src mọi chỗ còn nhắc các lệnh đã bỏ ngày 2026-12-11 (mọi lệnh / trừ /hoi; danh sách ở tests/structure/test_removed_commands.py), sửa thành cách nhờ bằng lời hoặc trang của app; chỉ /hoi còn là lệnh. Thêm test trong tests/structure báo lỗi khi tài liệu hiện hành nhắc lại các lệnh đó. Xong khi: test mới pass, toàn bộ pytest pass, golden không đổi (nếu một thay đổi buộc phải đổi golden thì bỏ qua chỗ đó và ghi vào tracker).
```

### 12. Dọn ảnh bản đồ chỉ đường cũ

```
/goal Thêm việc dọn ảnh trong data/wayfinding/out/ (tracker W2 ghi "chưa có dọn ảnh cũ"): xóa ảnh không được mở quá N ngày hoặc khi thư mục vượt M MB, chạy lúc app khởi động và theo lịch nền sẵn có, không xóa ảnh mà một tin nhắn trong 24 giờ qua còn trỏ tới; N, M đặt trong settings. Xong khi: test với thư mục tạm pass, toàn bộ pytest pass.
```

### 13. Dọn dữ liệu tạm khác trong `data/`

```
/goal Liệt kê mọi thứ app ghi vào data/ và logs/ có thể phình theo thời gian (tệp đính kèm, OCR, ảnh, log, bản chụp bộ nhớ, cache…), đo kích thước hiện tại, rồi thêm giới hạn và dọn cho những gì chưa có (xoay vòng logs/app.log, hết hạn tệp đính kèm), không đụng hồ sơ học tập, lịch, khóa, cài đặt. Xong khi: docs/data_retention.md liệt kê từng loại và chính sách, test dọn trên thư mục tạm pass, toàn bộ pytest pass.
```

### 14. Lấp các lỗ che PII đã biết

```
/goal Lấp các trường hợp che PII còn thiếu trong docs/remaining_work.md (tên một chữ như «anh Hùng», tên không dấu sau «thay»/«co» mà không che nhầm «thay do an» = «thay đồ án», địa chỉ không có nhãn đứng trước): viết ca test trước (gồm ca không được che), rồi sửa app/core/pii.py. Không làm hỏng các ca hiện có, kể cả họ tên của chính sinh viên không bị che. Xong khi: ca mới pass, toàn bộ pytest pass, remaining_work.md cập nhật mục đã xong và mục còn lại.
```

### 15. Telegram worker không gửi trùng, không bỏ sót sau khởi động lại

```
/goal Định nghĩa và kiểm bằng test chính sách gửi của worker nhắc Telegram (app/skill_runtime/personal_calendar/telegram_calendar.py) khi app tắt rồi mở lại: lời nhắc đến hạn lúc app tắt gửi bù hay ghi «bị lỡ» theo một ngưỡng rõ ràng, không lời nhắc nào gửi hai lần sau restart (khóa idempotent theo id + lần diễn ra). Patch đồng hồ, không gọi Telegram thật. Xong khi: test restart pass, chính sách ghi trong docs, toàn bộ pytest pass.
```

### 16. Đồng bộ đầu mối trong mẫu đơn

```
/goal Đối chiếu mọi người nhận, email, nơi nộp còn viết cứng trong config/student_request_templates.yaml và skills/student_requests/ với bảng thủ tục đã kiểm (procedures.py::PROCEDURES_FILE); thay chỗ viết cứng bằng tham chiếu tới bảng; mẫu nào thiếu (ví dụ phúc tra thiếu email) thì ghi rõ trong mẫu là chưa có, không tự đoán. Thêm test báo lỗi khi mẫu có địa chỉ không nằm trong bảng. Xong khi: test mới pass, toàn bộ pytest pass, remaining_work.md cập nhật.
```

### 17. Tinh chỉnh truy hồi quy chế bằng chỉ số miễn phí

```
/goal Cải thiện truy hồi BM25 chỉ bằng các chỉ số miễn phí: chạy scripts/eval_regulations.py không có --with-model trên evals/regulations/real.jsonl và holdout.jsonl để lấy số gốc, thử tách từ, từ đồng nghĩa và trọng số trường (tiêu đề Điều, dòng ngữ cảnh); chỉ giữ thay đổi nào tăng trên cả hai tập mà không giảm tập nào. Không sửa nhãn eval, không đụng input/, output/, cache/, không bật GraphRAG. Xong khi: bảng trước/sau (top-3, top-5) của cả hai tập trong tracker, toàn bộ pytest pass.
```

### 18. Thời gian khởi động app desktop

```
/goal Đo thời gian từ lúc chạy bk_agent.py tới khi server sẵn sàng ở cổng 8000 (python -X importtime và mốc thời gian trong log), tìm import nặng nạp lúc khởi động mà chưa cần (GraphRAG, Playwright, ONNX, pandas…) rồi chuyển sang nạp lười, giữ điểm patch của test. Không đổi cổng, không chạy cùng app cũ. Xong khi: bảng thời gian trước/sau trong tracker, toàn bộ pytest pass.
```

### 19. Kiểm kiểu tĩnh cho `app/core`

```
/goal Thêm pyright (hoặc mypy) vào requirements-dev.txt với cấu hình chỉ kiểm app/core/ ở mức basic, sửa lỗi thật (không thêm type: ignore hàng loạt; mỗi ignore còn lại có lý do), thêm test trong tests/structure chạy kiểm kiểu và đòi số lỗi bằng 0. Xong khi: kiểm kiểu sạch cho app/core/ và toàn bộ pytest pass.
```

### 20. Tìm và gỡ code chết

```
/goal Dùng vulture (thêm vào requirements-dev.txt) để tìm hàm, lớp, hằng không ai dùng trong app/, skills/, desktop/; với mỗi mục thì kiểm grep, mock.patch dạng chuỗi, route và registry trước khi xóa; giữ các điểm patch mà CLAUDE.md nói test dựa vào. Xong khi: danh sách đã xóa và đã giữ (kèm lý do) ghi trong tracker, toàn bộ pytest và npm test pass.
```
