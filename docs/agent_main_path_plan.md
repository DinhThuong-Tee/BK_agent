# Kế hoạch: chuyển BK-Agent sang mô hình "model chọn skill và gọi tool"

> **Ghi chú 2026-12-31:** dòng «chờ chủ dự án duyệt» bên dưới đã cũ: phần chính đã làm xong (vòng agent là đường chính; chuỗi cũ và cờ `AGENT_MAIN_PATH` đã gỡ ngày 2026-12-25, [kế hoạch gỡ](lich_su/legacy_chain_removal_plan.md)). Phần còn lại của kế hoạch giữ làm lịch sử.

Trạng thái: **bản nháp, chờ chủ dự án duyệt**. Chưa sửa code. Viết ngày 2026-12-03.

Đây là bản chi tiết của **bước 5 ("Agent làm đường chính")** và **bước 7 ("Bộ nhớ cá nhân")** trong
[desktop_agent_plan.md](desktop_agent_plan.md). Mọi quyết định đã chốt ở mục 2 của kế hoạch đó và trong `CLAUDE.md`
vẫn giữ nguyên: duyệt từng lần, không có framework agent, không có tool shell, model lỗi thì dừng.

## 1. Mô hình đích (theo sơ đồ của chủ dự án)

Ví dụ: sinh viên gửi câu "Quy định đầu ra tiếng anh?".

1. **Khởi tạo lượt agent.**
2. **Nạp system prompt**, gồm:
   - agent là ai và làm nhiệm vụ gì;
   - danh sách skill: id, tên và `description` của từng `skills/<skill>/SKILL.md`;
   - danh sách tool:
     - tool có sẵn của app;
     - tool bọc API, ví dụ API truy vấn quy chế / đồ thị tri thức;
   - memory: người dùng là ai, đã làm gì, thích gì.
3. **Nhận câu hỏi.** Model chọn skill dựa trên `description`. Ví dụ: student-qa có "Dùng khi: quy chế, quy định,
   chuẩn đầu ra…", và "Không dùng khi" giữ các câu không liên quan ở ngoài.
4. **Làm theo hướng dẫn của skill.** Model mở thân `SKILL.md` bằng `skill_view`, gọi tool, rồi viết câu trả lời.

## 2. Hiện trạng so với đích

| Thành phần | Đích | Hiện tại (2026-12-03) | Còn thiếu |
|---|---|---|---|
| Khởi tạo lượt | Một vòng agent cho mọi câu | Chuỗi `if` cố định trong `app/core/chat/api.py::chat`. Vòng agent (`app/core/agent/runtime.py`) chỉ chạy khi mô hình ý định trả `agent_run` (việc lịch) | Cho vòng agent làm đường chính |
| System prompt | Nạp đầu lượt: danh tính + skill + tool + memory | `persona.system_prompt()` chỉ nạp khi model viết câu trả lời. Prompt quyết định của vòng agent là một chuỗi riêng trong `runtime.decide` | Một prompt chung cho vòng agent, dựng ở đầu lượt |
| Danh sách skill | Model đọc `description` để chọn | Đã có `description` gồm "Dùng khi / Không dùng khi" (`69a27d7`). Vòng agent đã nhận id, tên và câu tóm tắt, và có `skill_view` (`6dd2158`) | Đưa phần "Dùng khi / Không dùng khi" vào prompt của vòng agent. Bỏ định tuyến bằng code phía trước |
| Tool có sẵn | ls, glob, bash, edit… | 8 tool cố định trong `app/core/agent/tools.py`: `read_schedule`, `find_free_slots`, `read_graph`, `search_regulations`, `skill_view`, `draft_calendar`, `ask`, `finish` | Sinh tool từ skill. **Không thêm shell hay sửa tệp** (kế hoạch bước 5 đã chốt). Xem mục 4, D2 |
| Tool bọc API (MCP) | API truy vấn đồ thị tri thức | `search_regulations` gọi thẳng hàm truy hồi (BM25 + GraphRAG) qua `POST /retrieval`. Chưa có MCP | Tool có schema JSON giống MCP. MCP thật để sau (D3) |
| Memory | Người dùng là ai, đã làm gì, thích gì | «Cá nhân hóa» (tên, giới thiệu, độ dài) có trong system prompt trả lời. State phiên giữ chủ đề và nguồn của câu trước. Hồ sơ học tập (`study_profile`) chỉ đọc được qua tool `read_graph` | Trang "Về tôi", `/nho`, `/quen` (bước 7). Nạp vào prompt của vòng agent |
| Chọn skill | Model chọn | Code chọn: lệnh → chào hỏi → route từ khóa → `task_gate` → mô hình ý định → `select_skills` (user skill) → mặc định hỏi đáp quy chế | Model chọn trong vòng agent. Code chỉ giữ các đường tắt ở mục 3 |
| Làm theo skill | Model đọc hướng dẫn skill rồi làm | Thân `SKILL.md` chỉ vòng agent đọc được (qua `skill_view`). Đường hỏi đáp quy chế là code Python | Vòng agent dùng `skill_view` cho mọi skill model chọn được |

