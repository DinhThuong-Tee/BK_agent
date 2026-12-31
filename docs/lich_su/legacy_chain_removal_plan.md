# Kế hoạch gỡ chuỗi cũ (goal 4, bước 5g còn lại)

Trạng thái (2026-12-25): chủ dự án đã duyệt. Đã xong hết (R0–R8). Phạm vi R4/R5 đổi so với bản
dưới vì `chat/route_hint.py` (thêm ngày 2026-12-25) dùng route từ khóa và `gate.plain_question` trên đường chính,
xem «Thay đổi phạm vi» trước R4.

Nguồn: [agent_main_path_plan.md](../agent_main_path_plan.md) 5e/5g, [optimization_goals.md](../optimization_goals.md) goal 4,
code tại `7499545` (cây làm việc còn thay đổi chưa commit ở `agent/runtime.py`, `agent/tools.py`, `skills/api.py`,
`student_qa/…`, `tests/conftest.py`; các commit gỡ phải bắt đầu sau khi phần đó được commit).

## 1. Khi nào chuỗi cũ còn chạy, dù cờ đang bật

`chat/api.py::chat` gọi `main_path.takes(request, state)`. Hàm này trả về sai, nên lượt rơi xuống chuỗi `if` cũ, trong
ba trường hợp:

| Trường hợp | Chuỗi cũ làm gì hôm nay | Còn cần? | Thay bằng gì |
|---|---|---|---|
| Không có `session_id` hoặc `request_id` (API, `eval_regulations.py`, script) | `is_task` đúng → «cần session_id»; sai → route từ khóa → bộ chọn user skill → trả lời quy chế có nguồn (404 khi không có nguồn) | **Cần** phần trả lời quy chế và câu «cần session» | Một nhánh ngắn trong `chat()`: không phiên → trả lời quy chế như `/hoi` (giữ 404). Câu «cần session»: xem câu hỏi Q1 |
| Chờ ID Telegram (`awaiting_telegram_id`, `calendar_saved_waiting_telegram`) | Mô hình ý định: số ≥ 5 chữ số / «id là …» → `telegram_pair`; câu khác → mô hình ý định đoán | **Cần** phần nhận ID | Luật trong `main_path.turn_intent`: chờ ID và tin khớp regex ID hiện có → `Intent(telegram_pair)`; còn lại → `agent_run` như mọi tin (cờ chờ giữ nguyên tới khi ghép xong, `calendar_turns.py` tự xóa) |
| Có việc chưa rõ kết quả (`uncertain_task`) | «hủy» → bỏ theo dõi; «chốt»/«tiếp tục» → nhắc `UNCERTAIN_TASK`; câu khác → mô hình ý định | **Cần** ba câu điều khiển | Luật trong `turn_intent`: có `uncertain_task`, không có nháp: «hủy» → `cancel`, «chốt» → `confirm`, «tiếp tục» → `resume` (nhánh sẵn có trong `TaskAgent.execute`); câu khác → `agent_run` |

Ngoài ba trường hợp trên còn hai chỗ gọi `agent.handle` mà không có `FORCED_INTENT`, nên vẫn tới mô hình ý định:

- **Chat dự án gõ «chốt»/«hủy»** (`chat/api.py`, dòng `project_control`). Hôm nay `extract` trả `confirm`/`cancel`
  bằng `explicit_control` trước khi gọi model. Thay bằng `FORCED_INTENT = turn_intent(...)` giống đường chính.
- **Lượt không có `FORCED_INTENT` trong `TaskAgent.handle`**: sau thay đổi trên thì chỉ còn nút bấm (`request.control`)
  và MCP draft (có `FORCED_INTENT`). Nhánh gọi `task_intents.extract` bỏ được.

Các phần không đổi: mật khẩu, lệnh `/hoi`, chat dự án (trừ «chốt»/«hủy»), chào hỏi, MCP draft
(`app/core/mcp/drafts.py`), nút Xác nhận/Hủy, receipt và khóa phiên.

## 2. Danh mục: gỡ được và phải giữ

Số dòng tính trên `7499545` (đã làm tròn). Phần «giữ» là tên mà đường chính hoặc skill vẫn dùng.

