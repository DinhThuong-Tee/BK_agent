# Kế hoạch cải thiện BK-Copilot

> Các lệnh `/` cũ trừ `/hoi` đã bỏ ngày 2026-12-11; trong file này chúng được ghi bằng tên mô tả («lệnh TKB», «lệnh tiến độ», «lệnh gọi skill»…).

## Context

BK-Copilot hiện có 10 skill. Chúng chạy được, nhưng có ba vấn đề chung.

**Thêm một skill mới rất tốn công.** Phải sửa tới khoảng 15 chỗ:
- một nhánh `if` viết tay trong `chat_api.chat`;
- `builtin_skills.py`, `registry.py`, `intent_prompt.txt`;
- hai cờ `*_ENABLED`;
- `trusted_skill_router`;
- `EXPECTED_ROUTES`;
- chuỗi `if` trong `chat.js`.

**Mỗi câu hỏi tốn nhiều lần gọi model, và người dùng chờ lâu.** Một câu hỏi quy chế bình thường gọi model intent, rồi model chọn user skill (vì skill mẫu `study-plan` đang bật), rồi model trả lời. Câu hỏi không phân loại được còn bị đẩy sang GraphRAG, mất khoảng 20–45 giây. Thêm vào đó, một khóa toàn cục `task_lock` giữ suốt các cuộc gọi mạng, nên một tác vụ chậm làm mọi việc khác phải đứng chờ.

**Có vài lỗi đụng tới an toàn và trải nghiệm.**
- Xóa lịch Google không có bước xác nhận.
- Bộ định tuyến keyword hiểu "đón em", "dọn phòng", "đơn giản" thành yêu cầu soạn đơn.
- Gõ "Chốt." có dấu chấm thì không được nhận là xác nhận.
- Giao diện: nút "Cuộc trò chuyện mới" ở các trang khác chỉ mở lại cuộc cũ; tải lịch sử thì chạy lại mọi thẻ; lỗi hiện bằng tiếng Anh.

**Các quyết định bạn đã chốt:**
- Chạy local cho một người dùng; không làm đăng nhập.
- Làm lại lớp skill **trong một đợt**: một bản khai báo cho mỗi skill, một điểm đăng ký.
- Giao diện chuyển sang **React + Vite + TypeScript**.
- **Không xóa** DeepAgents, đường PostgreSQL, `approvals.py` và `contracts/*`. Chỉ thay lớp skill tin cậy cũ. (`copilot_tools.py` đã xóa ngày 2026-11-19 theo review: mã chết chứa đường ghi Google bỏ qua bước xác nhận.)
- Xóa lịch Google **phải có bước xác nhận**.

**Tiền đề:** nhánh `feat/student-mail-send` (gửi mail) được commit hoặc merge **trước** mọi việc dưới đây.

**Ký hiệu dùng trong kế hoạch:**
- Ưu tiên: **C** = cao, **TB** = trung bình, **T** = thấp.
- Độ khó: **S** ≤ nửa ngày, **M** 1–2 ngày, **L** 3 ngày trở lên.

---

## 1. Đánh giá các skill hiện có

### 1.0 Thang độ hoàn thiện của một skill

Mỗi skill được chấm theo thang 6 bậc dưới đây. Bậc 5 là mức tối đa một skill có thể đạt.

| Bậc | Skill làm được gì |
|---|---|
| 0 | Chỉ trả lời bằng chữ, không có nguồn |
| 1 | Trả lời có trích dẫn hoặc dữ liệu thật; có test đơn vị |
| 2 | Tạo bản nháp → hỏi xác nhận → mới thực hiện; dùng lại an toàn (idempotent) và có receipt |
| 3 | Có giao diện riêng (thẻ, nút Xác nhận/Hủy), có eval định tuyến, xử lý lỗi bằng tiếng Việt |
| 4 | Đọc và ghi dữ liệu cá nhân, liên kết với skill khác (lịch ↔ hồ sơ ↔ đăng ký), chủ động nhắc |
| 5 | Tự theo dõi nguồn chính thức, cảnh báo khi quy định đổi, đo chất lượng liên tục bằng eval có holdout |

**Lợi khi đẩy lên bậc 4–5:**
- Sinh viên làm trọn một việc trong chat thay vì chỉ được hướng dẫn.
- Dữ liệu dùng chung giữa các skill giúp tránh lỗi như trùng lịch hay thiếu tiên quyết.

**Hại khi đẩy lên bậc 4–5:**
- Có nhiều thao tác gây tác động thật hơn: gửi mail, đăng ký lớp, xóa lịch. Mỗi thao tác cần một bước xác nhận và test riêng.
- Phụ thuộc cổng QLĐT và Google, vốn có thể đổi bất cứ lúc nào.
- Tốn thêm chi phí model và eval có trả phí.
- Dữ liệu cá nhân lưu local cần mã hóa.

Mục tiêu hợp lý cho dự án chạy local: **mọi skill đạt bậc 3; lịch, đăng ký và hồ sơ đạt bậc 4; hỏi đáp quy chế đạt bậc 5.**

### 1.1 student-qa (hỏi đáp quy chế) · hiện ở bậc 4, mục tiêu bậc 5

**Đang làm tốt:**
- Truy hồi BM25 + E5 gộp RRF; ẩn dữ liệu cá nhân (PII) trước khi gọi model.
- Có model dự phòng; nếu model lỗi thì vẫn trả bằng chứng.
- Đánh dấu nội dung từ GraphRAG là chưa đối chiếu.
- Hơn 25 file test và có eval.

