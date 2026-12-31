# Vòng agent

Mọi tin nhắn của một cuộc trò chuyện (sau vài đường tắt trong code) chạy một vòng lặp: model chọn tool → app kiểm đầu vào
→ chạy → đưa kết quả vào lượt quyết định kế tiếp. Code: `app/core/chat/main_path.py` (định tuyến lượt),
`app/core/agent/runtime.py` (vòng lặp), `agent/tools.py` (danh mục tool), `agent/answer.py` (câu trả lời cuối),
`agent/run_end.py` (kết thúc và chạm trần).

## Trước vòng agent

`chat()` (`app/core/chat/api.py`) giữ các đường tắt theo thứ tự: câu trả lời của thẻ hỏi lại, từ chối mật khẩu, lọc an
toàn, lệnh `/hoi`, chat trong dự án, chào hỏi (model trả lời viết theo persona, không có mẫu cố định), tin thiếu
`session_id` / `request_id` (chỉ hỏi quy chế). Mọi tin còn lại vào vòng agent. Route từ khóa chỉ là gợi ý
`suggested_skill` cho model.

Ý định của lượt dựng bằng code (`main_path.turn_intent`): «tiếp tục» chạy lại việc đang giữ; «chốt» / «hủy» gõ tay khi có
bản nháp thì xác nhận hoặc hủy; tin trả lời câu agent vừa hỏi, tin bổ sung cho bản nháp đang mở và «làm nốt phần còn lại»
chạy tiếp run cũ; còn lại là run mới.

## Danh mục tool

- Tool của engine: `skill_view`, `ask_user`, `finish` (và `memory`, `session_search` cho trí nhớ, [memory.md](memory.md)).
  `ask` vẫn được nhận và đổi thành thẻ `ask_user` ([ask_user.md](ask_user.md)).
- Tool do skill khai báo trong `Skill.agent_tools` (hợp đồng `AgentTool`, `app/core/skills/api.py`). Tool nào có bản sinh
  đôi trên server `mcp_servers` thì mang tên `mcp__<server con>__<tool>`; thêm các tool đọc chỉ có ở server
  ([mcp_servers.md](mcp_servers.md)).
- Tool tệp trên máy khi sinh viên đã bật ([computer_files.md](computer_files.md)); tool tìm MCP server khi
  `MCP_DISCOVERY=true`.

Thứ tự trong prompt: tool đọc, `skill_view`, tool lập nháp, `ask_user`, `finish`. Model không nhận công cụ shell và không
tự gửi đăng ký hay mail.

**Skill nạp dần:** system prompt chỉ liệt kê id, tên, tool và câu tóm tắt của mỗi skill. Cần các bước hay giới hạn thì
model gọi `skill_view`: không có `file` thì nhận mô tả «Dùng khi / Không dùng khi» và `SKILL.md`, có `file` thì nhận một
tệp `references/` mà registry liệt kê; tối đa 8.000 ký tự một lần, không đọc được đường dẫn khác hay skill người dùng.

**Prompt quyết định** (`agent/system_prompt.py`, chữ ở `prompt_builder.py`): persona, giao thức chọn bước, danh mục tool
kèm schema, danh sách skill, «Về sinh viên», «Trí nhớ», ngày. Golden: `tests/golden/agent_system_prompt.txt`.

## Model

Model quyết định đi qua router model (vai `agent`, chọn ở Cài đặt model, [model_settings.md](model_settings.md)).
`INTENT_BASE_URL`, `INTENT_API_KEY`, `INTENT_MODEL` chỉ dùng khi `MODEL_SOURCE=env` (nhà phát triển và test). Mỗi quyết
định là một JSON; sai schema thì gửi lại cho model một lần kèm chỗ sai (tối đa 12 giây), sai lần nữa thì run
`interrupted`.

## Giới hạn mỗi lượt

| Biến | Mặc định | Ghi chú |
|---|---|---|
| `AGENT_MAX_STEPS` | 8 | 1–20 |
| `AGENT_MAX_SECONDS` | 120 | 30–600; model Ollama trên máy được 1.200 giây, model có `wait_for_quota` được 300 giây |
| `AGENT_MAX_TOKENS` | 180.000 | tổng token các lần gọi quyết định, lấy từ `usage` hoặc ước từ số ký tự |

