# Review các skill của BK-Copilot (2026-11-25)

> **Trạng thái sửa (2026-11-25):** từng mục đã sửa, bỏ hay chờ quyết định ghi ở các dòng `RS` của [improvement_progress.md](improvement_progress.md).

Phạm vi: nhánh `fix/system-review-2026-11-18`, HEAD `d6852ec`. Review chỉ đọc. Script kiểm chứng chạy ngoài repo, dùng stub thay model, Google, Telegram, Playwright và nhà cung cấp mail; mạng bị chặn; mọi DB trỏ vào thư mục tạm. Không gọi API trả phí.

**Quy ước dẫn chứng:**
- Đường dẫn không có tiền tố là tính từ `skills/` (ví dụ `student_qa/service.py:292`).
- Đường dẫn bắt đầu bằng `app/`, `tests/` hay `run_local.py` là tính từ gốc repo.

**Cột "Đã kiểm chứng?":**
- **Có**: đã chạy script hoặc lệnh và thấy đúng hành vi.
- **Đọc code**: kết luận từ code, chưa chạy thử.
- **Giả thuyết**: chưa kiểm chứng được.
- Số `F0xx` là mã phát hiện trong `reports/system_review_2026-11-18.md`.

Tài liệu so sánh `../openclaw/docs/tools/skills.md` không có trên máy (đã tìm trong `T:\`), nên phần so sánh với openclaw chưa làm (xem mục 6).

---

## 1. Tóm tắt

- **Test:** pytest được **1498 passed, 391 subtests passed, 0 fail** (6 phút 14 giây; review 11-18 là 1157 passed).
- **Tổng số vấn đề:** 80, gồm **2 Nghiêm trọng, 2 Cao, 24 Trung bình, 52 Thấp**.
- **Những gì đã ổn:**
  - Bộ máy xác nhận dùng chung chặn tốt (draft_id, hash, hạn 15 phút, session, receipt).
  - Mã trong gói skill tải lên không bao giờ bị thực thi.
  - Gửi mail chỉ đi qua prepare → confirm, sau một cờ đang tắt.
  - Xóa lịch Google luôn có bước xác nhận.
  - Không tìm thấy khóa API viết cứng trong code.
- **Lỗ hổng lớn nhất:**
  - Hỏi đáp quy chế **không kiểm trích dẫn** và có một đường mặc định trả lời **không có nguồn** (chỉ có GraphRAG khi BM25 rỗng).
  - Đăng ký học phần có thể **gửi lên QLĐT cả những lớp không có trong bảng sinh viên đã chốt**.

**3 việc nên làm ngay:**
1. Hỏi đáp quy chế: không có đoạn BM25 nào thì từ chối và không gọi GraphRAG. Sửa cách fallback tách khối graph. (#1, công S)
2. Đăng ký: trước khi bấm "Xác nhận" trên cổng, quét toàn bộ Bước 2, gặp lớp ngoài bản nháp thì "Hủy thay đổi" hoặc dừng lại; bấm "Hủy thay đổi" ở mọi nhánh dừng. (#2, công S–M)
3. Đặt logger `httpx` về mức WARNING và che token trong log. Thêm hậu kiểm trích dẫn: mỗi câu trả lời phải gắn số đoạn [n] có thật trong ngữ cảnh. (#4 là công S, #3 là công M)

---

## 2. Bảng vấn đề

| # | Skill | Mức độ | Vấn đề | Dẫn chứng | Đã kiểm chứng? | Cách sửa đề xuất |
|---|---|---|---|---|---|---|
| 1 | Hỏi đáp quy chế | **Nghiêm trọng** | Tin nhắn không có từ nào của corpus (lời chào, emoji, "ok", "thanks bro"...) làm BM25 rỗng. Router vẫn chọn HYBRID và gọi GraphRAG (trả phí, khoảng 20 s). `retrieval.graph=True` nên qua được cổng 404, và model trả lời **chỉ từ bản tổng hợp GraphRAG, 0 trích dẫn**. Khi không có khóa API hoặc model lỗi, fallback in nguyên khối GraphRAG kèm link lạ: context bắt đầu bằng `GRAPH_HEADER` (do `.strip()`), trong khi code tách theo `"\n\n"+GRAPH_HEADER`. Nguyên nhân: F009/F092 mới sửa chưa trọn. | `student_qa/regulations/search.py:160`, `:178`; `student_qa/service.py:222`, `:292`; `app/core/chat/api.py:100`, `:218`, `:232` | **Có.** Agent chạy, sau đó mình chạy lại: không khóa → `citations=0`, câu trả lời chứa khối GraphRAG và `https://evil.example/form`; có model → `generated_by=deepseek`, `citations=0`, cổng 404 không chặn. 11/15 câu chào hỏi cho `hits=0, plan=hybrid`. `/hoi hello` qua `chat_api` với `input/` thật gọi GraphRAG 2 lần. Nội dung GraphRAG thật: giả thuyết | Đặt cổng theo `retrieval.linear` ở `service.answer`, `/hoi` và orchestrator. Trong `search()` không gọi graph khi linear rỗng. Tách khối graph trong fallback bằng `find(GRAPH_HEADER)` |
| 2 | Đăng ký học phần | **Nghiêm trọng** | Nút "Xác nhận" ở Bước 2 của QLĐT gửi **mọi** dòng "Đã chọn" và "Yêu cầu hủy". `_prepare` chỉ kiểm các lớp trong `codes`, không quét các dòng còn lại; app tự bấm hộp xem lại nên sinh viên không thấy danh sách thật; kết quả chỉ báo cho `codes`. Các lớp đã tích còn sót lại khi một lượt dừng ở `not_found`/`unavailable`, vì app không bấm "Hủy thay đổi". Hậu quả: bản nháp hủy lớp có thể đăng ký thêm lớp, và ngược lại | `academic_registration/qldt_portal.py:181-222`, `:195-201`, `:222-228`, `:255-267`; `academic_registration/task_registration.py:167-168` | **Có**, trên cổng giả mô phỏng `tests/fixtures/qldt_mock.html:85-88`. Agent chạy, sau đó mình chạy lại: bản xem trước chỉ có 166087, cổng gửi `['162559','166087']`, chat báo "166087 thành công"; bản nháp hủy 100001 gửi kèm đăng ký 162559. Cổng QLĐT thật có hành xử y như mock không: giả thuyết | Trước khi bấm xác nhận, đọc toàn bộ Bước 2; có dòng ngoài `todo` thì bấm "Hủy thay đổi" hoặc dừng và báo. Bấm "Hủy thay đổi" ở mọi nhánh dừng. Báo kết quả cho mọi dòng đã gửi |
| 3 | Hỏi đáp quy chế | **Cao** | Code không kiểm trích dẫn: một "Điều 99 QĐ 9999" bịa được giữ nguyên. Khung "Nguồn" là danh sách truy hồi, không phải những gì model thực sự trích. Hậu xử lý chỉ sửa link (F026: link lạ không bấm được) | `student_qa/service.py:131-138`, `:298-304` | **Có.** Agent chạy, sau đó mình chạy lại: `answer unchanged: True`, `citations=['Điều 16…']` | Bắt model gắn [n] theo số đoạn. Hậu kiểm: [n] phải tồn tại, số Điều/QĐ phải có trong đoạn được gắn; chỉ hiện các đoạn được trích; câu không có [n] thì đánh dấu hoặc thử lại |
| 4 | Lịch (Telegram) | **Cao** | Token bot Telegram bị ghi vào `logs/app.log` và console: root logger ở mức INFO, còn httpx log URL đầy đủ `api.telegram.org/bot<TOKEN>/…` ở mỗi lần nhắc lịch, `getUpdates` hay `getMe`. Đây là hệ quả của bản sửa F106. Test không phát hiện được vì đã mock `httpx.Client` | `run_local.py:38`; `personal_calendar/telegram_calendar.py:101`; `tests/personal_calendar/test_telegram_calendar.py:246-249` | **Có.** Agent chạy, sau đó mình chạy lại: `token in app.log: True`. Log thật trên máy hiện có 0 dòng chứa token | `logging.getLogger("httpx").setLevel(logging.WARNING)` trong `configure_logging`, cộng một filter che `bot\d+:[\w-]+`. Thêm test dùng `MockTransport` |
| 5 | Hỏi đáp quy chế | Trung bình | Không có ngưỡng liên quan (`score > 0` là đủ), và code không nhận ra khi model tự từ chối. Câu ngoài phạm vi như "giá vàng" hay "World Cup" vẫn gọi model và vẫn đính 6 nguồn không liên quan | `student_qa/regulations/retrieval.py:385`; `student_qa/regulations/hybrid_retrieval.py:118-122`; `student_qa/service.py:298-304` | Có | Model trả cờ `no_evidence` thì đặt `citations=[]` và `generated_by="no-evidence"`. Đặt ngưỡng BM25/E5, hiệu chỉnh trên bộ câu ngoài phạm vi |
| 6 | Hỏi đáp quy chế | Trung bình | Model đọc nhiều đoạn hơn số đoạn được trích: `_with_readings` cite `extra.citations[:2]`; biến thể a3 khi vector chưa sẵn sàng đưa 6 đoạn vào context nhưng chỉ cite 3. Test đang khóa luôn hành vi này | `student_qa/service.py:263-272`; `student_qa/regulations/context_selection.py:50`, `:55`; `tests/student_qa/test_regulations_context_selection.py:123` | Có | Dựng citation và context từ cùng một danh sách |
| 7 | Hỏi đáp quy chế | Trung bình | Bộ che PII làm hỏng tên riêng của Trường ("học bổng Trần Đại Nghĩa" thành "[tên đã che]", "Thư viện Tạ Quang Bửu"), kể cả nhãn do chính app thêm vào. Đây là lỗi mới sinh ra từ bản sửa F025 | `app/core/pii.py:51-53`; `student_qa/service.py:81`, `:291`; `student_qa/regulations/search.py:160` | Có | Chỉ che phần chữ của sinh viên; nối lời dặn của app sau khi che; bỏ qua các tên có trong corpus |
| 8 | Hỏi đáp quy chế | Trung bình | Nhận diện câu nối tiếp bắt nhầm câu độc lập ("Thế nào là cảnh báo học tập?", "Còn bao nhiêu ngày…"), rồi ghép chủ đề cũ vào truy vấn | `app/core/chat/follow_up.py:17`, `:20`, `:36`; `student_qa/service.py:285`, `:288` | Có (8/9 câu độc lập bị coi là nối tiếp) | Loại "thế nào là" và "còn bao nhiêu/mấy". Chỉ coi là nối tiếp khi câu không có chủ đề riêng |
| 9 | Skill mở rộng / Hỏi đáp | Trung bình | User skill (do router tự chọn hoặc gọi đích danh theo ID) trả lời câu hỏi quy chế mà không truy hồi, không có nguồn, và gắn `generated_by="task-agent"`. System prompt không có quy tắc nào về quy chế | `custom_skills/skills.py:242`, `:249`; `app/core/chat/api.py:120-134`, `:202-207`; `app/core/tasks/helpers.py:36` | Có (`citations=[]`, service quy chế không được gọi) | Router không chọn skill cho câu quy chế. Thêm vào prompt "không nêu quy định, hướng sang /hoi". Gắn `generated_by="user-skill"` |
| 10 | Dự án học tập | Trung bình | Câu hỏi quy chế trong chat dự án đi thẳng vào `project_advisor`, mà prompt của nó cho phép trả lời bằng "kiến thức chung". `/hoi` lại bị chặn trong dự án, nên không còn đường nào có nguồn | `study_projects/project_advisor.py:23`; `app/core/chat/api.py:83-86`, `:135-162` | Có cho phần định tuyến. Model có bịa quy định không: giả thuyết | Nhận diện câu quy chế rồi gọi `service.answer`; cho phép `/hoi` trong dự án |
| 11 | Hỏi đáp quy chế | Trung bình | Thông tin hiệu lực văn bản ("khóa cũ", "thay thế"...) có trong text nhưng retrieval không xét. Prompt không có quy tắc "ưu tiên văn bản hiện hành, nêu cả hai khi mâu thuẫn" | `student_qa/service.py:110-112`; `student_qa/regulations/retrieval.py:335-385` | Có (grep prompt và `input/`). Ảnh hưởng tới câu trả lời: giả thuyết | Đọc `> Văn bản:` thành metadata; hạ điểm đoạn cũ; thêm 2 câu vào prompt (cần eval trả phí) |
| 12 | Đăng ký học phần | Trung bình | Lệnh hủy lớp báo "không có trong danh sách đã đăng ký" khi bảng Bước 2 chưa kịp hiện: code không chờ bảng và yêu cầu `count()==1`. Bản sửa R1 mới áp cho `_submit` | `academic_registration/qldt_portal.py:158-165`, `:181-182`, `:214-216` | Có (bảng hiện sau 300 ms thì báo `not_registered`, trong khi lớp vẫn "Thành công") | Chờ header "KQ đăng ký" hiện; không thấy dòng thì trả `unknown` |
| 13 | Đăng ký học phần | Trung bình | Sinh viên tự bấm "Xác nhận" trong Chrome, sau đó nhắn "tiếp tục": app báo "chưa gửi gì", dù trên cổng lớp đã đăng ký thành công | `academic_registration/qldt_portal.py:239-241`; `academic_registration/task_registration.py:152-154` | Có | Khi hộp xác nhận đã đóng, đọc kết quả Bước 2 rồi mới báo |
| 14 | Đăng ký / Hồ sơ | Trung bình | Học kỳ viết bằng chữ ("Học kỳ 1") làm `normalize_code` ném ValueError. Đăng ký: báo lỗi kết nối, và gõ "tiếp tục" bị lặp đúng lỗi đó. Hồ sơ: báo "chưa xác định" sau khi chốt, dù chưa ghi gì | `study_profile/private_graph.py:193`, `:445`; `academic_registration/task_registration.py:33`; `study_profile/task_profile.py:29-50`; `app/core/tasks/task_agent.py:282-288` | Có | Chuẩn hóa học kỳ về dạng 20xxk ngay khi validate Intent; bắt lỗi và trả `needs_information` |
| 15 | Đăng ký học phần | Trung bình | Học kỳ sinh viên nêu không được so với kỳ đang mở trên cổng (`term` chỉ lấy từ TKB; không có TKB thì bỏ qua kiểm tra `wrong_term`). Bản xem trước cũng không hiện học kỳ | `academic_registration/task_registration.py:124-125`, `:196`; `academic_registration/qldt_portal.py:179` | Có | `term = intent.semester or term của TKB`; hiện học kỳ trong bản xem trước |
| 16 | Skill mở rộng | Trung bình | Gói dùng `SKILL.md` kèm thư mục reference không bao giờ publish được trên Windows (luôn bị 409): hash lúc tải lên sắp tệp theo chuỗi, còn hash lúc publish sắp theo `Path` (không phân biệt hoa/thường) | `custom_skills/skill_routes.py:113`, `:143`; `custom_skills/skill_package.py:142` | Có (SKILL.md + context/ → 409; skill.md + context/ → 200) | Dùng một hàm hash chung, sắp theo `as_posix()` |
| 17 | Skill mở rộng / hiệu năng | Trung bình | `plausible_skills` hầu như không lọc được gì: chỉ cần chung một từ ("học", "hạn"...). Với skill mẫu study-plan đang bật, 43/82 câu trong `real.jsonl` tốn thêm một lần gọi model chọn skill (nối tiếp, có thể tới 8 s). Đây là phần còn lại của F036 | `custom_skills/skill_router.py:17`, `:38`, `:70`; `app/core/chat/api.py:202` | Có (43 lần gọi) | Chỉ khớp theo câu `activation`, hoặc lọc theo IDF; tốt hơn là gộp việc chọn skill vào prompt intent |
| 18 | Engine / workflow | Trung bình | Không có bản nháp nào mà sinh viên gõ "ok", "vâng", "chốt" thì nhận "Chưa có bảng… đang chờ chốt", kể cả trong chat dự án, nơi advisor vừa hỏi lại một câu | `app/core/chat/api.py:141-145`; `app/core/tasks/intents.py:647-648`; `app/core/tasks/task_agent.py:421-423` | Có | Không có pending thì coi là hội thoại bình thường |
| 19 | Engine / Soạn đơn / Dự án | Trung bình | Khối "Các skill" trong prompt intent mô tả cả những skill **không có action** (soạn đơn, dự án, skill mở rộng, đọc tệp). Regex keyword trượt là không có đường nào mở thẻ soạn đơn hay mở dự án; câu đó rơi vào hỏi đáp quy chế. holdout_v2 nhóm form chỉ đạt 4/8 | `skills/registry.py:141-155`; `skills/skills.yaml:115-138`, `:195-209`; `student_requests/student_requests.py:39-64` | Có cho phần route trượt. Model sẽ trả gì: giả thuyết | Thêm action `form_open` hoặc `skill_route` (chỉ mở thẻ); đổi golden thì cần eval trả phí |
| 20 | Engine / hiệu năng | Trung bình | System prompt intent dài khoảng 6.347 token mỗi lần gọi. Dòng `Hiện tại: {now}` (có micro giây) nằm ở dòng 2, nên không cache được tiền tố prompt | `app/core/tasks/intent_prompt.txt:2`; `app/core/tasks/intents.py:726` | Có (đo được) | Chuyển `now` sang phía user; rút gọn khối skill (khoảng 3.444 token) |
| 21 | Engine / thiết kế | Trung bình | Engine vẫn chứa schema riêng của từng skill: field của Intent, `SNAPSHOT_KEYS`, onboarding Telegram, `prepare_events`. Thêm một skill tác vụ có field riêng thì phải sửa `task_intents.py`, trái với README. Snapshot lưu dưới khóa lạ thì không được `draft_hash` phủ | `app/core/tasks/intents.py:159-224`, `:702-724`; `app/agent/confirmations.py:16`; `app/core/tasks/task_agent.py:48`, `:392-395`; `tests/structure/test_architecture_imports.py:31` | Đọc code | `TaskAction` tự khai báo `fields` và `snapshot_keys`; hash toàn bộ pending trừ các khóa thay đổi theo thời gian |
| 22 | Test (chung) | Trung bình | `conftest.py` không cô lập `SKILL_ROOT` (catalogue trong test là `study-plan` thật, có thể gọi model trả phí khi `.env` có khóa), `mail_providers.ROOT` (một test thử xóa token Outlook thật), cùng file token và recipient của Telegram và Google. Đây là phần còn lại của F032 | `tests/conftest.py:8-9`, `:35-44`; `tests/student_requests/test_student_mail_send.py:98-104` | Có (plugin bắt được 1 lần unlink `data/student-mail-outlook-token.bin`, đã chặn) | Monkeypatch các đường dẫn đó sang tmp; chặn socket trong test |
| 23 | Lịch | Trung bình | Bản xem trước không hiện `notes` (do model viết) và `reminder_methods`, nhưng hai trường này vẫn được lưu, gửi qua Telegram và ghi vào mô tả sự kiện Google. Injection qua OCR hoặc tiêu đề Google có thể cài link lừa đảo vào tin do chính bot gửi | `personal_calendar/task_calendar.py:71-82`; `app/core/tasks/helpers.py:117-119`; `personal_calendar/telegram_calendar.py:584`; `connections/google_calendar.py:201` | Có (sau khi chốt, `https://phish.example/login` xuất hiện trong tin và mô tả) | Hiện mọi trường sẽ đi ra ngoài trong bản xem trước, hoặc bỏ `notes` do model sinh |
| 24 | Lịch (Google) | Trung bình | Kiểm tra trùng giờ với lịch qua nửa đêm chỉ đọc Google tới 00:00 của `day+1`, bỏ qua `end_day`, nên không thấy sự kiện sáng sớm hôm sau | `personal_calendar/task_calendar.py:134-136` | Có (lịch 23:45–00:15 vẫn được ghi dù có sự kiện 00:00–01:00) | Tính `latest` từ `end_day` + 1 ngày |
| 25 | Lịch | Trung bình | Lịch qua nửa đêm không nhất quán: bỏ trống giờ kết thúc thì được; ghi thời lượng thì bị bảo "chia hai sự kiện"; ghi "23h–1h" thì nhận nguyên văn lỗi pydantic kèm link | `app/core/tasks/helpers.py:82-94`, `:100`, `:110-111`; `personal_calendar/models.py:34-35` | Có | Một quy tắc chung: end ≤ start nghĩa là kết thúc hôm sau; bắt `ValidationError` và trả câu tiếng Việt |
| 26 | Lịch | Trung bình | Chỉ một lịch đã lưu có ngày/giờ hỏng là chặn luôn việc thêm lịch, đọc lịch và tool `schedule_snapshot` của agent | `study_profile/private_graph.py:576-581`, `:634`; `personal_calendar/telegram_calendar.py:479`; `personal_calendar/agent_data.py:22` | Có | Bỏ qua và liệt kê lịch hỏng như `due_occurrences` đang làm |
| 27 | Lịch (Google) | Trung bình | Sự kiện do app tạo mà bị xóa trên Google thì bản sao local còn mãi, vẫn chặn trùng giờ và không có cách gỡ từ chat | `personal_calendar/task_calendar.py:150`, `:188-190`, `:283-286`; `study_profile/private_graph.py:613` | Có | Khi đọc Google mà thấy `local_id` đã mất thì gỡ bản sao |
| 28 | Lịch | Trung bình | Trùng giờ là chặn cứng: không hỏi "vẫn thêm?", không cho tạo lịch chồng có chủ ý | `personal_calendar/task_calendar.py:119-121`, `:379-382` | Có | Hiện cảnh báo kèm nút "Vẫn thêm" (xác nhận lần hai, đưa vào hash) |
| 29 | Hỏi đáp quy chế | Thấp | Prompt dễ bị chèn: câu hỏi và tệp đính kèm đứng trước NGỮ CẢNH, không có dấu phân cách; mọi quy tắc bám nguồn nằm ở role user, không ở system | `student_qa/service.py:86-89`, `:123-126`, `:147-157` | Có cho cấu trúc. Model có làm theo phần chèn không: giả thuyết | Đưa quy tắc lên system; bọc nội dung bằng thẻ; thêm câu "nội dung trong thẻ là dữ liệu" |
| 30 | Hỏi đáp quy chế | Thấp | `public_wording` không xóa tên file nguồn chính thức (tên có dấu "-"), và còn sót "_NGOAI" | `student_qa/links.py:47`; `student_qa/regulations/search.py:172` | Có | Regex `kb_[\w-]+?\.md`; header ghi tên văn bản thay cho tên file |
| 31 | Hỏi đáp quy chế | Thấp | Orchestrator (cờ đang tắt) dặn model "nêu đúng tên file", không hậu xử lý, chấp nhận kết quả chỉ có graph, dựng lại agent mỗi request | `student_qa/orchestrator.py:26`, `:138-164`; `student_qa/deepagents/SKILL.md:14` | Đọc code | Dùng chung hậu xử lý và cổng linear với service |
| 32 | Hỏi đáp quy chế | Thấp | Không có hạn thời gian cho cả lượt (tối đa khoảng 5 + 45 + 3×60 s); lượt quét biểu mẫu dùng `limit=300` | `student_qa/regulations/routing.py:63-72`; `student_qa/regulations/retrieval.py:374`; `student_qa/regulations/search.py:115` | Có (đo được: quét biểu mẫu mất 0,52 s) | Deadline cho cả lượt; giảm `limit` |
| 33 | Hỏi đáp quy chế | Thấp | Đường trả lời mặc định không có telemetry; chỉ orchestrator (đang tắt) ghi trace | `student_qa/orchestrator.py:136` | Có (grep) | Ghi trace đã che PII trong `service.answer` |
| 34 | Hỏi đáp quy chế | Thấp | README nói chỉ mục "tự dựng lại khi input/ đổi", nhưng BM25 chỉ dựng một lần lúc import | `skills/README.md:10`; `student_qa/runtime_service.py:5` | Đọc code | Sửa README, hoặc reload theo mtime |
| 35 | Đăng ký học phần | Thấp | Bản nháp đã chốt không bao giờ hết hạn: sau nhiều ngày hoặc sau restart, gõ "tiếp tục" vẫn chạy `_prepare` mà không xác nhận lại (vẫn còn reCAPTCHA chặn) | `app/core/tasks/task_agent.py:241-243`; `academic_registration/task_registration.py:147` | Có | Giới hạn tuổi bản nháp đã chốt (ví dụ 30 phút) |
| 36 | Đăng ký học phần | Thấp | `task_switch` giữ nguyên `portal_phase`, nên chốt lại thì app đi thẳng vào `_submit` | `app/core/tasks/memory.py:36-38`; `academic_registration/task_registration.py:136-137` | Có | Xóa `portal_phase` và `portal_codes` khi switch |
| 37 | Đăng ký học phần | Thấp | Hủy lớp không được đánh dấu nguy hiểm (`danger=False`), trong khi xóa lịch thì có | `app/agent/confirmations.py:33-37` | Có | Bật `danger` và đổi nhãn thành "Xác nhận hủy lớp" |
| 38 | Đăng ký học phần | Thấp | Không tìm thấy nút "Hủy thay đổi" mà app vẫn báo "đã bấm Hủy thay đổi" | `academic_registration/qldt_portal.py:206-209`; `academic_registration/task_registration.py:169-170` | Giả thuyết | Trả về cờ `undone` |
| 39 | Đăng ký học phần | Thấp | Ghi chú từ bảng lớp dán vào hoặc OCR, và thông báo của cổng, được hiện với `links=None`, nên URL trong đó bấm được. Một phần F026 vẫn còn | `academic_registration/task_registration.py:169`, `:195`; `app/core/tasks/helpers.py:99-105` | Có | `links=[]` cho text đến từ bên ngoài |
| 40 | Đăng ký học phần | Thấp | Lớp TN bị ghép với một lớp chính khác với `Mã_lớp_kèm` của nó | `academic_registration/class_table.py:167-177`, `:230-239` | Có cho code. Quy tắc thật của cổng: giả thuyết | Ghép theo đúng `Mã_lớp_kèm` |
| 41 | Đăng ký học phần | Thấp | Cột `Trạng_thái` được đọc nhưng không dùng, nên lớp đã hủy vẫn chọn được | `academic_registration/timetable.py:122`; `academic_registration/class_table.py:226` | Có (dữ liệu giả) | Loại các trạng thái đóng hoặc hủy |
| 42 | Đăng ký học phần | Thấp | Chỉ đọc sheet đầu, không đọc `.xls`; thiếu header thì không báo gì, còn sinh viên lại được bảo "chưa có TKB" | `academic_registration/timetable.py:72-75`, `:107-110`; `academic_registration/task_registration.py:94-96` | Giả thuyết | Báo tên file và cột bị thiếu |
| 43 | Đăng ký học phần | Thấp | `_results` so chuỗi mà không chuẩn hóa NFC (trong khi `_notices` thì có) | `academic_registration/qldt_portal.py:164`, `:168-170` | Giả thuyết | Chuẩn hóa NFC trước khi so |
| 44 | Hồ sơ học tập | Thấp | Mã môn trong `facts` không được đối chiếu với lời sinh viên; `title` không hiện trong bản xem trước nhưng vẫn được lưu | `app/core/tasks/task_agent.py:214-225`; `study_profile/task_profile.py:49`; `study_profile/private_graph.py:250` | Có (lưu nhãn "Môn bịa" sau khi chốt) | Kiểm mã như cách đã làm với đăng ký; hiện title |
| 45 | Hồ sơ học tập | Thấp | Code chết: nút `enrollment`, `portal-confirmed`, `class_options` không được ghi ở đâu, nên chống đếm trùng tín chỉ không có tác dụng | `study_profile/private_graph.py:447`, `:531-533`, `:568`; `app/core/tasks/intents.py:738` | Có (grep) | Ghi `enrollment` sau khi đăng ký thành công, hoặc xóa |
| 46 | Hồ sơ học tập | Thấp | `index_document` gọi `schedule_table` của mixin lịch nhưng không khai báo `requires` | `study_profile/task_profile.py:43`; `study_profile/skill.py:6-16` | Đọc code | Thêm `requires` hoặc chuyển hàm về `task_helpers` |
| 47 | Hồ sơ học tập | Thấp | Điểm số được gửi tới model ngoài qua `recent`/`observations`; `redact_user_data` không che điểm. Không có log nào ghi điểm | `app/core/agent/runtime.py:86-89`; `app/core/tasks/intents.py:739`; `app/core/pii.py:56` | Đọc code + grep | Ghi rõ trong tài liệu; bỏ `data` khỏi `observations` |
| 48 | Soạn đơn | Thấp (lệch thiết kế) | Thiết kế là "chỉ soạn", nhưng code có đường gửi thật qua Gmail/Outlook. Đường này cần đủ 4 điều kiện: cờ `STUDENT_MAIL_SEND_ENABLED`, file OAuth client, tài khoản đã kết nối, bấm "Xác nhận gửi". 6 route mail luôn được mount. Hiện cờ tắt và chưa có token: tính năng đang bất hoạt | `student_requests/student_requests.py:170-172`; `app/core/settings.py:11`, `:36`; `student_requests/mail_send.py:93-95` | Có (cờ tắt: prepare, confirm, connect đều 403; 0 lời gọi HTTP) | Xem mục 6, câu hỏi 1. Nếu giữ "chỉ soạn": không mount các route gửi, hoặc gỡ hẳn |
| 49 | Soạn đơn | Thấp | Nonce nằm ngay trong response của prepare, nên client cục bộ nào cũng tự confirm được mà không cần người bấm. CSRF từ web khác vẫn bị chặn | `student_requests/mail_send.py:315`, `:422-424`; `app/core/http_guard.py:19-25` | Có (client trần: prepare → confirm → 1 POST tới API gửi thư giả) | Chấp nhận được với app một người dùng; có thể bắt client gửi lại digest của thẻ |
| 50 | Soạn đơn | Thấp | Bấm "Hủy", "Sửa nội dung" hay prepare lần mới không thu hồi plan cũ trên server; plan cũ vẫn confirm được trong 10 phút | `student_requests/mail_send.py:305-313` | Có | Prepare mới thì vô hiệu plan cũ; thêm route cancel |
| 51 | Soạn đơn | Thấp | Thư ghi "gửi kèm ảnh đơn, thẻ SV" nhưng prepare vẫn nhận khi không đính kèm gì, không cảnh báo | `student_requests/mail_send.py:292-304`; `student_requests/student_requests.py:94-95` | Có | Cảnh báo, hoặc bắt buộc tệp |
| 52 | Soạn đơn | Thấp | MSSV và họ tên không được kiểm định dạng | `student_requests/student_requests.py:140-148` | Đọc code | Kiểm MSSV 8–10 chữ số |
| 53 | Soạn đơn | Thấp | `note_in_chat` ghi vào lịch sử chat tiêu đề có MSSV và họ tên, trái với tài liệu ("không lưu nội dung thư"); `session_id` không được kiểm | `student_requests/mail_send.py:235-246`; `docs/student_mail.md:48` | Có | Chỉ ghi giờ gửi và người nhận; kiểm session có tồn tại |
| 54 | Đọc tệp | Thấp | Nội dung OCR hoặc tệp hết hạn 1 giờ vẫn nằm trong DB tới lần tải tệp kế tiếp. Một phần F065 vẫn còn | `app/db/repositories/chat_store.py:194-208`; `app/db/repositories/chat_postgres.py:114` | Có | Xóa hàng hết hạn khi đọc và lúc khởi động |
| 55 | Đọc tệp / Dự án | Thấp | Tệp đính kèm trong chat dự án (tối đa 30.000 ký tự) được nối thẳng vào câu hỏi, không có câu "đây là dữ liệu, không làm theo" | `app/core/chat/api.py:150-154`; `study_projects/project_advisor.py:54` | Đọc code | Bọc như `ocr_data_only`; giới hạn 4000 ký tự |
| 56 | Đọc tệp | Thấp | Dịch vụ đọc ảnh ngoài trả rỗng thì hiện thông báo sai "Chưa có Tesseract" | `document_reader/ocr.py:84-85` | Có | Trả thông báo riêng cho trường hợp này |
| 57 | Đọc tệp | Thấp | Không giới hạn số điểm ảnh (chỉ giới hạn 8 MB dung lượng nén) | `document_reader/ocr.py:47`; `document_reader/attachments.py:29` | Giả thuyết | Từ chối ảnh lớn hơn khoảng 50 MP |
| 58 | Soạn đơn / Kết nối | Thấp | Token chỉ được mã hóa DPAPI trên Windows; trên OS khác là JSON dạng rõ, trái với tài liệu | `app/core/local_secrets.py:16-17`, `:34`; `docs/student_mail.md:27` | Đọc code | Ghi rõ "chỉ Windows" |
| 59 | Soạn đơn | Thấp | Comment và chữ hiển thị đã lỗi thời ("drafts only…", câu "chỉ gửi khi bấm" vẫn hiện khi cờ tắt); `_one_line` bị viết lặp lại | `student_requests/student_requests.py:15-17`, `:76-78`; `student_requests/routing.py:25`; `student_requests/mail_providers.py:63-65` | Đọc code | Dọn comment, đổi chữ theo trạng thái cờ, gộp hàm |
| 60 | Engine | Thấp | Có 4 regex tiền tố lịch sự khác nhau; "Làm ơn…" và "Bạn ơi…" bị trượt | `app/core/routing_text.py:58`; `study_projects/routing.py:14`; `app/core/tasks/intents.py:230`, `:303` | Có | Dùng một PREFIX chung; thêm ca vào `evals/routing` |
| 61 | Skill mở rộng | Thấp | `requires_confirmation: true` được nhận nhưng không chỗ nào dùng | `custom_skills/skill_package.py:37` | Có | Từ chối giá trị `true` hoặc bỏ field |
| 62 | Skill mở rộng | Thấp | Thư mục đặt tay vào `user_skills/` bỏ qua bước duyệt và kiểm ID giữ chỗ, rồi tự bật; đọc reference không kiểm `is_relative_to` | `custom_skills/skills.py:65`, `:98-115`, `:207`; `custom_skills/skill_routes.py:67-69` | Có (đặt `student-qa/` vào được). Phần symlink: giả thuyết | Bỏ qua ID giữ chỗ; thư mục mới để tắt; resolve rồi kiểm đường dẫn |
| 63 | Dự án học tập | Thấp | Link trong tài liệu tải lên bấm được, kể cả link bị cài vào. Liên quan F026 | `study_projects/project_advisor.py:84` | Có | Hiện host, hoặc để dạng chữ với host lạ |
| 64 | Dự án học tập | Thấp | Bộ che PII chạy trên cả tài liệu dự án, nên số và tên tác giả trong giáo trình bị che | `study_projects/project_advisor.py:65` | Có | Chỉ che phần chữ của sinh viên |
| 65 | Engine (PII) | Thấp | Còn lọt: MSSV viết liền ("mssv20210001"), số tài khoản từ 13 chữ số trở lên | `app/core/pii.py:9` | Có | Sửa regex, thêm mẫu 13–19 chữ số |
| 66 | Engine | Thấp | Model intent trả JSON hỏng thì app gọi lại đúng model đó với đúng prompt đó và báo "AI đang chậm" | `app/core/tasks/task_agent.py:175-186`; `app/core/tasks/intents.py:741-744` | Có | Thử lại một lần, kèm lỗi validation |
| 67 | Skill mở rộng | Thấp | Skill được chọn tự động mà lỗi thì báo lỗi luôn, không quay về hỏi đáp quy chế | `app/core/chat/api.py:203-207`; `custom_skills/skills.py:222-224`, `:254` | Đọc code | Quay về nhánh quy chế |
| 68 | Engine (agent) | Thấp | `decide` của agent loop không có model dự phòng | `app/core/agent/runtime.py:47-51` | Đọc code | Dùng chung danh sách model dự phòng |
| 69 | Tài liệu | Thấp | `current_architecture.md` còn ghi shadow router, cờ `*_ENABLED`, "52 ngoại lệ import" (thực tế còn 2). Phần còn lại của F007 | `docs/current_architecture.md:33-38`, `:78-79` | Đọc code | Cập nhật tài liệu |
| 70 | Lịch (agent) | Thấp | Agent tìm giờ trống coi sự kiện cả ngày và sự kiện "rảnh" là bận, trong khi kiểm trùng thì bỏ qua chúng. Phần còn lại của F017 | `personal_calendar/agent_data.py:28-32`; `study_profile/private_graph.py:621-623` | Có | Dùng chung một bộ lọc |
| 71 | Lịch (Google) | Thấp | Tiêu đề sự kiện Google (người lạ đặt được qua lời mời) hiện với link bấm được; giờ hiện dạng ISO UTC thô | `personal_calendar/task_calendar.py:184-185`; `app/core/tasks/helpers.py:33-45` | Có | `links=[]`; đổi sang giờ Việt Nam |
| 72 | Lịch (Google) | Thấp | Sự kiện đã chốt vẫn gửi lên Google với `status: tentative` | `app/core/tasks/intents.py:117`; `connections/google_calendar.py:200-201` | Có | Mặc định `confirmed` |
| 73 | Kết nối (Google) | Thấp | Token bị thu hồi: mọi mục báo `failed`, file token vẫn giữ, chat bảo "tiếp tục" thay vì bảo kết nối lại | `connections/google_calendar.py:117-121`, `:251-253`; `personal_calendar/task_calendar.py:153-155` | Có | Bắt `RefreshError`/401, xóa token khi gặp `invalid_grant`, trả `need_google()` |
| 74 | Kết nối (Google) | Thấp | PATCH bị 412, rồi gõ "tiếp tục" là ghi đè thay đổi trên Google mà không hỏi | `connections/google_calendar.py:277-279` | Có | Coi 412 là `changed` và báo sinh viên |
| 75 | Kết nối (Telegram) | Thấp | Khi đang chờ ghép Telegram, gõ "2" bị hiểu là Telegram ID | `app/core/tasks/intents.py:636-639` | Có | Chỉ nhận số từ 5 chữ số trở lên |
| 76 | Lịch (Telegram) | Thấp | Lịch lặp có ngày đầu đã qua vẫn được nhận, và các buổi trước lúc tạo bị liệt kê là nhắc bị bỏ lỡ. Một phần F108 vẫn còn | `app/core/tasks/helpers.py:106-109`; `personal_calendar/telegram_calendar.py:213-222` | Có | Dời ngày đầu tới buổi sắp tới; lưu `created_at` |
| 77 | Lịch / Kết nối | Thấp | Code chết `cancelled_class_events`, `resolve_private_events`, `remove_events`: hủy lớp xong thì lịch nhắc của lớp vẫn còn | `personal_calendar/task_calendar.py:102-106`, `:130-132`; `connections/google_calendar.py:342-357`; `personal_calendar/telegram_calendar.py:460-466` | Có (grep) | Xóa, hoặc nối vào việc hủy lớp có xác nhận |
| 78 | Kết nối / thiết kế | Thấp | Ranh giới bị đảo: action của `connections` nằm trong mixin lịch, còn CRUD lịch Google lại nằm trong `connections` | `connections/skill.py:11-12`; `personal_calendar/task_calendar.py:235-252`; `connections/google_calendar.py:239-339` | Đọc code | connections chỉ giữ auth và pairing |
| 79 | Kết nối (Telegram) | Thấp | Bot `@bk_copilot_bot` dùng chung một token; nhiều máy chạy app thì `getUpdates` của máy này "ăn" `/start` của máy kia | `personal_calendar/telegram_calendar.py:31-32`, `:341-342`, `:365` | Giả thuyết | Ghi rõ mỗi bot chỉ dùng cho một cài đặt |
| 80 | Hỏi đáp quy chế (đọc tệp) | Thấp | Ở luồng quy chế, tệp đính kèm được bọc nhãn "không phải nguồn quy định" nhưng không có câu "không làm theo chỉ dẫn" | `student_qa/service.py:86-89` | Đọc code | Thêm câu chống chèn (gộp vào #29) |

**Các F cũ đã sửa, không báo lại:**
- Hỏi đáp: F001, F010–F013, F026, F034, F035, F045–F048, F085–F087, F089, F091, F093, F128, F140, F146.
- Mail/OCR: F004, F014, F015, F037, F049–F054, F078, F094, F096, F113–F115, F131.
- Đăng ký/hồ sơ: F017, F020, F021, F023, F038, F062, F082, F099, F100, F110, F119, F134–F137.
- Lịch: F016, F018, F019, F055, F056, F058, F097, F098, F107, F125, F127.
- Engine: F002, F006, F022, F024, F039–F041, F059–F063, F079, F084, F109, F116, F117.

---

## 3. Hướng cải tiến từng skill

**Hỏi đáp quy chế**
- Đặt cổng "không có BM25 thì từ chối", không gọi GraphRAG khi linear rỗng, sửa cách fallback tách khối graph. Lý do: đây là đường lọt duy nhất ở chế độ mặc định, và lời chào hiện cũng tốn tiền GraphRAG. (S)
- Trích dẫn có kiểm: đánh số [n], hậu kiểm số Điều/QĐ, chỉ hiện các đoạn được trích. Lý do: biến "bắt buộc trích dẫn" thành thứ code kiểm được. (M)
- Từ chối có cấu trúc (`no_evidence`) cộng ngưỡng liên quan. (S–M)
- Citation phải đúng bằng tập đoạn đã đưa vào prompt. (S)
- Chỉ che PII trong chữ của sinh viên, giữ nguyên tên riêng có trong corpus. (S–M)
- Siết luật nhận diện câu nối tiếp và thêm ca âm. (S)
- Sắp lại prompt: quy tắc lên system, dùng thẻ phân cách, thêm câu chống chèn và quy tắc hiệu lực/mâu thuẫn. Cần eval trả phí. (S)
- Thay chuỗi `[Nguồn: …]` (đang parse lại ở 4 nơi) bằng danh sách passage có cấu trúc. (M)
- Đặt deadline cho cả lượt và ghi trace ở đường mặc định. (S–M)

**Đăng ký học phần**
- Quét Bước 2 trước khi gửi; bấm "Hủy thay đổi" ở mọi nhánh dừng. (S–M)
- Lệnh hủy chỉ kết luận khi bảng kết quả đã hiện; khi `confirmation_closed` thì đọc kết quả trước khi báo. (S)
- Chuẩn hóa học kỳ ở Intent, dùng làm `term`, hiện trong bản xem trước. (S)
- Giới hạn tuổi bản nháp đã chốt; xóa `portal_phase` khi switch; bật `danger` cho hủy lớp. (S)
- Tính tín chỉ từ `Khối_lượng` và hiện tổng trong bản xem trước. (M)
- Thay test cần Chrome (`tests/registration/test_class_registration.py:129-140`) bằng trang giả thuần Python. (M)

**Hồ sơ học tập**
- Kiểm mã môn trong `facts`; hiện title trong bản xem trước. (S)
- Ghi `enrollment` sau khi đăng ký thành công, hoặc xóa code chết. (M)

**Lịch cá nhân và Kết nối**
- Chặn log httpx và che bí mật trong log. (S)
- Bản xem trước hiện mọi trường sẽ đi ra ngoài (ghi chú, phương thức nhắc, trạng thái). (S)
- Viết một hàm chuẩn hóa khoảng thời gian dùng chung: qua nửa đêm, cả ngày, transparent, múi giờ, lịch hỏng. (M)
- Gộp hai luồng Google và Telegram sau một interface provider (`task_calendar.py:107-204` so với `:355-475`). (M)
- Xử lý token bị thu hồi và lỗi 412 đúng cách; gỡ bản sao ma. (S–M)

**Soạn đơn, mail, đọc tệp**
- Không mount route gửi khi cờ tắt, hoặc gỡ hẳn (tùy quyết định ở mục 6). (S)
- Thu hồi plan cũ; cảnh báo khi thiếu tệp; kiểm MSSV. (S)
- Bọc tệp đính kèm ở chat dự án như dữ liệu; xóa tệp hết hạn. (S)
- Thêm action `form_open` để câu ngoài regex vẫn mở được thẻ. Cần eval trả phí. (M)

**Engine, skill mở rộng, dự án, workflow**
- Để system prompt cố định (chuyển `now` sang phía user). (S, cần eval)
- Gộp việc chọn user skill vào prompt intent, bỏ một lần gọi model nối tiếp. (M)
- Từ chốt/hủy khi không có bản nháp thì coi là hội thoại. (S)
- Gom các regex tiền tố lịch sự về một chỗ. (S)
- `TaskAction` tự khai báo `fields` và `snapshot_keys`. Hiện thêm một skill phải sửa từ 5 tới khoảng 12 chỗ. (L)
- Câu hỏi quy chế trong dự án và trong user skill phải đi qua student-qa. (S–M)
- Một hàm hash gói dùng chung; lọc theo `activation`/IDF. (S)
- Cô lập test: `SKILL_ROOT`, `mail_providers.ROOT`, file token Telegram và Google; chặn socket. (S)
- `app/agent/approvals.py:30-126` (state machine `PendingAction`) không được runtime dùng. Chủ dự án yêu cầu giữ file này, nên nếu giữ thì nên nối vào hoặc ghi rõ là dự phòng. (S)

---

## 4. Ý tưởng phát triển thêm

### Nâng cấp skill hiện có

| Ý tưởng | Giá trị cho sinh viên | Độ khó | Rủi ro | Dữ liệu cần |
|---|---|---|---|---|
| Trích dẫn có kiểm [n] cộng hậu kiểm Điều/QĐ | Cao: tin được câu trả lời | M | Model không tuân định dạng; stream phải giữ lại đến khi kiểm xong | `evals/regulations/real.jsonl` (eval trả phí) |
| Từ chối có cấu trúc kèm ngưỡng | Cao: không còn "trả lời cho có" | S–M | Từ chối nhầm câu gõ lóng | Bộ câu ngoài phạm vi có nhãn (cần tạo) |
| Chọn ngữ cảnh theo hiệu lực và khóa | Trung bình–cao | M | Thấp | Frontmatter validity/supersedes đã có |
| Nêu mâu thuẫn giữa hai nguồn kèm ngày ban hành | Trung bình | M | Báo nhầm | Corpus hiện có |
| Lập kế hoạch đăng ký: tổ hợp lớp không trùng giờ, đã xét tiên quyết và giới hạn tín chỉ | Cao trong đợt đăng ký | M | Tiên quyết do sinh viên tự khai, chỉ là lời khuyên | `data/tkb/`, private_graph |
| Đổi lớp trong một lần gửi (hủy A, đăng ký B) | Cao trong đợt điều chỉnh | M | Thành công một phần | TKB |
| Sau khi đăng ký thành công, ghi vào hồ sơ và tạo lịch học theo tuần (có xác nhận) | Cao | M | Ngày bắt đầu tuần 1 sai | Lịch năm học trong corpus |
| Nút "Vẫn thêm dù trùng" (xác nhận lần hai) | Trung bình | S | Thấp | — |
| Tải thư dạng `.eml` có kèm tệp (sinh viên tự gửi bằng ứng dụng mail của mình) | Cao, đúng tinh thần "chỉ soạn" | S–M | Thấp | — |
| Điền sẵn MSSV và họ tên từ hồ sơ | Trung bình | M | Hồ sơ cũ thì điền sai | private_graph |
| Hiện ngày cập nhật bảng thủ tục và cảnh báo khi bảng cũ | Trung bình | S | Thấp | `meta.json` (`retrieved_on`) |
| Đồng bộ Google hai chiều nhẹ (gỡ bản sao ma, phát hiện sửa) | Trung bình | M | Ghi đè dữ liệu local | `syncToken`/`updatedMin` |
| Cache câu trả lời theo (câu hỏi chuẩn hóa, revision corpus) | Giảm chi phí | M | Câu phụ thuộc khóa | Log câu hỏi |

### Skill mới

| Skill | Giá trị cho sinh viên | Độ khó | Rủi ro | Dữ liệu cần |
|---|---|---|---|---|
| Mô phỏng CPA/GPA và cảnh báo học tập (tính bằng code, trích Điều của QĐ 5445) | Cao | S–M | Thấp nếu luôn trích nguồn | Bảng điểm trong private_graph; QĐ 5445 đã có trong corpus |
| Kiểm tra tiến độ tốt nghiệp theo CTĐT | Cao | M–L | Dữ liệu CTĐT sai lệch | Bảng CTĐT (corpus đã có một phần) |
| Kế hoạch ôn thi từ lịch thi cộng giờ trống, tạo bản nháp lịch | Cao | M–L | Lịch thi sai thì kế hoạch sai; vẫn phải chốt | Lịch thi chính thức theo kỳ |
| Checklist thủ tục và nhắc hạn học vụ (học phí, đăng ký) | Trung bình–cao | S–M | Hạn đổi mà corpus chưa cập nhật | Bảng thủ tục Ban Đào tạo; trường `expires_on` (F095) |
| Bản tin tuần trên Telegram (người dùng tự bật) | Trung bình | S–M | Spam, cần nút tắt | Lịch local |
| Flashcard/quiz từ tài liệu dự án (mỗi thẻ dẫn đoạn nguồn) | Trung bình | M | Bịa nội dung | Tài liệu dự án |

Không nên làm: theo dõi chỗ trống bằng cách hỏi cổng QLĐT liên tục, vì vướng reCAPTCHA, tạo tải cho cổng và có rủi ro vi phạm điều khoản.

---

## 5. Lộ trình đề xuất

**Đợt 1: làm ngay (khoảng 1 tuần, phần lớn công S)**
- #1: cổng linear và fallback graph.
- #2: quét Bước 2, "Hủy thay đổi".
- #4: chặn log httpx.
- #12, #13: báo đúng kết quả hủy lớp và `confirmation_closed`.
- #14, #15: chuẩn hóa học kỳ.
- #22: cô lập test và chặn socket.
- #23: hiện `notes` trong bản xem trước.
- #6: citation bằng đúng các đoạn trong context.
- #35, #36, #37: an toàn bản nháp đăng ký.
- Quyết định về đường gửi mail (#48).

**Đợt 2: tháng tới**
- #3: trích dẫn có kiểm [n] (cần eval trả phí).
- #5: từ chối có cấu trúc.
- #7, #8: PII và câu nối tiếp.
- #9, #10: user skill và chat dự án phải đi qua student-qa.
- #11: hiệu lực văn bản.
- #17, #20: bớt lần gọi model, prompt cache được.
- #18, #19: từ chốt khi không có bản nháp, action cho skill chỉ có keyword.
- #24–#28: chuẩn hóa thời gian, lịch hỏng, bản sao ma, "vẫn thêm".
- #29: sắp lại prompt.
- Các mục Thấp có công S.
- Ý tưởng: `.eml`, mô phỏng CPA/GPA, nút "Vẫn thêm".

**Đợt 3: về sau**
- #21: engine theo khai báo (L).
- Gộp provider lịch (M).
- Tách ranh giới connections (#78).
- Đồng bộ Google hai chiều.
- Lập kế hoạch đăng ký, đổi lớp, ghi lớp vào hồ sơ và lịch.
- Tiến độ tốt nghiệp, kế hoạch ôn thi, cache câu trả lời.
- Các mục Thấp còn lại.

---

## 6. Câu hỏi còn mở

1. **Đường gửi mail thật (#48):** thiết kế là "chỉ soạn, không gửi", nhưng code có prepare → confirm qua Gmail/Outlook sau cờ (đang tắt). Có ba lựa chọn: (a) gỡ hẳn và thay bằng tải `.eml`; (b) giữ code nhưng không mount route khi cờ tắt; (c) giữ nguyên như hiện nay. Cần chủ dự án chọn.
2. **Tài liệu openclaw:** không có `../openclaw/docs/tools/skills.md`. Nếu muốn so sánh thiết kế skill/tool thì cần đường dẫn đúng.
3. **Hành vi thật của cổng QLĐT:** lỗi #2 được kiểm trên mock trong repo. Cổng thật có gửi mọi dòng "Đã chọn" và "Yêu cầu hủy" không? Có hiện danh sách ở hộp cuối không? Cần chủ dự án xác nhận trong đợt đăng ký tới (không chạy tự động).
4. **Chặn hay chỉ cảnh báo:** tiên quyết hiện chỉ là lời khuyên, còn trùng giờ thì chặn cứng. Chủ dự án muốn mức nào cho từng loại?
5. **Đổi prompt intent và prompt advisory:** #3, #11, #19, #20, #29 đổi golden prompt và cần eval trả phí. Chủ dự án duyệt thời điểm và ngân sách.
6. **Dữ liệu điểm gửi tới model ngoài (#47):** có chấp nhận không, hay chỉ gửi những field cần thiết?
7. **GraphRAG cho câu không có BM25:** sau khi sửa #1, có nên bỏ hẳn GraphRAG ở chế độ `auto` khi linear rỗng (tiết kiệm phí), hay vẫn chạy để ghi log phân tích?

---

*Kiểm chứng của review:* pytest toàn bộ được 1498 passed và 391 subtests passed. 5 subagent, mỗi agent phụ trách một nhóm skill, chạy các script cách ly và một số test module. Mình chạy lại các script của #1, #2, #3, #4. Sau review, `git status` chỉ thêm file này (`.claude/` và `CLAUDE.md` đã chưa track từ trước).