**Thiếu:**
- Không phát hiện được văn bản nguồn trên hust.edu.vn đã thay đổi.
- `holdout_v2.jsonl` đang rỗng.

**Lỗi và đề xuất sửa:**

| # | Đề xuất | File | Ưu tiên | Độ khó |
|---|---|---|---|---|
| Q1 | Câu hỏi không phân loại được hiện mặc định chuyển sang HYBRID, tức gọi GraphRAG trả phí và mất 20–45 giây. Đổi mặc định thành LINEAR; chỉ dùng GraphRAG khi có tín hiệu rõ. Đo lại bằng eval miễn phí (không bật `--with-model`) trước khi đổi. | `student_qa/regulations/routing.py:195-224` | C | S |
| Q2 | Không gọi model khi truy hồi rỗng. Hiện model được gọi rồi câu trả lời bị bỏ đi để trả 404. | `student_qa/service.py:153-164`, `chat_api.py:269` | C | S |
| Q3 | Không gửi dòng stderr của GraphRAG ra client vì có thể lộ đường dẫn. Thay bằng thông báo tiếng Việt cố định và ghi log. | `regulations/retrieval.py:287-289` | TB | S |
| Q4 | Thêm `--` trước câu hỏi khi gọi CLI GraphRAG, để câu hỏi bắt đầu bằng `-` không bị hiểu là cờ. | `retrieval.py:275` | T | S |
| Q5 | Orchestrator vẫn giữ nhưng sửa lỗi lấy trích dẫn của lượt trước: chỉ xét ToolMessage sau `turn_start`. | `student_qa/orchestrator.py:278-297` | T | S |
| Q6 | Viết khoảng 40 câu holdout thật vào `evals/routing/holdout_v2.jsonl`. | `evals/routing/` | TB | S |

### 1.2 personal-calendar (lịch và nhắc) · hiện ở bậc 4

**Đang làm tốt:**
- Thêm hoặc sửa lịch đều xem trước, kiểm tra trùng, rồi chờ "chốt".
- Id ổn định (uuid5); xóa lịch Telegram có snapshot và chờ xác nhận.
- Nhắc lịch được claim bền vững, không gửi trùng.
- Có test rất dày.

**Thiếu:** chưa sửa được sự kiện Google; tính năng xem lại tình trạng gửi Telegram đang tắt.

**Lỗi và đề xuất sửa:**

| # | Đề xuất | File | Ưu tiên | Độ khó |
|---|---|---|---|---|
| L1 | **Xóa lịch Google phải có bước xác nhận**: hiện danh sách sự kiện, chờ "chốt" hoặc nút Xác nhận. Sửa test đang mong đợi xóa ngay và thêm test cho trường hợp một kết quả, xác nhận lặp lại, và xóa lỗi một phần. | `personal_calendar/task_calendar.py:186-198`, `tests/chat/test_chat_tasks.py:248-258` | **C** | S |
| L2 | `explicit_control` chấp nhận dấu câu và từ đệm: "Chốt.", "chốt nhé", "ok!". Thêm ca eval trước khi sửa. | `core/task_intents.py:24-38`, `evals/routing/*.jsonl` | **C** | S |
| L3 | Lưu sự kiện Telegram và ghi vào đồ thị hồ sơ chưa nguyên tử: khi đồ thị báo `FactConflict`, sự kiện đã lưu nhưng chat lại báo "không rõ". Cần kiểm tra xung đột trước rồi mới commit. | `telegram_calendar.py:400-412`, `private_graph.py:251` | TB | M |
| L4 | Không giữ `google_calendar.lock` trong lúc gọi mạng nhiều lần (mỗi lần N×20 giây). | `connections/google_calendar.py:209-291` | T | S |

### 1.3 connections (kết nối Google và Telegram) · bậc 3

**Đang làm tốt:**
- OAuth dùng PKCE, so sánh state bằng `compare_digest`, token mã hóa bằng DPAPI.
- Ghép Telegram dùng mã dùng một lần; từ chối khi người dùng dán token bot vào chat.

**Đề xuất sửa:**

| # | Đề xuất | File | Ưu tiên | Độ khó |
|---|---|---|---|---|
| K1 | Mở app bằng `http://localhost:8000` thì mọi POST bị 403. Gộp kiểm tra origin về một hàm chấp nhận cả `127.0.0.1` và `localhost`. Riêng hai endpoint OAuth `connect` vẫn yêu cầu host `127.0.0.1`. | `google_calendar.py:34-44`, `mail_send.py:83-92` → `core/http_guard.py` | C | S |
| K2 | Lỗi mạng lúc làm mới token hiện bị báo thành "chưa kết nối". Tách thành hai thông báo: "mất mạng" và "hết hạn". | `google_calendar.py:120-121` | TB | S |
| K3 | Trang Connections hiển thị cả trạng thái hộp thư (Gmail/Outlook) và một bước chẩn đoán chỉ đọc. | `app/web` → React | T | S |

### 1.4 academic-registration (đăng ký lớp) · bậc 4

**Đang làm tốt:**
- Mã học phần và mã lớp phải xuất hiện trong dữ liệu người dùng đưa vào (chống bịa).
- Kiểm tra đúng học kỳ trên cổng; mỗi phần tử trên cổng phải tìm thấy đúng một lần.
- App không tự giải reCAPTCHA; nếu lỗi sau khi xác nhận thì không tự gửi lại.