## 3. Những gì giữ nguyên, không giao cho model

Đây là luật cứng. Chúng nằm trong code hoặc trong tool, nên model không vượt qua được:

- **Đường tắt trước vòng agent**, chạy bằng code và không gọi model:
  - từ chối tin nhắn có mật khẩu (`credential_refusal`);
  - lệnh `/` cố định;
  - nút Xác nhận / Hủy và câu "chốt" / "hủy" cho bản nháp đang chờ;
  - chào hỏi (`small_talk_kinds`; model trả lời có stream từ 2026-12-03).
- **Hành động có tác động ra ngoài**: tool loại `side_effect` chỉ được tạo bản nháp. Việc thực hiện vẫn đi đường cũ:
  nháp → «Cho phép một lần» → kiểm lại hash → thực hiện → receipt. Mail chỉ gửi qua `mail_send.py`. Không có tool
  nào gửi mail.
- **Trả lời quy chế bắt buộc có đoạn BM25 làm nguồn.** Tool trả đoạn và nguồn; nếu `found=false` thì model phải nói
  chưa tìm thấy căn cứ. Câu trả lời cuối được kiểm bằng code: không có trích dẫn thì không trả lời như có căn cứ.
- Luật link (`links.py`), `redact_user_data`, tracing không làm hỏng lượt, `progress.checkpoint` chỉ đặt trước khi
  ghi, và model lỗi thì ném `ModelFailed` (không có model dự phòng).
- **Không có tool shell hay tool sửa tệp.** Không có tool chỉ đường (`find_route`): chủ dự án đã chốt ở W5.

## 4. Quyết định cần chủ dự án chọn

| # | Câu hỏi | Đề xuất |
|---|---|---|
| D1 | Câu hỏi quy chế thuần ("Quy định đầu ra tiếng anh?") có đi qua vòng agent không? Kế hoạch gốc (Q6) giữ đường tắt `task_gate` | **Đi qua vòng agent**, cho đúng sơ đồ, nhưng sau cờ `AGENT_MAIN_PATH`. Đo chất lượng và độ trễ ở giai đoạn 6 rồi mới quyết định có giữ đường tắt hay không |
| D2 | Sơ đồ có tool "built-in" kiểu ls/glob/bash/edit. App này dùng những gì? | Thay bằng tool có sẵn của app, đều chỉ đọc: đọc tệp đính kèm của phiên, đọc tài liệu dự án, `skill_view`. Không có shell, không ghi tệp |
| D3 | Có làm MCP thật không? | Giai đoạn đầu: tool nội bộ có cùng hình dạng với MCP (tên, mô tả, `inputSchema` JSON). MCP thật (nhận server MCP chỉ đọc do người dùng thêm, hoặc mở `/retrieval` thành server MCP) để sau, vì thêm phụ thuộc và bề mặt tấn công |
| D4 | Model gọi tool bằng `tools=` gốc của API (function calling), hay giữ giao thức JSON `{"tool", "arguments"}` hiện tại? | Hỗ trợ cả hai, chọn theo từng model trong trang Cài đặt model. Mặc định là JSON, vì Ollama `qwen2.5:7b` và vài người bán DeepSeek gọi tool gốc chưa ổn |
| D5 | Trần mỗi lượt | Bỏ `MAX_STEPS = 6` / `MAX_SECONDS = 90` cứng. Thay bằng cài đặt: mặc định 8 bước, 120 giây, và trần token mỗi lượt |
| D6 | Eval trả phí trước và sau (eval 82 câu thật, `probe_agent_workflow.py --live`) | Cần chủ dự án cho phép trước giai đoạn 0 và giai đoạn 6 |

## 5. Lộ trình

Mỗi giai đoạn kết thúc bằng: chạy đủ pytest, commit, và ghi dòng nhật ký trong
[bk_agent_progress.md](bk_agent_progress.md) (dưới bước 5, đặt tên 5a–5g; bước 7 ghi riêng). Đường cũ chạy được
cho tới hết giai đoạn 6.

### 5a. Đo mốc (trước khi đổi gì)
- Chạy offline:
  - `scripts/eval_routing_keywords.py` trên mọi tập trong `evals/routing/`;
  - ghi lại độ trễ và số lần gọi model mỗi lượt từ trace Langfuse của khoảng 20 câu mẫu.
- Chạy trả phí (D6): eval 82 câu thật và `probe_agent_workflow.py --live`.
- Lập tập ca chọn skill có nhãn: `evals/agent/skill_choice.jsonl`, câu → skill đúng. Lấy từ
  `references/cau_hoi_mau.md` của từng skill và từ `evals/routing/`, cộng thêm ca "không thuộc skill nào".