| Mục | Ở đâu | Gỡ | Giữ (lý do) |
|---|---|---|---|
| Thân chuỗi cũ của `chat()` | `chat/api.py` (≈ dòng 330–441) | route từ khóa, `remind_pending`, bộ chọn user skill tự động, nhánh DeepAgents, `follow_up`, trả lời quy chế cho lượt có phiên (≈ 85 dòng) | nhánh quy chế cho lượt không phiên (≈ 25 dòng) |
| Route từ khóa | `chat/dispatcher.py` (38), `Route`/`Stage`/`Skill.routes` trong `skills/api.py`, `registry.keyword_routes`, hàm `match*` trong `skills/*/scripts/routing.py` | toàn bộ phần khớp từ khóa (≈ 150 dòng) | `routing.respond` (thẻ của `open_connections`, `open_request_form`, `open_projects`), `wayfinding/routing.destination` (dùng trong `show_directions`), `Turn`, `Match` |
| Mô hình ý định | `tasks/intents.py` (474) | `extract`, `semantic_extract`, `local_extract`, `fallback`, `calendar_read`, `complete_context`, `clarify_offers_rule`, `is_task`*, các regex OWN_*/PREREQ/ABOUT_FILE/BAD_GRADE, `IntentUnderstandingUnavailable` (≈ 370 dòng) | `explicit_control`, `control_core`, `RESUME_WORDS`, `mentioned_dates` (bộ nhớ quy chế), `option_choice` (đăng ký học phần) |
| Prompt ý định | `tasks/intent_prompt.txt` (59), golden `intent_system_prompt.txt` (210), `intent_actions.json`*, `IntentLine`/`Skill.intent_lines`, `registry.intent_skill_text`/`intent_action_text` | toàn bộ | `skill_bridge.intent_actions()`: `Intent.action` vẫn kiểm theo danh sách `TaskAction` |
| Luật lịch đọc bằng code | `tasks/calendar_rules.py` (415) | `simple_calendar`, `explicit_calendar_dates`, `calendar_followup`, `partial_calendar`, `reminder_as_command`, `next_occurrence`, `expand_half_hours`, `mark_series`, `fix_weekdays`… (≈ 350 dòng) | `calendar_command` (`student_requests.py`), `merge_event_change`, `stored_event_draft` (`task_calendar.py`) |
| Cổng bỏ qua mô hình ý định | `tasks/gate.py` (84) | toàn bộ | — |
| Bộ chọn user skill | `app/skill_runtime/custom_skills/skill_router.py` (120), import trong `app/main.py` | toàn bộ | `execute_skills` (tool `use_user_skill`) |
| DeepAgents thử nghiệm | `app/skill_runtime/student_qa/orchestrator.py` (185), `AGENT_ORCHESTRATOR_ENABLED`, `deepagents` trong `requirements.txt` | toàn bộ, nếu chủ dự án đồng ý (Q2) | — |
| Vòng lịch cũ của agent | `agent/runtime.py`: `MAX_STEPS`/`MAX_SECONDS` cũ, `_calendar_context`, `prompt_builder.LEGACY` (56) + golden `agent_decide_prompt_legacy.txt`, mọi `if agent_tools.main_path()` | nhánh cờ tắt (≈ 110 dòng) | nhánh cờ bật, không còn điều kiện |
| Cờ | `settings.agent_main_path`, `agent_tools.main_path()`, `task_agent._main_path()`, `AgentTool.main_path_only` (26 chỗ trong skill), `Skill.model_invocable` và kiểm tra trong `registry.py`, `.env.example` | toàn bộ | — |
| `TaskAgent._handle` | `tasks/task_agent.py` | nhánh gọi `extract` và các `except` của nó, nhánh tệp không lời, `clarify` «kết nối telegram», nháp `_ambiguous_time`, `answers_without_model` (≈ 70 dòng) | phần còn lại: receipt, bản nháp, xác nhận, `uncertain_task` |
| Script và eval | `eval_skill_choice.py`, `eval_routing_keywords.py`, `evaluate_intent_quality.py`, `eval_personal_calendar.py`, `probe_agent_workflow.py`, phía «cờ tắt» của `eval_agent_main_path.py`, `evals/routing/`, `evals/prompt_candidates/` phần LEGACY/ý định | chuyển vào `scripts/archive/` / `evals/archive/` kèm một dòng ghi lý do (không xóa kết quả đo cũ) | `eval_agent_main_path.py` chỉ còn đường agent |