**Thiếu:**
- `data/tkb/` rỗng và `timetable.load()` lấy file mới nhất theo thời gian sửa, không kiểm tra học kỳ.
- Đăng ký học phần mới chỉ là checklist.
- Không phát hiện được trùng giữa lớp tính theo tiết và lớp tính theo giờ.

**Đề xuất sửa:**

| # | Đề xuất | File | Ưu tiên | Độ khó |
|---|---|---|---|---|
| R1 | Khi hủy lớp, nếu không thấy dòng lớp trong bảng kết quả thì hiện đang báo "đã hủy". Phải báo "không xác định" thay vì thành công. | `academic_registration/qldt_portal.py:211-212` | **C** | S |
| R2 | Cổng QLĐT có khóa riêng (không chặn, trả lời "đang bận"), thay cho `task_lock` toàn cục. Thêm timeout cho `.result()`. | `qldt_portal.py:44` | C | S |
| R3 | `timetable.load()` chọn file theo học kỳ ghi trong tên hoặc nội dung file, không theo thời gian sửa. Báo rõ khi chưa có TKB của kỳ. | `timetable.py:135-147` | TB | S |
| R4 | Phát hiện trùng giữa lớp tính theo tiết và lớp tính theo giờ, dựa trên bảng quy đổi tiết sang giờ của trường. | `class_table.py:122`, `timetable.py:104` | TB | M |

### 1.5 study-profile (hồ sơ học tập) · bậc 3

**Đang làm tốt:** xác nhận trước khi ghi; `FactConflict` với lựa chọn "chốt thay thế"; lịch sử phiên bản và nguồn của từng dữ kiện; trả `insufficient_data` khi thiếu dữ liệu.

**Thiếu:** không có cách xóa dữ kiện qua chat hay API, dù `remove_course`/`remove_class` đã có sẵn.

**Đề xuất sửa:**

| # | Đề xuất | File | Ưu tiên | Độ khó |
|---|---|---|---|---|
| P1 | Thêm tác vụ "xóa môn/lớp khỏi hồ sơ" có bước xác nhận, dùng `remove_course`, `remove_class`, `deletion_targets`. | `study_profile/private_graph.py:331-383` | TB | S |
| P2 | Ghi đồ thị trong **một** transaction, thay vì mở connection và commit cho từng `upsert`/`edge`. | `private_graph.py:85-243` | TB | M |
| P3 | Đường đọc không được ghi: tính cạnh `SẮP_ĐẾN_HẠN` lúc truy vấn chứ không xóa rồi chèn lại. Escape ký tự `%` và `_` trong LIKE. | `private_graph.py:618-644` | T | S |
| P4 | Truyền học kỳ cho `profile_notes` để kiểm tra giới hạn tín chỉ chạy được. | `task_registration.py:194` | T | S |

### 1.6 student-requests (soạn đơn và gửi mail) · bậc 3

**Đang làm tốt:**
- Client không tự đặt được người nhận, tiêu đề hay nội dung; người nhận nằm trong allowlist `@hust.edu.vn` lấy từ bảng thủ tục.
- Kế hoạch gửi dùng một lần, có nonce và TTL; kiểm tra magic byte của tệp đính kèm.
- Mẫu đơn nào thiếu dữ liệu thì bị ẩn kèm lý do.

**Lỗi và đề xuất sửa:**

| # | Đề xuất | File | Ưu tiên | Độ khó |
|---|---|---|---|---|
| D1 | **Định tuyến nhầm "đón/dọn/đơn giản"** thành soạn đơn. Thêm 4 ca vào `evals/routing/keyword_cases.jsonl` trước, sau đó sửa regex chạy trên chữ đã bỏ dấu. Khi cụm `can/muon/xin … don` bị gấp về chữ không dấu, dùng câu gốc còn dấu để phân biệt *đơn*, *đón*, *dọn*. | `student_requests/student_requests.py:27-49` | **C** | S |
| D2 | Giữ chỗ digest chống gửi trùng **trước** khi gửi; trả lại suất rate-limit khi gửi lỗi rõ ràng; kiểm tra `access_token` thiếu thay vì để `KeyError` gây 500. | `mail_send.py:339-348`, `mail_providers.py:280` | C | S |
| D3 | YAML mẫu đơn hỏng thì hiện mọi tin "soạn đơn" trả 500. Bắt lỗi và trả thông báo tiếng Việt. | `procedures.py:173-184,307` | TB | S |
| D4 | Câu mô tả "không tự gửi email" đã lỗi thời, cần sửa. Ghi kết quả gửi mail vào lịch sử phiên chat. | `builtin_skills.py:34` (sau tái cấu trúc là `skill.py`), `mail_send.py` | T | S |

### 1.7 study-projects (dự án học tập) · bậc 2

**Đang làm tốt:** giới hạn dung lượng upload khi đang stream, chặn ZIP bomb trong file Office, ẩn PII, tách phiên chat của dự án khỏi chat thường.

**Thiếu:** không xóa được dự án (dù router nhận câu "xóa dự án"); truy hồi chỉ đếm từ trùng.

**Đề xuất sửa:**