### 5b. Tool sinh từ skill
- Thêm `AgentTool` vào hợp đồng skill (`app/core/skills/api.py`): tên, mô tả, lớp Pydantic cho tham số (sinh
  `inputSchema`), loại `read_only` / `draft` (chỉ tạo bản nháp) / `terminal`, và hàm chạy.
- `skills/registry.py` gom các tool này. `app/core/skills/bridge.py` trả danh mục cho vòng agent. Engine vẫn không
  import skill nào.
- Chuyển 8 tool cố định sang skill sở hữu chúng: `search_regulations` → student_qa, `read_schedule` /
  `find_free_slots` / `draft_calendar` → personal_calendar, `read_graph` → study_profile. `skill_view`, `ask` và
  `finish` ở lại `app/core/agent/`.
- Thêm tool chỉ đọc cho các skill đang chỉ có route từ khóa hoặc lệnh: tra TKB, tiến độ học tập, liệt kê kết nối,
  liệt kê skill. Thêm tool `draft_*` cho việc có tác động (đăng ký/hủy lớp, đơn/mail): tool chỉ trả bản nháp, rồi đi
  tiếp đường xác nhận của `TaskAgent`.
- Xếp tầng các module mới trong `tests/structure/test_architecture_imports.py`. Test: mỗi tool có schema hợp lệ; tool
  `draft` không ghi gì khi chưa xác nhận.
- **Đã làm (2026-12-03), khác dự kiến ở ba chỗ:**
  - Hợp đồng chỉ có loại chỉ đọc (`AgentTool`, `main_path_only`), không có loại `draft` / `terminal`.
  - Bộ ba lịch (`read_schedule`, `find_free_slots`, `draft_calendar`) ở lại engine tới 5d, vì `draft_calendar` dùng
    chung trạng thái lượt (`slot_id`) với `find_free_slots` và đi thẳng vào `TaskAgent.execute`.
  - Tool `draft_*` cho đăng ký lớp và đơn/mail cũng để tới 5d, làm cùng bước trả lời của vòng agent.
  Đã chuyển `search_regulations` → student-qa và `read_graph` → study-profile. Đã thêm `read_timetable`,
  `estimate_progress`, `list_user_skills`; ba tool này chỉ có khi bật `AGENT_MAIN_PATH`. Không thêm tool trạng thái kết
  nối, vì dữ liệu kết nối nằm ở ba skill và connections không được phụ thuộc personal-calendar (DAG).

### 5c. System prompt của vòng agent
- `persona.agent_prompt()` dựng ở đầu lượt, phần ổn định đứng trước để dùng được prompt cache:
  1. danh tính và nhiệm vụ (`persona_prompt.md`, `config/persona.yaml`);
  2. cách làm việc và luật ở mục 3;
  3. danh sách skill model chọn được: id, tên, `description` đầy đủ (gồm "Dùng khi / Không dùng khi");
  4. danh mục tool;
  5. memory (5f);
  6. ngày hôm nay.
- Thay chuỗi prompt viết tay trong `runtime.decide`. Golden mới `tests/golden/agent_system_prompt.txt`. Golden
  prompt ý định cũ giữ nguyên tới 5g.
- Thân `SKILL.md` không vào prompt. Model mở nó bằng `skill_view` khi đã chọn skill.
- **Đã làm (2026-12-03), sau cờ `AGENT_MAIN_PATH`:**
  - `app/core/agent/prompt.py`: `build()` = `persona.system_prompt(task)`; phần việc gồm giao thức, luật lịch cũ, mục
    «Các skill», mục «Danh mục tool». Từ 2026-12-08 đổi theo tên của Hermes, chữ không đổi:
    `system_prompt.build_decision_prompt()`, chữ trong `prompt_builder.py`; chỉ mục skill và «Ngày» chuyển xuống tầng
    volatile ([system_prompt.md](system_prompt.md)).
  - Prompt cũ chuyển sang đây thành `LEGACY`, giữ từng byte và có golden riêng; cờ tắt thì vòng agent vẫn dùng nó.
  - Danh sách skill gồm skill model chọn được, cộng skill chỉ chạy bằng lệnh nếu có tool. Không có Chỉ đường.
  - Khi bật cờ, bộ quyết định nhận cả «Về sinh viên». Đây là ngoại lệ có chủ đích của quy tắc "bộ phân loại JSON
    không nhận cá nhân hóa", vì ở 5d chính model này sẽ viết câu trả lời.
  - Memory (5f) chưa có; khối «Về sinh viên» hiện chỉ gồm dữ liệu «Cá nhân hóa».
  - 2026-12-04 (chủ dự án yêu cầu, theo Hermes Agent): mục «Các skill» chỉ còn một dòng mỗi skill (id, tên, lệnh,
    tool, câu tóm tắt); «Dùng khi / Không dùng khi» chỉ đọc được qua `skill_view`. Thay cho ý 3 ở trên.
  - Bản dự kiến dựng prompt một lần ở đầu lượt. Bản đã làm dựng lại ở mỗi bước, nhưng từ cùng dữ liệu nên chữ giống
    nhau suốt lượt.