\* Xem Q1.

Ước lượng: khoảng **1.500–1.700 dòng** trong `app/` + `skills/`, chưa tính test, golden và script. Số thật đo bằng
`git diff --stat` sau mỗi commit và ghi vào tracker.

## 3. Ảnh hưởng tới test

`tests/conftest.py` đặt `AGENT_MAIN_PATH=false` cho cả bộ test, nên phần lớn test chat đang kiểm chuỗi cũ. Đo offline
(không gọi model): chạy toàn bộ pytest với cờ bật (plugin tạm đặt biến môi trường sau conftest).

Kết quả đo ngày 2026-12-16, trên cây làm việc lúc đó:

- **Cờ bật, code chưa đổi: 102 test hỏng / 2.709 pass** (30 tệp). Các nhóm lớn: `routing/test_routing_conversations_eval`
  (15), `structure/test_dispatch_golden` (14), `personal_calendar/test_schedule_reminder_dispatch` (13),
  `skill_system/test_skill_routing` (10), `agent/test_agent_runtime` (8, vòng lịch cũ),
  `study_profile/test_study_profile_dispatch` (6). Còn lại là ca lẻ: route từ khóa (wayfinding, đơn, handoff), bộ chọn
  user skill, các test «flag off …».
- **Test vẫn pass nhưng đi qua chuỗi cũ** (plugin ghi `main_path.takes` trả về sai và mọi lần gọi
  `task_intents.extract`): **132 test trong 28 tệp**. Trong đó 115 test gọi mô hình ý định (giả) qua `agent.handle`
  hoặc trực tiếp; 15 test không có phiên; 2 test có trạng thái chờ ID Telegram. Tệp nhiều nhất là
  `routing/test_routing_conversations_eval` (64), `routing/test_routing_controls` (10) và
  `study_profile/test_profile_preview_checks` (6).
- **Test unit của các hàm sẽ gỡ** (regex lịch, `is_task`, cổng, golden ý định, route từ khóa, bộ chọn skill): tìm theo
  tên thì tối đa 106 tệp có nhắc tới. Con số này là cận trên, vì nhiều tệp chỉ nhắc tên trong docstring.
- Hợp lại: khoảng **120 trên 234 tệp test** cần đọc lại. Ước tính 40–60 tệp phải sửa thật, số còn lại chỉ đổi một dòng
  hoặc không đổi.

Nguyên tắc thay test (không nới assert, không xóa ca mà không có ca thay):

1. Ca kiểm **hành vi sinh viên thấy** (nháp, xác nhận, receipt, nhắc nháp đang chờ, `uncertain_task`, ghép Telegram,
   tệp đính kèm, dự án) chuyển sang đường chính với model giả `Decisions` của `tests/agent/test_agent_main_path.py`:
   model giả chọn tool lập nháp, phần sau (thẻ, xác nhận, thực hiện) chạy thật như cũ.
2. Ca kiểm **cách mô hình ý định hay luật từ khóa hiểu câu** (regex lịch, `is_task`, cổng, golden prompt ý định,
   route từ khóa) không còn đối tượng để kiểm. Ca nào giữ một yêu cầu sản phẩm thì thành ca của tool tương ứng (ví
   dụ «X ở đâu» ngoài trường → `show_directions` trả về model); còn lại xóa cùng code, ghi danh sách vào tracker.
3. Ca chỉ chạy được với cờ tắt nhưng kiểm thứ khác (mail, lịch, OCR…) mà tình cờ đi qua chuỗi cũ: gọi thẳng
   `agent.handle` với `FORCED_INTENT` hoặc gọi hàm skill, không qua `/v1/chat`.

## 4. Các commit (mỗi commit: toàn bộ pytest pass, số test và số dòng ghi vào tracker)