| # | Đề xuất | File | Ưu tiên | Độ khó |
|---|---|---|---|---|
| J1 | Gọi model với ngân sách advisory: 4000 token, 60 giây, có model dự phòng. Ở mức 1600 token hiện tại, model có thể trả rỗng (CLAUDE.md đã ghi). | `study_projects/project_advisor.py:58-66` | **C** | S |
| J2 | Thêm API và nút xóa dự án, có xác nhận. | `project_routes.py`, `db/repositories/project_store.py` | TB | S |
| J3 | Truy hồi tài liệu dự án: dùng lại BM25 sẵn có của student-qa và sửa lỗi gấp chữ không đổi `đ→d`. | `project_documents.py:105,196-227` | TB | M |

### 1.8 custom-skills (skill tự tải lên) · bậc 2

**Đang làm tốt:** kiểm tra ZIP chặt (kích thước, số file, symlink, `..`); chỉ cho phép capability `advisory`; có duyệt trước khi xuất bản; dành riêng các id hệ thống.

**Lỗi và đề xuất sửa:**

| # | Đề xuất | File | Ưu tiên | Độ khó |
|---|---|---|---|---|
| U1 | **Không gọi model chọn skill trước mọi câu hỏi.** Gộp việc chọn user skill vào lời gọi intent, hoặc chỉ chọn khi có tín hiệu rõ. Tạm thời tắt skill mẫu `study-plan`. | `chat_api.py:232-239`, `custom_skills/skill_router.py` | **C** | M |
| U2 | `sync_folders` tự đăng ký thư mục làm `published` mà không kiểm tra id dành riêng. Thêm kiểm tra `reserved_ids`. | `custom_skills/skills.py:93-110` | C | S |
| U3 | `safe_path` chặn thêm tên thiết bị Windows (`CON`, `NUL`…) và tên file chỉ khác nhau chữ hoa/thường. | `skill_package.py:52-60` | T | S |
| U4 | Ngân sách model giống J1. | `skills.py:190-192` | TB | S |

### 1.9 document-reader (đọc tệp đính kèm) · bậc 1

**Lỗi và đề xuất sửa:**

| # | Đề xuất | File | Ưu tiên | Độ khó |
|---|---|---|---|---|
| R5 | Nội dung tệp đính kèm hiện **không** được đưa vào câu hỏi quy chế, nhưng badge "document-reader" vẫn hiện. Cần đưa nội dung tệp (đã cắt ngắn và ẩn PII) vào ngữ cảnh, và chỉ gắn badge khi tệp thực sự được dùng. | `chat_api.py:231,267-273`, `chat_tasks.py:121,248-254` | C | M |
| R6 | Khi OCR rơi về vision API, hỏi người dùng trước khi gửi ảnh ra ngoài, hoặc ghi rõ trong giao diện. | `document_reader/ocr.py:76-88` | TB | S |
| R7 | Thêm test OCR dùng ảnh mẫu, không gọi API. | `tests/` | T | S |

### 1.10 student-workflows (xác nhận, hủy, tiếp tục) · bậc 2

Skill này không có thư mục riêng; nó nằm trong `core/chat_tasks.py`. Trong đợt tái cấu trúc ở mục 2, nó trở thành **bộ máy tác vụ (task engine)** dùng chung. Vòng lặp agent 90 giây không còn giữ khóa toàn cục.

---

## 2. Cấu trúc code: làm lại lớp skill trong một đợt

**Hiện trạng:**
- Định tuyến là chuỗi `if` dài 200 dòng trong `chat_api.chat`. Mỗi nhánh lặp lại khoảng 30 dòng giống nhau (receipt, cờ, `run_builtin`, `remind_pending`, `remember_advisory`, shadow).
- Có hai không gian id: `student-qa` ↔ `regulations-qa`, `student-requests` ↔ `student-forms`, `personal-calendar` ↔ `schedule-reminder`.
- Có ba schema manifest khác nhau.
- `handler.py` và `SKILL.md` không dùng tới khi chạy; 10 cờ luôn tắt.
- Có 5 cơ chế xác nhận riêng và 7 chỗ tự tạo client `OpenAI(...)`.

### 2.1 Hợp đồng skill thống nhất · C · L

- **File mới `app/core/skills/api.py`** gồm các dataclass `Skill`, `Route(stage, order, match, handle)`, `TaskAction(name, prompt_line, run, effect, confirm)`, `ConfirmPolicy`, `Turn`, `Match`. `Stage` có các mức: EXPLICIT, SCOPE, PENDING, KEYWORD, TASK, CLASSIFIED, ORCHESTRATOR, FALLBACK.
- **Mỗi thư mục skill có `skill.py`** chứa `SKILL = Skill(...)`. Bộ so khớp keyword nằm trong `routing.py`, các tác vụ trong `actions.py` (tách từ các mixin trong `chat_tasks`).
- **`skills/registry.py` viết lại** thành một tuple gồm 10 skill. Registry cung cấp: `get`, `routes`, `action`, `intent_catalog`, `routers`, `reserved_ids`, và `validate()` chạy lúc nạp để kiểm tra `(stage, order)` không trùng nhau.
- **Chỉ dùng một bộ id**, là id catalogue (`student-qa`…). Ba id cũ đưa vào `RESERVED_LEGACY_IDS` để không skill ZIP nào chiếm được.
- **Xóa:** 5 file `skill.yaml`, 5 `SKILL.md` của builtin (giữ `student_qa/deepagents/SKILL.md`), 5 `handler.py`, các lớp `Trusted*Manifest`, `builtin_skills.py`, `agent/trusted_skill_router.py`, `trusted_skill_shadow.py`, và 11 cờ (`*_ENABLED`, `*_PATH_ENABLED`, `SKILL_ROUTER_ENABLED`). Các công tắc thật vẫn giữ: gửi mail, orchestrator, Telegram visibility.
- **Skill ZIP** vẫn dùng `skill_package.SkillManifest`. Cả builtin lẫn ZIP đều được chuyển thành một `SkillCard` trong `app/schemas.py`, dùng chung cho `GET /v1/skills` và bộ phân loại.