### 5d. Nâng cấp vòng agent
- Một bước gồm: model chọn tool → kiểm tham số bằng Pydantic → chạy → đưa kết quả vào quan sát. Giao thức tool theo
  D4, trần theo D5.
- Bước trả lời: `finish` nhận câu trả lời model viết, thay vì chỉ hiện dữ liệu tool. Câu trả lời quy chế được kiểm
  bằng code: phải dẫn đoạn có trong kết quả `search_regulations` của lượt đó, nếu không thì từ chối như hiện nay.
  Stream `delta` như đường quy chế hiện tại.
- Giữ nguyên: một bước tiến trình cho mỗi tool, `checkpoint` giữa các bước, một span Langfuse cho mỗi tool, và
  `ModelFailed` khi model lỗi.
- Dùng sự kiện `plan` / `todo` mà bước 3 đã để dành, khi model trả kế hoạch nhiều bước.

- **Đã làm phần đầu (2026-12-03), sau cờ `AGENT_MAIN_PATH`:**
  - `finish` gọi `app/core/agent/answer.py`. Tool của skill có `AgentTool.answer` tự viết câu trả lời:
    `search_regulations` dùng `service.answer_searched` trên các đoạn đã tìm, không tìm lại.
  - Các tool khác: model `agent` viết câu trả lời từ phần hiện của kết quả.
  - Trần cấu hình được: `AGENT_MAX_STEPS` = 8, `AGENT_MAX_SECONDS` = 120.
  - Dừng: `checkpoint` trước model viết câu trả lời.
  - **Phần 2 (2026-12-03): bộ ba lịch thuộc personal-calendar.** Hợp đồng `AgentTool` thêm `uses_context`
    (`ToolContext`: giờ của lượt, `scratch` của run), `drafts` (tool trả `Draft(intent, record)`; engine chạy hook
    `before_intent` rồi `TaskAgent.execute`, nên bản nháp đi đúng card «Cho phép một lần»), và hai ngoại lệ
    `ToolRetry` / `ToolStop`. Engine chỉ còn `skill_view`, `ask`, `finish`; `Skill.agent_data` bị gỡ. Danh mục giống
    trước ở cả hai chế độ cờ (đã so với HEAD), chỉ thứ tự tool đọc theo thứ tự skill (`search_regulations` lên đầu).
    Quan sát khi `draft_calendar` bị từ chối nay có `arguments` như lỗi Google.
  - **Phần 3 (2026-12-03): tool lập nháp cho đăng ký và đơn, chỉ khi bật cờ.** `draft_registration`
    (academic-registration) trả `Intent` `class_register` / `course_register`; TaskAgent kiểm và hiện bản xem trước
    như yêu cầu gõ tay. `open_request_form` (student-requests) trả `Draft.response`: thẻ mẫu của route từ khóa,
    không điền hộ, không gửi. Hook `before_intent` của bản nháp nay nhận cả `image_text` (bảng lớp chụp ảnh). Trên
    đường chính, run chỉ là `drafted` khi có thẻ chờ duyệt (đăng ký học phần là danh sách việc: `completed`).
  - **Phần 4 (2026-12-03): stream, kế hoạch, câu trả lời gộp.** Câu trả lời của model `agent` hiện dần khi khung chat
    nghe stream (giữ lại 64 ký tự cuối). Lượt có cả quy chế lẫn tool khác: câu trả lời có dẫn nguồn trước, model viết
    phần còn lại (biết phần trên đã trả lời). Model có thể kèm `plan` ở bước đầu: một bước loại `plan` mỗi run
    (`TurnStep.kind`, `web/src/chat/Steps.tsx`). Không làm `todo` riêng: các bước tool là phần đã làm, và chưa có thiết
    kế giao diện cho danh sách việc.
  - Trần token mỗi lượt (D5): xong 2026-12-08, `AGENT_MAX_TOKENS` (mục 5g).

### 5e. Vòng agent làm đường chính, sau cờ
- Khi `AGENT_MAIN_PATH=true`, `chat()` chạy theo thứ tự: đường tắt ở mục 3 → dự án (giữ như cũ, có thể đưa vào
  agent sau) → vòng agent.
- Khi cờ tắt, chạy chuỗi `if` cũ như hiện nay.
- Route từ khóa, `task_gate`, mô hình ý định và `select_skills` không bị xóa ở giai đoạn này. Chúng chỉ bị bỏ qua
  khi cờ bật.
- User skill (ZIP) vào danh sách skill với `description` của chúng. Script của user skill vẫn chỉ chạy qua
  `script_runs.py` và sandbox, có card duyệt.