R0. **Mốc trước khi gỡ (không sửa code).** Chủ dự án chạy hoặc cho phép chạy
`eval_agent_main_path.py --with-model --part both` (khoảng 600 lần gọi model). Ghi kết quả của cả hai đường làm mốc.
Nếu đường agent tụt rõ so với `main_path_20261216_parallel.json` (chọn skill 318/350, QA đạt luật 59/82) thì dừng và
báo trước khi gỡ.

**Kết quả R0 (2026-12-16, đạt):** chọn skill 350 ca, đường agent 317 / chuỗi cũ 315. QA 82 câu, đường agent: đạt luật
64, từ chối đúng 6/6, hỏi lại đúng 8/9, recall nguồn 0,710, trung vị 6,34 s. Chuỗi cũ: 63, 6/6, 7/9, 0,732, 4,87 s. Lần
chạy đầu dừng ở ca 213 vì lỗi kết nối model; phần còn lại chạy bằng `--start 212`. Tệp:
`evals/agent/runs/main_path_20261216_r0_legacy_removal.log` (ca 1–212) và `…_rest.json`/`.log` (ca 213–352 + QA).

R1. **Đưa ba trạng thái và «chốt»/«hủy» của chat dự án về đường chính.** `turn_intent` thêm luật ID Telegram và
`uncertain_task`; `takes` bỏ `OLD_CHAIN_STATE`; chat dự án dùng `FORCED_INTENT`. Test mới trong
`tests/agent/test_agent_main_path.py`: gõ ID khi chờ → ghép (không gọi model nào); câu khác khi chờ ID → vòng agent,
cờ chờ còn; «hủy»/«chốt»/«tiếp tục» khi có `uncertain_task`; «chốt» trong chat dự án. Hành vi lúc cờ tắt chưa đổi.

**R1 đã làm (2026-12-16):** `main_path.control_intent` (một «chốt»/«hủy» gõ khi có nháp hoặc `uncertain_task`, không
thì None) dùng chung cho `turn_intent` và chat dự án; `turn_intent` đọc ID Telegram khi đang chờ
(`intents.telegram_id`, cùng mẫu với `extract`) và «hủy» kết thúc `uncertain_task` cả khi run đang hỏi. Khác trước
một điểm: trong chat dự án, «ok»/«chốt» khi không có gì chờ đi thẳng tới advisor, không gọi `agent.handle` trước (kết
quả như cũ); hai ca golden dispatch và `test_explicit_confirmation_wins_inside_project` sửa theo.

R2. **Lượt không phiên không cần chuỗi cũ.** Nhánh ngắn ở đầu `chat()` (sau `/hoi`, trước dự án): không phiên → trả lời
quy chế có nguồn hoặc 404 (+ câu «cần session» theo Q1). Test: câu quy chế không phiên có nguồn; câu không có nguồn →
404; tác vụ không phiên → câu «cần session» (nếu giữ).

**R2 đã làm (2026-12-16):** `chat_api.answer_without_turn` chạy sau chào hỏi cho mọi lượt thiếu `session_id` hoặc
`request_id`, cả khi cờ tắt: trả lời quy chế có nguồn (giữ ghi chú «steering») hoặc 404; tệp đính kèm không được đọc
(câu trả lời ghi rõ). Chào hỏi không phiên vẫn như cũ. Bảy test của bộ chọn user skill và route từ khóa đang gửi tin
không phiên được thêm `session_id` + `request_id` để vẫn kiểm chuỗi cũ tới R4; ca golden `regulations_without_session`
chỉ còn gọi `service.answer`.

R3. **Chuyển test sang cờ bật.** `tests/conftest.py` bỏ `AGENT_MAIN_PATH=false`; sửa từng nhóm test theo mục 3, mỗi
thư mục test một commit nhỏ nếu cần (R3a, R3b…). Code chưa đổi, nên các ca chuyển sang phải pass trên code hiện tại:
đó là bằng chứng hành vi không mất. Test của chuỗi cũ cần bật cờ tắt tạm thời bằng patch `agent_tools.settings`.

