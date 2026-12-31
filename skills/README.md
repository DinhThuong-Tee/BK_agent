# skills — một thư mục cho mỗi skill có sẵn

Mỗi skill là một thư mục: `SKILL.md` (bắt buộc: mô tả, khi nào dùng, các bước, action và tool), `references/` (câu hỏi mẫu); thư mục không có code (bước 4g). Code app còn chạy của skill nằm ở `app/skill_runtime/<thư mục>/` (`skill.py` khai báo `SKILL = Skill(...)`, hợp đồng ở `app/core/skills/api.py`); việc đọc dùng lại được là tool của server `mcp_servers` (`mcp_servers/README.md`), và mục đầu thân `SKILL.md` «MCP server `mcp_servers`» ghi tool nào gọi ở bước nào (`scripts/lint_skills.py` kiểm). `registry.py` gom các khai báo. Tên tệp trong bảng dưới nằm trong `app/skill_runtime/<thư mục>/`. Phần dùng chung cho mọi skill nằm ở `app/core/`:
- định tuyến chat: `chat/api.py`, `chat/main_path.py`; route từ khóa (gợi ý cho model): `chat/dispatcher.py`, `chat/route_hint.py`;
- bộ máy tác vụ: `tasks/task_agent.py`;
- vòng agent: `agent/runtime.py`.

| Thư mục | Skill | Nội dung chính |
|---|---|---|
| `student_qa/` | `student-qa` | `service.py` viết câu trả lời (luôn qua `RegulationsSearchTool`); `regulations/` BM25 (hiểu cả câu gõ không dấu) + vector E5 gộp RRF, **luôn bật, không có công tắc**; BM25 dựng một lần khi app khởi động (publish `input/` xong thì khởi động lại app), chỉ mục vector kiểm độ cũ khi nạp và tự dựng lại ở luồng nền; trả lời cần ít nhất một đoạn BM25, không thì từ chối; chọn linear/hybrid; adapter GraphRAG gọi CLI trong tiến trình con (không chạy trong app: litellm làm treo `--reload`); `references/retrieval_api.md` nói khi nào và cách gọi `POST /retrieval`; `indexing/` các cổng kiểm tra chỉ mục GraphRAG. Câu hỏi nối tiếp ("Còn K67 thì sao?") do `app/core/chat/follow_up.py` nhận diện |
| `personal_calendar/` | `personal-calendar` | `task_calendar.py` mixin lịch của TaskAgent (gồm cả bước kết nối Google); `calendar_store.py` kho lịch trên máy; `google_mirror.py` đưa lịch lên Google Calendar, nơi nhắc lịch; `agent_tools.py` tool của vòng agent (đọc lịch, tìm giờ trống, lập nháp lịch) trên giờ bận của `agent_data.py`; `plan_rows.py` đọc bảng kế hoạch vừa hiện để lập nháp, `plan_check.py` kiểm tra bảng đó trước khi trả lời xong; mô hình sự kiện và tệp `.ics` ở `mcp_servers/services/personal_calendar/` |
| `exam_planning/` | `exam-planning` | Chỉ có `skill.py` và `SKILL.md` (kế hoạch ôn thi): các bước dùng tool lịch và hồ sơ của skill khác; `agent_guide=True`, và `answer_check` kiểm tra bảng model vừa viết (sai thì viết lại một lần) |
| `study_plan/` | `study-plan` | Như `exam_planning/`: chỉ có các bước, cho kế hoạch học theo mục tiêu, không có ngày thi (trước 2026-12-28 là gói trong `user_skills/`). App tự xếp ngày giờ, buổi dự phòng và tổng giờ (`answer_frame`, `app/skill_runtime/study_plan/frame.py`); model chỉ viết nội dung từng buổi, và sửa kế hoạch bằng một dòng `Sửa: T6 → T7` |
| `connections/` | `connections` | `google_calendar.py` (OAuth, đồng bộ); `routing.py` route keyword quản lý kết nối |
| `academic_registration/` | `academic-registration` | `task_registration.py` mixin đăng ký học (file TKB của kỳ và bảng lớp QLĐT nằm ở `mcp_servers/services/academic_registration/`), `qldt_portal.py` (thao tác QLĐT bằng Playwright, chờ sinh viên đăng nhập và tích reCAPTCHA) |
| `study_profile/` | `study-profile` | `task_profile.py` mixin ghi/đọc đồ thị; `agent_data.py`; đồ thị môn học, tín chỉ, tiên quyết (`private_graph.py`) và phép kiểm đăng ký ở `mcp_servers/services/study_profile/` |
| `student_requests/` | `student-requests` | `student_requests.py` mẫu đơn/email, bản nháp; `mail_send.py` + `mail_providers.py` gửi qua Gmail (tắt mặc định); `routing.py` route keyword soạn đơn |
| `study_projects/` | `study-projects` | `project_advisor.py`, `project_documents.py`, `project_routes.py`; `routing.py` route keyword quản lý dự án; dữ liệu lưu qua `app/db/repositories/project_store.py` |
| `custom_skills/` | `custom-skills` | `skills.py` lưu và chạy skill tải lên (`user_skills/`), `skill_package.py` kiểm tra zip, `skill_import.py` chuyển skill chỉ có `SKILL.md`, `script_scan.py` đọc mã xem script nào chạy được trong sandbox, `libraries.py` ghim các thư viện script được dùng, `skill_routes.py` API|
| `document_reader/` | `document-reader` | `attachments.py` đọc tệp đính kèm trong chat (đọc ảnh: `mcp_servers/services/document_reader/ocr.py`, Tesseract / vision API) |
| `student_workflows/` | `student-workflows` | Chỉ có `skill.py`: khai báo các động từ của bộ máy tác vụ (`confirm`, `resume`, `cancel`, `clarify`, `agent_run`, …). Mã của chúng ở `app/core/tasks/task_agent.py` |
| `wayfinding/` | `wayfinding` | Route từ khóa `routing.py` («chỉ đường đến D9 từ cổng Parabol»), chỉ đọc. Logic nằm ở `mcp_servers/services/wayfinding/`: `places.py` đọc tòa, mốc, mã phòng và tầng từ `config/wayfinding/places.yaml`; `addresses.py` tra số nhà (OSM, nội suy); `graph.py` nối điểm vào đồ thị đi bộ (thử nhiều điểm quanh viền tòa) và chạy Dijkstra; `directions.py` viết chỉ dẫn từng bước; `render.py` vẽ ảnh tuyến và ảnh nền để ghim; `next_class.py` lấy phòng của buổi học sắp tới trong lịch đã lưu; `transfers.py` quãng đi giữa hai lớp. Dữ liệu OSM dựng sẵn bằng `scripts/wayfinding_build.py` (`docs/wayfinding_plan.md`) |