- Test: chạy bộ test chat hiện có ở cả hai chế độ cờ. Test mới cho "câu quy chế → `skill_view(student-qa)` →
  `search_regulations` → trả lời có nguồn" bằng model giả.
- **Đã làm (2026-12-03):**
  - `app/core/chat/main_path.py`: khi bật cờ, sau mật khẩu, lệnh `/hoi`, dự án và chào hỏi, tin nhắn có
    `session_id` + `request_id` đi qua `FORCED_INTENT` + `TaskAgent.handle` vào vòng agent. Receipt, đính kèm, lịch sử
    và hạn bản nháp giữ như cũ; không gọi mô hình ý định.
  - Ý định của lượt dựng bằng code (`turn_intent`): "tiếp tục" → resume; "chốt"/"hủy" khi có bản nháp → confirm/cancel;
    run đang hỏi (`needs_information`) → tin nhắn là câu trả lời, run tiếp tục; run có bản nháp đang chờ → tiếp tục run
    đó; còn lại → run mới.
  - Bản nháp đang chờ không bị cất hay bỏ khi agent trả lời câu hỏi chen giữa: lượt giữ `pending_draft` và nhắc lại.
    Bản nháp mới của chính run thay bản cũ; bản nháp của việc khác được TaskAgent cất như trước.
  - Đi chuỗi cũ: không có phiên hoặc `request_id` (API, eval); từ 2026-12-16 các lượt này là câu hỏi quy chế
    (`chat_api.answer_without_turn`, R2 của [legacy_chain_removal_plan.md](lich_su/legacy_chain_removal_plan.md)). Chat đang chờ ID Telegram hoặc có việc chưa rõ kết quả
    cũng đi chuỗi cũ cho tới 2026-12-16; từ đó `turn_intent` đọc chúng bằng code ([legacy_chain_removal_plan.md](lich_su/legacy_chain_removal_plan.md) R1).
  - User skill: tool `use_user_skill` (custom-skills) chạy `execute_skills` với nguyên lời sinh viên; script vẫn chỉ qua
    `script_runs.py` và card «Cho phép một lần». Danh sách user skill không vào prompt (thay đổi theo máy): model gọi
    `list_user_skills` khi cần.
  - Khác dự kiến: test chat cũ chưa chạy lại ở chế độ cờ bật; có bộ test riêng `tests/agent/test_agent_main_path.py`. Bước
    `skill_view(student-qa)` không bắt buộc: model có thể gọi thẳng `search_regulations` như prompt hướng dẫn.

### 5f. Memory (bước 7 của kế hoạch gốc)
- Trang "Về tôi" (mở rộng `/settings/personal`): MSSV, khóa, chương trình đào tạo, mục tiêu, thói quen. Gom «Cá nhân
  hóa» và các dữ kiện chính của `study_profile` vào đây.
- `/nho <điều cần nhớ>` và `/quen <mục>`: chỉ lưu khi sinh viên yêu cầu, không tự lưu điều model đoán.
- Nạp vào khối memory của prompt (5c). Memory không phải nguồn cho câu trả lời quy chế và không nới các luật an toàn.
- Mỗi lần ghi memory hiện cho sinh viên xem trước.

### 5g. Đo lại, bật mặc định, dọn

Phần «dọn» (gỡ chuỗi cũ và cờ `AGENT_MAIN_PATH`) xong ngày 2026-12-25: [legacy_chain_removal_plan.md](lich_su/legacy_chain_removal_plan.md).
- Chạy lại các phép đo của 5a với cờ bật. Chạy trả phí theo D6.
- Tiêu chí bật mặc định:
  - tập chọn skill đạt ít nhất bằng định tuyến hiện tại;
  - eval 82 câu không giảm;
  - độ trễ trung vị của câu quy chế không tăng quá 30%.
- Đạt thì bật cờ mặc định, rồi xóa route từ khóa, mô hình ý định, `select_skills` và golden prompt ý định trong cùng
  commit. Sửa `CLAUDE.md`, `app/core/CLAUDE.md`, `skills/CLAUDE.md` và `docs/current_architecture.md`.
- Không đạt thì giữ cờ tắt và ghi lý do vào tracker.
- **Đo lần 1 (2026-12-03, `scripts/eval_agent_main_path.py`): chưa đạt.** Chọn skill 69,1 % so với 93,4 % (ba skill
  chưa có tool agent: connections, study-projects, wayfinding); 82 câu quy chế chấm luật bằng nhau (63/82) nhưng trung
  vị thời gian +84 % và token ×3,8. Số liệu và việc cần làm: nhật ký 5g trong tracker.
- **Sau đo lần 1 (đã làm):** tool `open_connections`, `open_projects`, `show_directions`, `draft_calendar_change`;
  đường tắt D1 bằng `Decision.last` (tool đọc cuối thì trả lời ngay, bớt một lần gọi model); danh mục tool gọn hơn.
  Nếu đo lại vẫn chậm quá 30 % thì còn cách giữ đường tắt `task_gate` cũ cho câu quy chế thuần (D1 gốc).