**R3 đã làm (2026-12-25):** `tests/conftest.py` đặt `AGENT_MAIN_PATH=true`. Ca hành vi chuyển sang đường chính
(model giả chọn tool; test lịch và hồ sơ học tập đặt ý định qua `main_path.turn_intent`); ca chỉ kiểm vòng lịch cũ,
route từ khóa trong `/v1/chat`, bộ chọn user skill và cờ tắt được xóa. Ba việc chuỗi cũ làm mà đường chính (mặc định
của app từ 2026-12-08) không làm, nên các ca đó không có ca thay:
1. Thẻ mẫu đơn sau một câu hỏi quy chế không còn ghi «Căn cứ từ câu trả lời trước» và không mang trích dẫn đó. **Đã sửa 2026-12-25.**
2. Câu hỏi nối tiếp lấy câu quy chế của lượt liền trước, không neo vào câu gốc của chuỗi câu nối tiếp. **Đã sửa 2026-12-25.**
3. Một lượt chỉ chạy một user skill; bộ chọn cũ có thể gộp hai. **Đã sửa 2026-12-25** (`more_skill_ids`).

**Thay đổi phạm vi (2026-12-25):** giữ `chat/dispatcher.py`, `Route`/`Stage`/`Skill.routes`, các hàm `match*` và
`tasks/gate.plain_question`: `chat/route_hint.py` dùng chúng để gợi ý skill cho model (không gọi model). R4 chỉ gỡ
thân chuỗi cũ của `chat()` và bộ chọn user skill; R5 gỡ phần còn lại của `gate.py` nếu không ai dùng.

R4. **Gỡ thân chuỗi cũ của `chat()`, route từ khóa và bộ chọn user skill.** `dispatcher.py`, `Route`/`Stage`,
`Skill.routes`, `match*`, `skill_router.py`, `follow_up.py` (nếu không còn ai dùng), test của chúng; sửa
`app/core/CLAUDE.md`, `skills/CLAUDE.md`, `skills/README.md`, `test_architecture_imports.py`.

R5. **Gỡ mô hình ý định.** Phần gỡ của `intents.py`, `gate.py`, `calendar_rules.py`, `intent_prompt.txt`, `IntentLine`,
golden `intent_system_prompt.txt` (và `intent_actions.json` nếu không còn kiểm gì), nhánh `extract` trong
`TaskAgent._handle`. Test: `Intent` vẫn từ chối action lạ; nút Xác nhận/Hủy và MCP draft chạy như cũ.

**R5 đã làm (2026-12-25):** gỡ mô hình ý định và các luật đọc lịch bằng code của nó (`intents.py`, `gate.py`,
`calendar_rules.py`, prompt và golden, `IntentLine`, `actions:` trong SKILL.md, nhánh `extract` và đoạn lọc mã học phần
của `TaskAgent._handle`). Đường chính (mặc định từ 2026-12-08) đã không dùng các việc sau, nên test của chúng được xóa
mà không có ca thay:
1. Gửi tệp không kèm chữ: không còn câu hỏi soạn sẵn, vòng agent tự xử lý. **Đã sửa 2026-12-25** (`main_path`).
2. «Thứ 3 hằng tuần»: code không còn sửa thứ do mô hình chọn. **Đã sửa 2026-12-25** (`student_words.py`).
3. Giờ không rõ sáng hay tối: code không còn chặn để hỏi, mô hình của vòng agent quyết định. **Đã sửa 2026-12-25**, chỉ hỏi khi lời sinh viên có đúng một mốc giờ.
4. Mã học phần sinh viên không gõ: không còn bị lọc khỏi bản nháp hồ sơ (bản nháp vẫn chờ xác nhận). Kiểm lại 2026-12-25: không tool nào của vòng agent ghi dữ kiện hồ sơ từ lời gõ hay tệp (chỉ `draft_save_marks`, mã do code đọc từ ctt-sis), nên không có gì để lọc; việc lưu hồ sơ từ lời gõ hay tệp hiện không có trong chat. **Đã sửa 2026-12-30** (tool `draft_profile_facts`, vẫn chờ xác nhận).
5. Lượt lỗi model không gắn lại `pending_draft` vào câu trả lời (xem lại nếu trang mất bản nháp đang chờ). **Đã sửa 2026-12-25.**

R6. **Gỡ vòng lịch cũ và cờ.** `LEGACY` + golden, `_calendar_context`, giới hạn cũ, mọi nhánh `main_path()`,
`main_path_only`, `model_invocable`, `settings.agent_main_path`, `.env.example`. Golden `agent_system_prompt.txt`
không được đổi (kiểm bằng test hiện có).