**Thêm một skill sau đợt này:** tạo một thư mục, thêm một dòng vào `registry.py`, thêm ca eval định tuyến, và một component thẻ trong `web/src/skills/<skill>/` nếu skill có thẻ.

### 2.2 Dispatcher thay chuỗi `if` · C · L

File mới `app/core/chat/dispatcher.py`. `chat_api.chat` chỉ còn: kiểm tra guard → dựng `Services` từ biến toàn cục của module (để khoảng 100 lệnh `patch.object(chat_api, …)` hiện có vẫn chạy) → gọi `dispatcher.run`.

**Thứ tự ưu tiên được khai báo dưới dạng dữ liệu:**

| Stage | Nội dung |
|---|---|
| EXPLICIT | lệnh gọi skill |
| SCOPE | dự án; phiên đã gắn dự án thì trả 409 |
| PENDING | đang có tác vụ chờ |
| KEYWORD | 4 bộ so khớp tách từ `management_skill`, đúng thứ tự cũ, cộng `requested_template` |
| TASK | bộ máy tác vụ |
| CLASSIFIED | user skill |
| ORCHESTRATOR | giữ lại, sau cờ |
| FALLBACK | student-qa |

**Các bước dùng chung viết một lần:**
1. Chặn token và mật khẩu cho **mọi** route (hiện chỉ có trong TaskAgent).
2. Claim receipt.
3. Gắn badge skill; badge document-reader chỉ khi tệp thực sự được dùng.
4. `remind_pending`, `remember_advisory`.
5. Ghi một dòng log định tuyến.

**`_execute_task_action` (`chat_tasks.py:268-388`)** chuyển thành tra bảng `registry.action(name)`. Action không có trong bảng thì báo "chưa hỗ trợ", không còn rơi vào `registration`. `Intent.action` thành `str` được kiểm tra hợp lệ. Danh sách action trong `intent_prompt.txt` sinh từ `prompt_line`. Một golden test bảo đảm prompt sinh ra giống từng byte với bản cũ.

**`scripts/eval_routing_keywords.py`** dùng `dispatcher.keyword_label`, tức đo trên bảng định tuyến thật thay vì một bản sao viết tay.

### 2.3 Bớt lời gọi model và bỏ khóa toàn cục · C · M

- **Cổng keyword `core/task_gate.py`.** Bỏ qua model intent khi: không có tác vụ chờ, không có tệp đính kèm, `is_task` sai, và câu là câu hỏi. Chỉ bật sau khi eval cho thấy số lần bỏ qua sai bằng 0.
- **Chọn user skill trong cùng lời gọi intent.** Đổi prompt cần chạy eval trả phí, nên **chờ bạn cho phép**.
- **Thay `task_lock`** bằng khóa theo từng phiên trong engine, cộng khóa riêng của cổng QLĐT (R2). Google, Telegram và mail đã có khóa riêng.
- **Cache** `enabled_skill_metadata()` và dùng lại client model.

### 2.4 Một cơ chế xác nhận và một schema action · C · M

- **`app/agent/confirmations.py`** xây trên `agent/approvals.py`, tức dùng lại module đang để không thay vì xóa. Các hàm: `propose`, `approve`, `reject`, `begin`, `finish`. Có hai kho:
  - `SessionStore` lưu trong session state, nên chạy được cả với SQLite lẫn Postgres;
  - `MemoryStore` lưu trong RAM, có nonce, dành cho mail.
- **Phạm vi áp dụng:**
  - lưu và xóa lịch (Telegram và **Google**, xem L1);
  - nộp đăng ký lớp;
  - ghi và xóa hồ sơ; "chốt thay thế" là một đề xuất mới có hash khác;
  - gửi mail: không cho xác nhận bằng cách gõ chữ, và vẫn dùng endpoint riêng như hiện nay.
- **Schema action** trong `app/schemas.py` là union có discriminator `type`. Giữ nguyên các chuỗi `type` cũ để transcript đã lưu vẫn đọc được. Thêm `ConfirmDraft` với các trường `draft_id`, `expires_at`, `draft_hash`, `summary`, `danger`.
- **`ChatRequest`** thêm hai trường `control: confirm|cancel` và `draft_hash`. Nhờ đó bấm nút đi qua đường chat bình thường, và gõ "chốt"/"hủy" vẫn dùng được.

### 2.5 Gom các hàm dùng chung · C · M

Làm mỗi mục trong một commit riêng.