- **Đo lần 2 (2026-12-03): chưa đạt.** Chọn skill 89,7 % so với 93,7 %; 82 câu quy chế chấm luật 62 so với 60 nhưng
  trung vị thời gian +49 % (2 lần gọi model so với 1). Số liệu: nhật ký 5g trong tracker.
- **Chủ dự án quyết định sau đo lần 2 (2026-12-03):** nới tiêu chí độ trễ: chấp nhận câu quy chế chậm hơn (khoảng
  +1,3 s, 2 lần gọi model) để mọi tin nhắn đều qua agent, không giữ đường tắt `task_gate` (D1 gốc). Tiêu chí chọn skill
  chấm tay các ca hai đường lệch nhau thay vì chỉ so nhãn; nhãn trong `skill_choice.jsonl` không đổi.
- **Chấm tay đo lần 2:** 24 ca chỉ agent sai theo nhãn: 11 agent chấp nhận được (bước đọc trước khi lập nháp, hỏi lại
  khi thật sự thiếu, nhận ra hạn 20/11 đã qua), 5 còn tranh cãi, 8 sai thật; 10 ca chỉ chuỗi cũ sai đều sai thật. Tính
  cả ca tranh cãi là đúng thì agent 330 so với 328, là sai thì 325 so với 328: coi như ngang. Tám ca sai thật thuộc bốn
  nhóm cần sửa trước khi bật mặc định: (1) gõ hủy/tiếp tục bằng câu dài khi có nháp đang chờ; (2) hỏi thêm dù đã đủ
  ngày giờ, có lần tính sai thứ ra ngày; (3) "X ở đâu" và nơi ngoài trường đi sang chỉ đường, trái quyết định 5 của
  wayfinding; (4) chưa có thẻ quản lý skill. Danh sách ca: nhật ký 5g trong tracker.
- **Đã sửa bốn nhóm (sau cờ):** (1) tool `show_waiting_draft` hiện lại thẻ nháp đang chờ, sinh viên tự bấm duyệt hay
  hủy (agent không chốt hay hủy thay); (2) luật lịch: có ngày hay giờ thì `draft_calendar_change` ngay, không hỏi
  thêm; mục «Ngày» trong prompt ghi thứ của từng ngày tới hết tuần sau; (3) `show_directions` chỉ nhận đích mà route
  từ khóa nhận, còn lại trả về model; mô tả wayfinding thêm hai dòng «Không dùng khi»; (4) tool `open_skills`.
  Chưa đo lại.
- **Đo lần 3 (2026-12-03, sau `090c4c2`): đạt theo tiêu chí đã nới.** Chọn skill theo nhãn 325 so với 330 (92,9 % so
  với 94,3 %); chấm tay 15 ca chỉ agent sai thì chỉ wfn09 (A1) sai thật, và trong lượt thật `show_directions` trả nó về
  model. 82 câu quy chế chấm luật 59 so với 61; ba lần đo agent 63/62/59, chuỗi cũ 63/60/61 (trung bình bằng nhau), các
  câu lệch là cách chấm từ khóa. Trung vị +43 % (đã nới). Chờ chủ dự án quyết định bật mặc định.
- **Chủ dự án quyết định (2026-12-08): làm trần token D5 rồi bật cờ mặc định.** Đã làm: `AGENT_MAX_TOKENS` (mặc
  định 100.000 token cho các bước quyết định của một lượt; đo 04/12: khoảng 10.000 token mỗi bước) và
  `AGENT_MAIN_PATH` mặc định bật. Chuỗi cũ (route từ khóa, mô hình ý định, `select_skills`, golden prompt ý định) **chưa
  xóa**: vẫn chạy khi đặt `AGENT_MAIN_PATH=false` và cho lượt không có phiên; xóa là việc tiếp theo, cần chủ dự án
  duyệt và đo lại (trả phí, D6).

### 5h. Email soạn tự do trong chat (chủ dự án yêu cầu 2026-12-04)

Mục tiêu: sinh viên nhờ agent viết một email bất kỳ, không cần theo mẫu đơn (hỏi thầy cô, xin gặp, báo vắng…).
Agent soạn sẵn tiêu đề và nội dung trên một thẻ. Sinh viên sửa, bấm «Xem trước», rồi «Xác nhận gửi». Phạm vi chủ dự
án đã chốt: người nhận do sinh viên xác nhận trên thẻ, chỉ địa chỉ trong trường, không đính kèm, không đọc hộp thư.

**Hiện trạng chặn việc này:** `mail_send.PrepareRequest` chỉ nhận `template_id` + `fields`; server dựng `to`,
`subject`, `body` từ mẫu, và người nhận phải nằm trong bảng thủ tục (`recipient_allowlist`). Agent chỉ viết được thư
thành chữ trong câu trả lời.