**R6 đã làm (2026-12-25):** gỡ `LEGACY` và golden của nó, ngữ cảnh và giới hạn của vòng lịch cũ, mọi nhánh
`main_path()`, `AgentTool.main_path_only`, `Skill.model_invocable` (skill chỉ có các bước dùng `agent_guide` để được miễn
«Dùng khi/Không dùng khi»), `AGENT_MAIN_PATH` trong `settings`, `.env.example` và test. `eval_agent_main_path.py` chỉ
còn đo đường agent (khóa kết quả vẫn là `on`). Golden `agent_system_prompt.txt` không đổi. Dòng `AGENT_MAIN_PATH` còn
trong `.env` của máy nào đó thì không còn tác dụng.

R7 đã làm (2026-12-25). **DeepAgents** (Q2 = gỡ): `orchestrator.py`, cờ, `deepagents` trong `requirements.txt`.

R8. **Script, eval, tài liệu.** Chuyển script ở mục 2 vào `scripts/archive/` (ghi lý do ở đầu tệp);
`eval_agent_main_path.py` chỉ đo đường agent; sửa `CLAUDE.md`, `app/core/CLAUDE.md`, `skills/CLAUDE.md`,
`scripts/CLAUDE.md`, `docs/current_architecture.md`, `docs/agent_runtime.md`, `docs/system_prompt.md`,
`agent_main_path_plan.md` 5g, `optimization_goals.md` (goal 4: xong). Tracker: số dòng giảm theo từng commit và tổng.

**R8 đã làm (2026-12-25):** `eval_skill_choice.py`, `evaluate_intent_quality.py`, `eval_personal_calendar.py`,
`probe_agent_workflow.py` vào `scripts/archive/`; `eval_routing_keywords.py` và `evals/routing/` giữ lại vì route từ
khóa còn gợi ý skill. Tài liệu hiện hành đã sửa.

Sau R8 có thể chạy lại eval trả phí chỉ cho đường agent để so với R0 (cần chủ dự án cho phép riêng); kết quả phải bằng R0
vì R4–R7 không đổi đường chính.

## 5. Câu hỏi cho chủ dự án

**Chủ dự án đã quyết (2026-12-16): cả ba theo đề xuất.** Q1 = (b), bỏ `is_task`: lượt không phiên luôn là câu hỏi quy
chế. Q2 = gỡ DeepAgents cùng `deepagents`, `langgraph`, `langchain-openai`. Q3 = R0 chạy `--part both`.

Sửa lý do ở Q2: `docs/framework_reuse.md` cho phép DeepAgents như một ngoại lệ, nên việc gỡ không phải vì trái quy tắc
framework. Lý do gỡ: sau R4 không còn đường nào gọi tới nó; cờ mặc định tắt và bản thử nghiệm chưa bao giờ làm xong; ba
thư viện chỉ tệp này dùng; nó trùng việc với `search_regulations` của vòng agent. R7 kiểm `framework_reuse.md` còn
nhắc tới ngoại lệ này thì sửa luôn.

- **Q1. Lượt không phiên gõ một tác vụ** («thêm lịch mai 9h» gửi qua API không có `session_id`): (a) giữ `is_task`
  (≈ 30 dòng + phần `calendar_command` nó dùng) để trả «cần session_id và request_id»; hay (b) bỏ, mọi lượt không phiên
  là câu hỏi quy chế (tác vụ đó nhận 404 «không tìm thấy căn cứ»). Đề xuất: (b). Giao diện chat luôn có phiên. Lượt
  không phiên chỉ đến từ script eval quy chế.
- **Q2. DeepAgents** (`AGENT_ORCHESTRATOR_ENABLED`, mặc định tắt, chỉ chạy trên chuỗi cũ): gỡ cùng thư viện
  `deepagents` không? Đề xuất: gỡ (lý do ở trên).
- **Q3. R0** cần khoảng 600 lần gọi model. Chạy đủ `--part both`, hay chỉ `--part choice` (rẻ hơn, nhưng không có mốc
  QA)?