Câu trả lời cuối là một lần gọi nữa, giới hạn bằng `max_tokens` riêng. Chạm trần giây, bước hay token thì không hỏi model
thêm bước nào: đã đọc được gì thì vẫn trả lời từ đó kèm một câu nói lượt đã hết gì, run thành `paused_limit` và «tiếp
tục» chạy lại với trần mới. Kiểm ngân sách giữa các bước, nên một tool đang chạy có thể vượt mốc giây.

Một bước có thể chạy thêm tối đa 3 tool đọc độc lập cùng lúc. Run giữ tối đa 20 bước; kết quả cũ quá 24.000 ký tự chỉ
còn một dòng trong ngữ cảnh quyết định. Cùng một lời gọi lặp lại sau khi đã có kết quả thì run kết thúc. Tham số sai
schema thì model đọc được lý do (`agent/tools.argument_error`), không kèm giá trị đã gửi.

## Bản nháp, thẻ và việc cần duyệt

- Tool lập nháp (`drafts=True`) kết thúc run. Bản nháp đi qua `TaskAgent.execute` nên hiện đúng thẻ «Cho phép một lần»
  như yêu cầu gõ tay; `draft_calendar` chỉ nhận `slot_id` của lần tìm gần nhất và đọc lại lịch trước khi lập bảng.
  `ToolRetry` vào quan sát để model chọn lại; `ToolStop` trả lời và chờ sinh viên.
- Tool của MCP server ngoài app hỏi trước bằng thẻ trong chat (`agent/calls.py`); run chờ, chỉ chạy khi bấm đúng thẻ.
- `ask_user` dừng run chờ câu trả lời rồi chạy tiếp ([ask_user.md](ask_user.md)).
- Một tin hai việc: thẻ thư hoặc mẫu đơn kết thúc run; câu hỏi đã tra được thì trả lời đứng trên thẻ, «làm nốt phần còn
  lại» chạy tiếp run cũ (`agent/rest.py`).
- Câu trả lời mời bấm một nút duyệt mà không có tool lập nháp nào chạy thì run chạy tiếp một lần để lập thẻ
  (`agent/card_claims.py`); vẫn vậy thì app ghi rõ là chưa có nút duyệt và chưa có gì thay đổi.

## Kết thúc lượt

- Tool của skill có `answer` và đã chạy thì tự viết câu trả lời. `search_regulations` dùng bộ viết câu trả lời quy chế
  trên đúng các đoạn đã tìm, giữ trích dẫn; không có đoạn có nguồn thì từ chối.
- Còn lại, model trả lời viết từ phần hiện của kết quả tool, với persona; chỉ địa chỉ có trong kết quả mới bấm được.
  Không có kết quả nào thì model nói app chưa làm được việc đó.
- Khi khung chat nghe stream, câu trả lời hiện dần.
- Việc từ ba bước trở lên, model có thể kèm `plan` (tối đa 6 mục) ở bước đầu; app hiện một lần mỗi run.

## Lưu trạng thái

Trạng thái run và kết quả tool nằm trong kho hội thoại; giữ 8 bản tóm tắt run trước. Kết quả đọc của câu trước được dùng
lại trong `READ_CACHE_MINUTES` (mặc định 60). Model lỗi hay bấm «Dừng» thì các bước đã đọc được giữ lại để «tiếp tục»;
app không tự gửi lại thao tác ghi ra ngoài. Dữ liệu lịch và hồ sơ mà tool đọc được gửi tới nhà cung cấp model đang chọn,
sau khi che thông tin cá nhân.

Test: `tests/agent/`.

## Chi phí một lượt (2026-12-16)

Mỗi lượt dựng phần cố định của system prompt, system message quyết định và danh mục tool một lần
(`system_prompt.turn_cache`); `recent`, `summary` và `earlier_reads` cũng đọc một lần. Tin nhắn quyết định xếp khóa từ
phần cố định cả lượt tới `observations` và `remaining_steps`, để cache prefix của nhà cung cấp dùng lại được tin nhắn của
bước trước. `PROTOCOL` nói cho model biết trường `parallel` ở mục «Các trường của JSON». Đo offline:
`scripts/measure_agent_turn_cost.py`; số đo ở `docs/bk_agent_progress.md`, mục «Chi phí một lượt của vòng agent».