## Thêm một skill

1. Tạo `skills/<thư_mục>/` có `__init__.py`, `SKILL.md`, `references/cau_hoi_mau.md`, và `app/skill_runtime/<thư_mục>/` (có `__init__.py` và `skill.py` với `SKILL = Skill(id=…, handler=…)`, chỉ phần nối mã). Thân `SKILL.md` mở đầu bằng mục «MCP server `mcp_servers`» (xem một skill có sẵn), rồi chạy `scripts/lint_skills.py`.
   Frontmatter của `SKILL.md` ghi `id`, `name`, `description` (câu tóm tắt, rồi `Dùng khi:` và `Không dùng khi:`; định dạng ở `skills/CLAUDE.md`), `lenh` (chỉ `student_qa`: `/hoi` là lệnh cố định duy nhất); câu hỏi mẫu ghi trong `references/cau_hoi_mau.md` (định dạng ở `skills/CLAUDE.md`). Model của vòng agent đọc câu tóm tắt và «Không dùng khi», rồi mở phần còn lại bằng `skill_view`. Thiếu mô tả thì app không khởi động.
2. Thêm skill đó vào `SKILLS` trong `registry.py`. Thứ tự trong danh sách là thứ tự hiển thị trên trang Skills; trang hiện mỗi thư mục một dòng và bấm vào thì xem được cây tệp của thư mục (SKILL.md, `references/`; thư mục không có mã). Mỗi thư mục chỉ có đúng một `SKILL.md`, ở gốc; tài liệu thêm cho agent đặt trong `references/`. Thư mục trong `skills/` mà không phải skill đã đăng ký thì app không khởi động.
3. Tùy loại skill, khai báo thêm:
   - **Gợi ý bằng từ khóa:** `routes=(Route(Stage.KEYWORD, thứ_tự, match, respond),)`. Thêm ca vào `evals/routing/*.jsonl` trước.
   - **Tác vụ của TaskAgent:** `actions=(TaskAction(tên, thứ_tự, method=…),)` và `agent_mixin=<lớp có phương thức method>` trong `skill.py`; một tool lập nháp (dưới đây) đưa ý định tới đó.
   - **Tool cho vòng agent:** `agent_tools=(AgentTool(...),)`, code ở `app/skill_runtime/<thư_mục>/agent_tools.py`: tool đọc, hoặc tool lập
     nháp (`drafts=True`, trả `Draft`) kết thúc lượt ở card xác nhận của TaskAgent (`skills/CLAUDE.md`).
   - **API riêng:** một router trong thư mục, include ở `app/main.py`.
4. Nếu dùng mã của skill khác: `requires=(…)` trong `skill.py` và `SKILL_REQUIRES` trong `tests/structure/test_architecture_imports.py` (phải là DAG).

Không cần sửa `chat/api.py`, `tasks/task_agent.py` hay `agent/runtime.py`. Engine đọc khai báo qua `app/core/skills/bridge.py`.

ID cũ của lớp bản kê tin cậy (`regulations-qa`, `student-forms`, `schedule-reminder`) vẫn được giữ chỗ trong `registry.LEGACY_TRUSTED_IDS`. Lớp đó (`skill.yaml`, `handler.py`, các cờ `*_ENABLED`) đã gỡ ở Giai đoạn 2 của `docs/lich_su/improvement_plan.md`; `SKILL.md` hiện nay là định dạng mới (2026-12-03), registry chỉ đọc frontmatter của nó.

Đổi vị trí một module thì sửa thẳng mọi import (dự án không giữ module chuyển tiếp). `tests/structure/test_architecture_imports.py` kiểm tra luật phân lớp theo tên module đầy đủ.