| Module đích | Bản gốc được giữ | Thay cho |
|---|---|---|
| `core/routing_text.fold` | `routing_text.py:14-17` | `task_intents.plain`, `project_documents.py:105` |
| `core/timeutil.py` (`WEEKDAYS`, `parse_rrule`, `weekly_rrule`) | `private_graph.py:517-545`, `task_helpers.py:112` | `task_intents.py:661`, `task_calendar.py:20` |
| `core/local_secrets.py` | giữ nguyên | DPAPI và ghi nguyên tử ở `google_calendar.py:66-105`, `telegram_calendar.py:123-134` |
| `core/http_guard.py` | `mail_send.py:83-92` | `google_calendar.py:34-44` (K1) |
| `core/oauth_state.py` | `mail_send.py:155-196` | trạng thái chờ OAuth trong `google_calendar` |
| `core/llm.py` (profile: intent, agent, skill_select, advisory, user_skill, project, vision) | `service.py:86-141`, `task_intents.py:589-609` | 7 chỗ tạo `OpenAI(...)`; giữ `factory` để các patch trong test vẫn trúng |
| `core/sqlite.py` (`open_db`) | `chat_store.py:34-55` | `project_store`, `skills`, `telegram_calendar`, `private_graph`; nằm dưới nhánh Postgres, không chạm `chat_postgres.py` |

### 2.6 Luật phân lớp và test kiến trúc · C · S

Thay bộ luật trong `tests/structure/test_architecture_imports.py` bằng 5 loại: **contracts → platform → engine → skill:x → composition**. Một skill được import skill khác chỉ khi khai báo trong `Skill.requires`. Như vậy skill tự sở hữu router của mình và `main.py` chỉ cần chạy vòng `registry.routers()`. Cách chép route của mail ở `student_requests.py:150-155` trở thành `include_router` bình thường.

- `EXPECTED_ROUTES` đổi thành so sánh tập hợp, duyệt router lồng nhau đệ quy, và kiểm tra không có route bị che.
- Các vi phạm còn lại (dự kiến khoảng 6) đưa vào danh sách `KNOWN_VIOLATIONS`, chỉ được phép giảm.
- Giữ nguyên `test_legacy_monkeypatch_lookup_points`.

### 2.7 Tài liệu và test runner · TB · S

**Sửa tài liệu lỗi thời:**
- `CLAUDE.md:93` nhắc `hust_browser.py`, file này không tồn tại.
- CLAUDE.md nói E5 đang tắt; thực tế luôn bật.
- `docs/local_skills.md:15,163-176` có đường dẫn sai.
- `docs/current_architecture.md` ghi số route và số ngoại lệ sai.
- `README.md` mô tả 4 chế độ, trong khi code ép về `auto`.

**Cấu hình:**
- Dọn `.env.example`: bỏ các khóa không dùng (`GEMINI`, `OPENAI`) và sửa `INTENT_TIMEOUT` cho khớp code.
- Bỏ phụ thuộc `google-genai` không dùng.

**Test runner:** chọn **pytest làm runner duy nhất**, vì 57 module đã cần pytest và 23 module bị unittest bỏ qua mà không báo. Cập nhật CLAUDE.md theo.

---

## 3. Giao diện web: chuyển sang React + Vite + TypeScript

### 3.1 Vấn đề hiện tại cần sửa khi chuyển (hoặc vá ngay nếu gấp)