**Nguyên tắc giữ nguyên:**
- Thư chỉ đi qua `mail_send.py` prepare → «Xác nhận gửi» → confirm: kế hoạch khóa bằng digest, xác nhận bằng
  id + nonce, dùng một lần, hết hạn sau `PLAN_TTL`; giới hạn tần suất và chặn gửi trùng 24 giờ dùng chung.
- Tool của agent không gửi, không prepare, không import `mail_send` / `mail_providers` (test F054 giữ nguyên danh
  sách cho phép). Tên tool không chứa `mail` hay `send` (`test_agent_tools_cannot_send_mail`).
- Model không chọn người nhận: địa chỉ cuối cùng là địa chỉ hiện trên thẻ lúc sinh viên bấm «Xem trước».
- Vẫn cần đủ ba điều kiện của `docs/student_mail.md` (cờ `STUDENT_MAIL_SEND_ENABLED`, OAuth client, tài khoản đã
  kết nối); thiếu thì thẻ chỉ còn «Mở ứng dụng email» (mailto) và «Sao chép».

**Việc cần làm:**
1. **Tool `compose_message`** (`app/skill_runtime/student_requests/agent_tools.py`, `drafts=True`,
   `main_path_only=True`). Tham số: `to` (tùy chọn), `subject` (≤ 200 ký tự), `body` (≤ 8.000 ký tự). Trả
   `Draft.response` với action mới `student_message_draft`. Không ghi gì, không gọi mạng.
   - Quy tắc điền sẵn người nhận: chỉ giữ `to` khi địa chỉ thuộc `hust.edu.vn` (kể cả tên miền con, như
     `school_account`) **và** xuất hiện nguyên văn trong lời của chính sinh viên ở lượt này (`ToolContext.goal`: goal
     và followup) hoặc trong bảng thủ tục. Địa chỉ lấy từ tệp đính kèm, kết quả tool hay model tự nghĩ ra bị bỏ, để trống ô cho sinh viên tự gõ
     (chống prompt injection chọn người nhận).
   - Tên sinh viên và MSSV trong lời ký lấy từ `USER.md` / hồ sơ nếu có, như bộ nhớ đang làm; không bịa.
2. **Endpoint prepare cho thư tự do** trong `mail_send.py`: `PrepareMessageRequest` (`to`, `subject`, `body`,
   `provider`; `extra="forbid"`, không có `attachments`) ở `POST /v1/student-requests/mail/prepare-message`, có
   `require_local_json`. Kiểm tra: một người nhận, đúng một `@`, tên miền `hust.edu.vn` hoặc tên miền con; tiêu đề một
   dòng, bỏ ký tự điều khiển; thân thư ≤ 8.000 ký tự. Sau đó dùng chung phần tạo `Plan`, digest, `confirm`, giới hạn
   tần suất, chặn trùng và `note_in_chat`. `summary` ghi rõ "thư do bạn soạn cùng trợ lý". `mail_send.py` hiện 483
   dòng: phần kiểm tra thư tự do sang `app/skill_runtime/student_requests/message_rules.py` nếu vượt khoảng 600 dòng.
3. **Thẻ `MessageDraftCard.tsx`** (`web/src/cards/`): ô Người nhận, Tiêu đề, Nội dung (sửa được), cảnh báo khi người
   nhận trống hay sai tên miền. Nút «Xem trước» gọi `prepare-message` và hiện bản đã khóa (người gửi, người nhận,
   tiêu đề, nội dung, digest). «Xác nhận gửi» gọi `confirm` như `MailSendBox`; sửa sau khi xem trước thì phải xem
   trước lại. Tách phần chọn tài khoản và xác nhận của `MailSendBox.tsx` thành thành phần dùng chung nếu cần. Màu chỉ
   dùng biến CSS.
4. **Prompt và skill:** thêm dòng tool vào thân `skills/student_requests/SKILL.md` (mục «Action và tool»;
   frontmatter không đổi, vì đổi `description` là đổi golden prompt ý định của cờ tắt), dòng việc có tác động trong
   prompt đường chính nêu `compose_message`. Sinh lại golden cờ bật; golden cờ tắt không đổi.