| # | Vấn đề | File hiện tại | Ưu tiên |
|---|---|---|---|
| W1 | Nút "Cuộc trò chuyện mới" ở 4 trang khác chỉ là link về `/`, nên mở lại phiên cũ | `connections.html:13`… , `chat.js:97` | **C** |
| W2 | Tải lịch sử thì dựng lại mọi thẻ và gọi lại API; `draft_id` cũ bị lưu lại rồi gửi kèm câu hỏi tiếp theo | `chat.js:594-595,676,687` | **C** |
| W3 | Lỗi tiếng Anh ("Failed to fetch", `SyntaxError`, "No matching knowledge found.") vì parse JSON trước khi kiểm tra `ok` | `chat.js:308-310`, `chat_api.py:269` | **C** |
| W4 | Không có nút Xác nhận/Hủy; người dùng phải gõ "chốt"; không thấy hạn 15 phút | `chat.js:591-624` | **C** |
| W5 | Không có streaming, không hủy được, không timeout; tác vụ dài chỉ thấy "Đang phân tích…" | `chat.js:640-660` | C |
| W6 | Lượt hỏi bị lỗi biến mất sau khi tải lại trang; không có nút thử lại | `chat_store.py:139-149` | TB |
| W7 | Mã `mailto:` hiện dấu `+` thay cho khoảng trắng; nút gửi bị khóa sau khi gửi lỗi | `chat.js:401-407,476` | TB |
| W8 | Độ tương phản chưa đạt AA (`--faint` 2.77:1, nút accent 4.05:1 / 3.12:1); vòng focus của ô soạn thảo bị bỏ; vùng chạm dưới 44px; `aria-live` đọc lại toàn bộ lịch sử | `styles.css`, `theme-tokens.css` | TB |
| W9 | Ở màn hình ≤860px mất link "Tổng quan dự án"; link Skills trên topbar không bao giờ hiện | `styles.css:132,434` | TB |
| W10 | Sidebar chép tay trong 5 file; hàm fetch viết 6 lần; màn quản lý vừa là trang vừa là thẻ chat | `app/web/*` | — (giải quyết nhờ React) |
| W11 | `google-setup.html` nhắc tới trang lịch đã bỏ và đường dẫn cứng `T:\` | `google-setup.html` | T |

### 3.2 Kiến trúc frontend mới · C · L

- **Thư mục gốc `web/`** (không đặt trong `app/`, để `rglob("*.py")` của test không quét vào `node_modules`). Gồm `src/api` (một `client.ts` và `schema.d.ts` sinh từ `/openapi.json`), `src/layout`, `src/chat`, `src/cards/registry.ts`, `src/skills/<skill>/cards.ts`. Đã kiểm tra: máy có Node v20.20.2 và npm 10.8.2.
- **Phục vụ:**
  - bản build vào `app/web/dist` (gitignore); `web_routes.py` trả `dist/index.html`;
  - khi dev, Vite chạy ở `127.0.0.1:5173` và proxy `/v1` với `changeOrigin:false`;
  - OAuth sau khi đồng ý quay về cổng 8000, nên cần có sẵn bản build.
- **Registry thẻ:** `registerCard(type, {component, replay: interactive|static|hidden})`.
  - Thẻ trong lịch sử ở chế độ `live=false`: chỉ hiện tóm tắt và nút "Mở lại", không gọi mạng (sửa W2).
  - `GET …/messages` trả thêm `pending`, nên chỉ draft hiện hành mới bấm được.
  - Có test vitest bảo đảm mọi `Action["type"]` đều có thẻ.
- **`ConfirmCard`:** nút Xác nhận/Hủy, đếm ngược hạn, kiểu nguy hiểm cho thao tác xóa (sửa W4).
- **Streaming:** thêm `POST /v1/chat/stream` (SSE qua `fetch`, dùng `fastapi.sse` có sẵn trong FastAPI 0.150).
  - Pipeline đồng bộ chạy trong thread. Client ngắt kết nối thì công việc vẫn chạy xong và lưu receipt; client thử lại bằng cùng `request_id`.
  - Bước một chỉ gửi sự kiện `status`, ví dụ "Đang tìm quy chế…". Bước hai stream token cho câu trả lời quy chế; `final.answer` luôn thay thế phần đã stream.
  - Giữ `POST /v1/chat` dạng JSON cho test, eval và làm đường dự phòng.
- **Markdown:** port bộ render hiện có thành `parse.ts` (AST) và `Markdown.tsx`. Không dùng `dangerouslySetInnerHTML` và chặn bằng ESLint. Giữ các luật hiện có: chỉ link https, bảng nằm trong `.table-wrap`, rút gọn URL.
- **Lỗi:** `client.ts` dịch mọi lỗi sang tiếng Việt và có nút "Thử lại". Lượt bị lỗi được giữ lại trên giao diện (W3, W6).
- **CSS:** giữ file CSS và tên class để `shoot_cards.py` và dark mode tiếp tục chạy. Sửa token tương phản và vùng focus (W8, W9). Stylelint cấm mã màu hex thô và font Georgia.
- **Test thay thế:** `test_student_requests_api.py:98-103` (đang grep mã nguồn `chat.js`) được thay bằng vitest cho `RequestCard`, cộng một guard Python bảo đảm chỉ một file trong `web/src` gọi `/mail/confirm`.

---

## 4. Skill nên làm tiếp (xếp theo ưu tiên)

Mọi skill mới chỉ dùng nguồn chính thức `*.hust.edu.vn` và không suy diễn số liệu.

| # | Skill | Sinh viên được gì | Dùng lại | Ưu tiên | Độ khó |
|---|---|---|---|---|---|
| N1 | **academic-calendar: lịch học vụ và hạn chót** | Tự thêm vào lịch các mốc chính thức của kỳ: đăng ký học phần, đóng học phí, rút học phần, thi. Nhắc qua Telegram. Mốc nào chưa có văn bản thì nói rõ là chưa có. | corpus (`data/corpus_sources`), personal-calendar, cơ chế xác nhận | **C** | M |
| N2 | **degree-progress: tiến độ tốt nghiệp và CPA** | Từ bảng điểm tải lên và chương trình đào tạo chính thức: tính tín chỉ còn thiếu theo khối, CPA/GPA, cảnh báo mức học vụ theo quy chế, gợi ý môn kỳ tới (đủ tiên quyết, không trùng TKB) | document-reader (OCR), study-profile (`private_graph`, `academic_check`), timetable, student-qa để trích quy chế | **C** | L |
| N3 | **notice-watcher: theo dõi thông báo** | Quét trang thông báo của CTSV và Ban Đào tạo, phát hiện văn bản mới hoặc vừa đổi bằng hash (giống `meta.json` sha), rồi báo qua Telegram. Đồng thời ghi mục "todo" vào `config/corpus_requirements.yaml` để bạn duyệt import; không tự xuất bản. | `telegram_calendar` worker, `scripts/importers` | C | M |
| N4 | **scholarship-check: điều kiện học bổng và khen thưởng** | Đối chiếu điểm, điểm rèn luyện và tín chỉ với điều kiện trong hướng dẫn học bổng đã có trong corpus. Trả lời "đủ / thiếu điều kiện X / chưa đủ dữ liệu", luôn kèm trích dẫn. | student-qa, degree-progress (N2) | TB | M |
| N5 | **school-inbox: lọc mail nhà trường** | Đọc mail từ `@hust.edu.vn`, trích hạn nộp và lịch, rồi đề xuất thêm vào lịch (có xác nhận). Cần thêm quyền đọc mail (`gmail.readonly` / `Mail.Read`), phải hỏi người dùng khi kết nối. | `mail_providers.py`, `oauth_state`, personal-calendar | T | M |

Lý do xếp như trên:
- **N1 làm trước** vì dễ nhất, có ích với mọi sinh viên, và dùng ngay cơ chế xác nhận mới.
- **N2** có giá trị lớn nhất nhưng cần dữ liệu chương trình đào tạo chính thức.
- **N3** giữ corpus luôn mới, nên nâng student-qa lên bậc 5.
- **N4** phụ thuộc N2.
- **N5** cần thêm quyền OAuth nhạy cảm nên làm sau cùng.

---

## 5. Các giai đoạn thực hiện

| GĐ | Nội dung | Mục | Ghi chú |
|---|---|---|---|
| **0. Chuẩn bị** | Merge nhánh gửi mail. Ghi baseline số test pass (pytest). Viết golden test: prompt intent, khoảng 25 ca dispatch qua `chat_api.chat`, tập route. Điền `holdout_v2`. Thêm các ca eval bị lỗi (D1, L2). | Q6, 2.7 (runner) | Không đổi hành vi |
| **1. Sửa lỗi nóng** | L1 (xác nhận xóa Google), L2, D1, R1, J1, U4, U2, Q2, K1, D2 | 1.x | Mỗi lỗi một commit; dùng được ngay trên mã cũ |
| **2. Gỡ lớp skill tin cậy cũ** | Xóa cờ, `handler.py`, manifest, shadow, `run_builtin`; tỉa các test `*_dispatch` | 2.1 (phần xóa) | Bỏ được khoảng ⅓ `chat_api.chat` trước khi viết mới |
| **3. Hàm dùng chung** | `routing_text`, `timeutil`, `local_secrets`, `http_guard`, `oauth_state`, `llm`, `sqlite` | 2.5 | Mỗi module một commit, không đổi hành vi |
| **4. Lớp skill mới** | Luật phân lớp mới, `skill_api`, 10 `skill.py`, registry, dispatcher, task actions, khóa theo phiên và khóa cổng | 2.1, 2.2, 2.3 (khóa), 2.6, R2 | Golden test không đổi; 220/220 ca định tuyến |
| **5. Xác nhận thống nhất** | `confirmations.py`, union action, `control`/`draft_hash` | 2.4 | Điều kiện để làm `ConfirmCard` |
| **6. Frontend React** | F0 khung + Shell → F1 Skills → F2 Connections → F3 Projects → F4 Chat và mọi thẻ (gồm `MailSendBox`) dưới `/next` → F5 chuyển `/`, giữ `/legacy` một bản → F6 streaming → F7 xóa giao diện cũ | 3.x | F0–F3 có thể chạy song song với GĐ 3–4 |
| **7. Hiệu năng và các sửa còn lại** | Cổng keyword, cache; Q1 (đo trước); Q3–Q5, L3–L4, K2–K3, R3–R7, P1–P4, J2–J3, U1 (gộp vào intent; eval trả phí cần bạn cho phép), U3, D3–D4 | 1.x, 2.3 | |
| **8. Skill mới** | N1 → N2 → N3 → N4 → N5 | 4 | Mỗi skill mới là một thư mục, một dòng registry, ca eval và một thẻ |
| **9. Tài liệu** | CLAUDE.md, `skills/README.md`, `docs/*` | 2.7 | Làm cuối mỗi giai đoạn lớn |

**Rủi ro chính và cách giảm:**
- **Prompt intent sinh ra khác bản cũ.** Golden test so từng byte; mọi thay đổi chữ trong prompt là một commit riêng có bạn duyệt.
- **Tách `management_skill` làm sai thứ tự.** 220 ca định tuyến và holdout phải giữ nguyên.
- **Bỏ `task_lock` làm lộ race.** Dùng khóa theo phiên và khóa cổng; giữ hai test cô lập phiên và Telegram hai tiến trình.
- **Draft cũ trong session sau khi nâng cấp.** Coi là hết hạn.
- **Gửi mail.** Giữ endpoint, nonce và test cô lập import; không cho xác nhận bằng cách gõ chữ.

---

## Kiểm chứng

- **Sau mỗi commit:** chạy `PYTHONPATH=<scratch>/pytest_lib .\.venv\Scripts\python.exe -X utf8 -m pytest -q -p no:cacheprovider tests`. Số test pass không được giảm so với baseline, trừ những test bị xóa có chủ đích (ghi rõ trong commit).
- **Định tuyến:** chạy `scripts/eval_routing_keywords.py` (miễn phí) cho `evals/routing/*.jsonl` và holdout.
- **Truy hồi:** chạy `scripts/eval_regulations.py --cases evals/regulations/real.jsonl` **không** bật `--with-model`, để metric truy hồi miễn phí không giảm (đặc biệt khi làm Q1).
- **Eval trả phí** (`--with-model`, đổi prompt intent ở U1) chỉ chạy khi bạn cho phép.
- **Giao diện:** chạy `npm run build` và `npm run test` (vitest) trong `web/`. Chạy app bằng `uvicorn app.main:app --port 8000` và thử tay:
  - tạo lịch → nút Xác nhận → xóa lịch Google → có hỏi xác nhận;
  - soạn đơn → chuẩn bị gửi mail → xác nhận;
  - tải lại trang: thẻ cũ không gọi API lại;
  - "Cuộc trò chuyện mới" từ trang Skills mở được phiên mới;
  - tắt mạng thì thấy thông báo lỗi tiếng Việt và nút "Thử lại".
- **Chụp thẻ:** chạy `scripts/shoot_cards.py --mail-demo` trên `/?transport=json` để so ảnh thẻ trước và sau khi chuyển giao diện.