5. **Tài liệu:** `docs/student_mail.md` (luồng thư tự do, quy tắc người nhận), `skills/CLAUDE.md` (câu "không bao giờ
   thêm đường nào khác để gửi mail" vẫn đúng: endpoint mới nằm trong `mail_send.py` và vẫn qua «Xác nhận gửi»), golden
   `tests/golden/routes.txt` thêm một route.

**Test:**
- `tests/student_requests/test_student_mail_send.py`: thư tự do prepare → confirm gửi đúng nội dung đã khóa; từ chối người nhận ngoài
  `hust.edu.vn`, nhiều người nhận, xuống dòng trong tiêu đề, thân quá dài, khóa lạ (`attachments`, `cc`); nonce sai,
  hết hạn, dùng lại; chặn trùng chung với thư theo mẫu; cờ tắt thì 403.
- `tests/agent/test_agent_draft_tools.py`: `compose_message` bỏ địa chỉ không có trong lời sinh viên, bỏ địa chỉ ngoài
  trường, giữ địa chỉ sinh viên gõ; không import module mail; tên tool qua `test_agent_tools_cannot_send_mail`.
- `MessageDraftCard.test.tsx`: sửa sau xem trước thì khóa nút gửi; không có tài khoản kết nối thì chỉ còn mailto.
- Không chạy model trả phí; muốn thêm ca vào eval đường chính thì chờ chủ dự án cho phép (D6).

**Đã làm (2026-12-04, chưa commit):** đúng các mục trên. Khác kế hoạch: phần kiểm tra thư tự do nằm ngay ở
`message_rules.py` (dùng cho cả tool và `mail_send.py`), `mail_send.py` còn 519 dòng; thẻ có thêm «Sao chép»; xem lại
lịch sử thì thẻ chỉ còn chữ và mailto (hộp gửi cần lượt đang sống). Chưa chạy model thật.

**Đổi phạm vi (chủ dự án, 2026-12-04, sau khi làm):** thư tự do gửi được tới mọi địa chỉ, từ Outlook hay Gmail,
không chỉ `hust.edu.vn`. Vẫn đúng một người nhận, người nhận chỉ điền sẵn khi sinh viên tự viết địa chỉ đó, và chỉ
gửi sau «Xác nhận gửi». Người nhận ngoài trường có cảnh báo trên thẻ và trong kế hoạch. Thư theo mẫu không đổi (vẫn
theo bảng thủ tục).

**Ngoài phạm vi (chủ dự án chốt):** tệp đính kèm, nhiều người nhận, CC/BCC, đọc hay trả lời thư đến (cần thêm
quyền `gmail.readonly` / `Mail.Read`).

### Để sau: MCP thật (D3)
- Mở `POST /retrieval` thành server MCP chỉ đọc cho client ngoài, ví dụ Claude Code trên máy này.
- Cho phép thêm server MCP chỉ đọc vào danh mục tool, có danh sách cho phép, và duyệt khi bật lần đầu.

## 6. Thứ tự và phụ thuộc

| Giai đoạn | Phụ thuộc | Đổi hành vi người dùng thấy? |
|---|---|---|
| 5a | — | Không |
| 5b | — | Không (tool mới chỉ vòng agent dùng) |
| 5c | 5b | Có, nhưng chỉ với việc lịch đang đi qua vòng agent |
| 5d | 5c | Như trên |
| 5e | 5d | Chỉ khi bật cờ |
| 5f | 5c (có thể làm song song với 5d, 5e) | Có: trang "Về tôi", `/nho`, `/quen` |
| 5g | 5e, 5f, và D6 được duyệt | Có: vòng agent thành mặc định |
| 5h | 5d (tool `draft_*`) | Chỉ khi bật cờ và bật gửi mail: thẻ email soạn tự do |

## 7. Rủi ro

| Rủi ro | Cách giảm |
|---|---|
| Model nhỏ (Ollama `qwen2.5:7b`) chọn sai skill hoặc trả JSON hỏng | Tập ca chọn skill (5a). Ghi rõ model tối thiểu trong trang Cài đặt model. Lỗi thì `ModelFailed`, không đoán |
| Câu quy chế chậm hơn vì thêm 1–2 lần gọi model | Đo ở 5a và 5g. Đặt prompt ổn định ở đầu để dùng cache. Nếu không đạt thì giữ đường tắt (D1) |
| Model bỏ qua bước xác nhận | Tool không có quyền ghi: chỉ có `draft_*`. Việc thực hiện chỉ đi qua `TaskAgent` sau «Cho phép một lần» |
| Prompt injection từ tệp đính kèm, kết quả tool hoặc `SKILL.md` của user skill | Kết quả tool là dữ liệu, không phải chỉ dẫn (đã có trong prompt). `skill_view` không đọc skill ZIP. `redact_user_data` |
| Mất các ca đang đúng nhờ luật từ khóa | Giữ đường cũ sau cờ tới 5g. Mọi ca trong `evals/routing/` phải qua ở chế độ mới |
| Chi phí tăng | Trần token mỗi lượt (D5). Đo token mỗi lượt từ Langfuse |
| Thư tự do (5h) bị prompt injection đổi người nhận hay nội dung | Người nhận chỉ điền sẵn khi sinh viên tự gõ địa chỉ đó; người nhận ngoài `hust.edu.vn` có cảnh báo; nội dung khóa lúc «Xem trước», chỉ gửi khi sinh viên bấm «Xác nhận gửi»; giới hạn 3 thư/10 phút, 10 thư/ngày |
