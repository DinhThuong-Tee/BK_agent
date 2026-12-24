# Agent nhiều bước — giai đoạn 1

BK-Copilot giữ luồng đơn bước cho lệnh lịch/đăng ký thông thường. Yêu cầu tìm giờ trống
hoặc đọc lịch rồi lên lịch được phân loại `agent_run`, chạy vòng lặp chọn công cụ →
kiểm tra đầu vào → thực thi → đưa kết quả vào lượt quyết định kế tiếp.

Danh mục (`app/core/agent/tools.py::catalog`) gồm tool của engine (`skill_view`, `ask`, `finish`) và tool do skill
khai báo trong `Skill.agent_tools` (hợp đồng `AgentTool` trong `app/core/skills/api.py`): `search_regulations`
(student-qa), `read_schedule`, `find_free_slots`, `draft_calendar` (personal-calendar, từ 5d) và `read_graph`
(study-profile). Tool đọc đứng trước, rồi `skill_view`, tool lập nháp (`drafts=True`), `ask`, `finish`. Khi bật
`AGENT_MAIN_PATH` có thêm hai tool lập nháp: `draft_registration` (academic-registration: bản nháp đăng ký/hủy lớp đi
đúng `TaskAgent.registration`; học phần cũng thành bản nháp chờ «Cho phép một lần», rồi chạy ở trang Đăng ký học phần của ctt-sis) và
`open_request_form` (student-requests: `Draft.response` là thẻ mẫu của route từ khóa; không điền hộ, không gửi). Tool có `uses_context` nhận `ToolContext`: giờ của lượt và `scratch` của run (`find_free_slots` giữ các
khung ở đó cho `draft_calendar`). Tool lập nháp trả `Draft`; engine chạy hook `before_intent` rồi
`TaskAgent.execute`, nên bản nháp đi đúng card «Cho phép một lần» như yêu cầu gõ tay. `ToolRetry` (Google không đọc
được, `slot_id` lạ hoặc chồng nhau) vào quan sát để model chọn lại; `ToolStop` (lịch vừa đổi dưới bản nháp) trả lời
và chờ sinh viên. Ba tool chỉ có khi
bật `AGENT_MAIN_PATH` (giai đoạn 5b của [agent_main_path_plan.md](agent_main_path_plan.md)): `read_timetable`
(timetable-lookup), `estimate_progress` (academic-progress, chỉ tính từ điểm đã lưu) và `list_user_skills`
(custom-skills). Mỗi tool của skill tự viết tiêu đề bước, chi tiết bước và phần hiện cho sinh viên. AI không nhận công
cụ shell hay quyền tự gửi đăng ký.

Skill nạp dần (2026-12-03, theo `skills_tool` của Hermes Agent): context mỗi bước có `skills` = id, tên và câu tóm
tắt của các skill có sẵn. Cần biết các bước hay giới hạn của một skill thì model gọi `skill_view` (chỉ đọc): không có
`file` thì nhận `description` + thân `SKILL.md`, có `file` thì nhận một tệp `references/` mà registry liệt kê. Id và
tên tệp được kiểm theo danh sách, nên không đọc được đường dẫn khác hay skill ZIP của người dùng; tối đa 8.000 ký tự
một lần. Nội dung đó chỉ để model đọc, không hiện trong câu trả lời.
Prompt của bước quyết định (`app/core/agent/system_prompt.py`, chữ trong `prompt_builder.py`): khi tắt `AGENT_MAIN_PATH` là prompt phân loại JSON cũ
(`LEGACY`, giữ từng byte, golden `tests/golden/agent_decide_prompt_legacy.txt`), skill và danh mục tool đi trong
context. Khi bật (giai đoạn 5c của [agent_main_path_plan.md](agent_main_path_plan.md)), system prompt là persona chung
(`build_decision_prompt`, theo 3 tầng của Hermes: danh tính, kỹ năng, cách làm việc, giới hạn → system message
`build_decision_system_message` gồm giao thức chọn bước và danh mục tool kèm schema → «# Các skill» (mỗi skill một dòng: id,
tên, lệnh, tool, câu tóm tắt; từ `registry.agent_skill_entries`), «Về sinh viên», «Trí nhớ», ngày, «# Ngày»); context bỏ `catalog` và `skills`. Từ 2026-12-04 (chủ dự án
yêu cầu, theo Hermes Agent) phần «Dùng khi / Không dùng khi» không còn trong prompt: model gọi `skill_view` để đọc nó
trước khi chọn tool của một skill, trừ các trường hợp prompt có quy tắc riêng (trò chuyện, bộ nhớ, quy chế, lịch, bản
nháp đang chờ, skill mở rộng). Prompt này khoảng 32 KB (trước đó khoảng 43 KB), giống nhau suốt lượt và suốt ngày (chỉ dòng ngày và mục «Ngày» ở cuối đổi), golden `tests/golden/agent_system_prompt.txt`.
Giới hạn mỗi lượt trên đường chính (D5): `AGENT_MAX_STEPS` (8), `AGENT_MAX_SECONDS` (120) và `AGENT_MAX_TOKENS`
(180.000): tổng token các lần gọi model quyết định của lượt, lấy từ `usage` của endpoint (không có thì ước từ số ký
tự, `runtime.used_tokens`). Chạm trần thì không hỏi model thêm bước nào, run thành `paused_limit` và «tiếp tục»
chạy lại với trần mới; câu trả lời cuối (`answer.py`) là một lần gọi nữa, giới hạn bằng `max_tokens` riêng.
JSON quyết định sai schema được gửi lại cho model một lần kèm chỗ sai (tối đa 12 giây, 2026-12-19); sai lần nữa thì run
`interrupted`.
Chạm trần giây, bước hay token (`agent/run_end.py`, 2026-12-19): đã đọc được gì thì vẫn trả lời từ đó, kèm một câu nói lượt đã hết gì
(`partial`), run vẫn là `paused_limit` để «tiếp tục»; kết quả đọc có `last` hoặc bước `finish` thì trả lời như thường
và run `completed`. Chưa đọc được gì thì chỉ báo chạm trần như trước.

Một tin hai việc (2026-12-23): thẻ thư hoặc mẫu đơn kết thúc run, nên có hai cách giữ việc còn lại. Tin có câu hỏi và
run đã tra quy chế thì câu trả lời có nguồn đứng trên thẻ (`run_end.with_answer`, thêm một lần gọi model trả lời).
Tin sau là «làm nốt phần còn lại» thì run cũ chạy tiếp với goal ban đầu (`agent/rest.py`); thẻ thư hoặc mẫu đơn đã mở
bị từ chối một lần nếu model gọi lại. «tiếp tục» vẫn như cũ.

`AGENT_MAIN_PATH` mặc định bật từ 2026-12-08 (bước 5g); đặt `false` để quay về chuỗi cũ. Khi bật, vòng agent là đường chính của chat (`app/core/chat/main_path.py`, giai đoạn 5e): mọi tin
nhắn có phiên sau các đường tắt (mật khẩu, lệnh `/hoi`, dự án, chào hỏi) chạy ở đây, ý định của lượt dựng bằng
code; bản nháp đang chờ được giữ khi agent trả lời câu chen giữa. Tool `use_user_skill` chạy skill mở rộng qua
`execute_skills`.
Kết thúc lượt (`finish`): khi tắt cờ, app hiện kết quả các tool như cũ. Khi bật (5d, `app/core/agent/answer.py`):
- tool của skill có `answer` và đã chạy trong lượt thì tự viết câu trả lời. `search_regulations` dùng bộ viết câu trả
  lời quy chế (`service.answer_searched`) trên đúng các đoạn bước tìm kiếm đã lấy (`retrieval/api.py` nhớ 16 lần tìm
  gần nhất trong bộ nhớ tiến trình), giữ trích dẫn và luật link; không có đoạn có nguồn thì từ chối như `/hoi`, không
  gọi model;
- còn lại, model `agent` viết câu trả lời từ phần hiện của kết quả tool, với persona; chỉ địa chỉ có trong kết quả mới
  bấm được. Không có kết quả tool nào thì model nói app chưa làm được việc đó, không tự làm thay;
- lượt có cả hai (quy chế và tool khác): câu trả lời có dẫn nguồn đứng trước (giữ trích dẫn và link), model `agent` viết
  phần còn lại từ kết quả các tool kia, được báo phần quy chế đã trả lời (`answered_above`); link bấm được là của phần
  quy chế cộng địa chỉ có trong kết quả các tool kia.
Khi khung chat đang nghe stream, câu trả lời của model `agent` hiện dần (`progress.answer_text`), 64 ký tự cuối được
giữ lại tới khi xong; câu trả lời cuối thay toàn bộ. Việc từ ba bước trở lên: ở bước đầu model có thể kèm `plan` (tối đa
6 mục ngắn); app hiện một bước loại `plan` («Kế hoạch: … → …») một lần mỗi run, lưu ở `agent_run.plan`. Không có danh
sách `todo` riêng: các bước tool sau đó là phần đã làm. Cờ tắt thì `plan` bị bỏ qua.
Trần mỗi lượt khi bật cờ: `AGENT_MAX_STEPS` (mặc định 8) và `AGENT_MAX_SECONDS` (120); khi tắt cờ vẫn là 6 bước / 90
giây.
Đây là phiên bản tập trung vào đọc lịch, tìm trống, lập bản nháp và đọc đồ thị riêng;
chưa điều phối tùy ý mọi ứng dụng hoặc chuỗi thao tác HUST.

Ví dụ: “Xem lịch tối tuần tới, tìm một tiếng trống để ôn toán, nhắc trước 20 phút.”
Agent đọc dữ liệu cần thiết, tính khoảng trống bằng Python và đưa bảng dự kiến.
`draft_calendar` chỉ được dùng với `slot_id` do công cụ vừa trả về, kiểm tra lại lịch
trước khi lập bảng; chưa lưu sự kiện. Người dùng chốt qua luồng hiện có để lưu.
Mọi sự kiện vẫn qua kiểm tra trùng lịch của TaskAgent trước khi ghi.

Phạm vi mặc định là lịch học/cá nhân đã lưu trên máy; không coi lịch chưa nhập là
đã biết. `scope=all` yêu cầu đọc thêm Google đã kết nối, báo lỗi nếu chưa kết nối.
Tìm tối đa 31 ngày, 12 gợi ý đầu tiên, lưới giờ 30 phút trong khung được yêu cầu.
Tham số sai schema thì model đọc được lý do cụ thể (`agent/tools.argument_error`), không kèm giá trị đã gửi.
Trên đường chính, giờ trống tìm ở tin trước vẫn dùng được khi sinh viên đồng ý ở tin sau; `draft_calendar` đọc lại lịch
trước khi lập bảng. Bản nháp bị từ chối được gửi lại y hệt sau khi run đọc thêm được dữ liệu.
Chưa tìm khoảng qua nửa đêm. Lịch lặp và các lần lặp bị loại trừ được tính từ dữ liệu thật.

Mỗi lượt tối đa 6 bước và ngân sách điều phối 90 giây, giới hạn timeout cho từng
lời gọi AI. Kiểm tra ngân sách giữa các bước; lời gọi công cụ đồng bộ đang chạy có
thể vượt mốc ngân sách trước khi trả về. Kết quả lỗi, công cụ không được cấp hoặc
lặp cùng đầu vào không được biến thành thông báo thành công. Hết ngân sách hoặc
AI lỗi thì lưu tiến trình và cho tiếp tục; không tự gửi lại thao tác ghi bên ngoài.

Trạng thái và kết quả công cụ nằm trong SQLite hội thoại. Giữ tối đa 6 quan sát gần
nhất cho run hiện tại và 8 bản tóm tắt run trước. Dữ liệu lịch/đồ thị được gửi tới
nhà cung cấp AI phân tích lệnh khi chạy agent. Sau khi người dùng chọn, phần hiểu
yêu cầu và điều phối dùng `rouyea98/qwen3.8-max` qua XAH, cấu hình riêng bằng
`INTENT_BASE_URL`, `INTENT_API_KEY`, `INTENT_MODEL`; mỗi bước AI có tính phí.
API key được tham chiếu từ `XAH_API_KEY` trong `.env`, không ghi vào mã nguồn.
Khi đổi endpoint mà chưa cấp key tương ứng, hệ thống không gửi key nhà cung cấp cũ.

Khi mở công việc khác, giữ tối đa 10 bản nháp chờ trong `task_archive`.
“Xem các công việc đang giữ” → `tasks_list`; “quay lại việc ôn toán” → `task_switch`
với ID lấy từ ngữ cảnh thật. Tác vụ khôi phục mất cờ xác nhận cũ. Đọc lịch không
ghi đè bản nháp đang chờ. Đây là bộ nhớ dữ kiện/tác vụ, chưa có tóm tắt ngữ nghĩa
toàn bộ hội thoại hoặc tự nhớ mọi đối tượng sau khi danh sách vượt giới hạn.

Kiểm thử offline:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_agent_runtime.py
```

# Indexing đầy đủ với cấu hình hiện tại

Sau khi đã có index, ưu tiên [quy trình sửa có kiểm tra đầu ra](index_repair.md).
Các lệnh CLI dưới đây không cài quality gate riêng và chỉ nên dùng để chẩn đoán cấu hình.

Chạy trong `T:\Studen_Rag`:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m graphrag index --root . --method standard --dry-run --skip-validation
.\.venv\Scripts\python.exe -X utf8 -m graphrag index --root . --method standard --skip-validation
```

Lệnh đầu kiểm tra cấu hình offline, không gọi API kiểm tra model và không chạy pipeline. Lệnh thứ hai gửi tài liệu
trong `input/` đến nhà cung cấp đã cấu hình, phát sinh phí và ghi lại các bảng trong
`output/`; sao lưu `output/` trước nếu cần giữ phiên bản đồ thị cũ.
`-X utf8` giúp đọc/ghi log tiếng Việt đúng trên Windows.
Indexing dùng `rouyea98/qwen3.8-max`; embedding tài liệu và truy vấn GraphRAG dùng
`text-embedding-3-small` (từ 2026-12-19, xah.io hết bán `3-large`), kho riêng 1536 chiều.
Hai endpoint đã được thử riêng bằng dữ liệu giả. `--skip-validation` bỏ các lời gọi
kiểm tra kết nối tự động cho mọi model (kể cả model query cũ); cấu hình vẫn được
đọc và kiểm tra kiểu. Bỏ cờ này nếu muốn GraphRAG kiểm tra kết nối tất cả model.
Cấu hình input đọc Markdown UTF-8 và 13 loại thực thể phải khớp `config/entity_schema.json`.

Không dùng `scripts/index_entities.py` cho cấu hình đầy đủ này: script cũ chỉ chấp
nhận extraction-only, không tạo vector hoặc community report.

Giai đoạn 1 chưa thêm hàng đợi theo phiên, tiến trình SSE, dịch vụ Windows hay khảo
sát selector HUST thật. Nhắc lịch do Google Calendar làm, không cần app đang chạy.

## Chi phí một lượt (2026-12-16)

Trên đường chính, mỗi lượt dựng phần stable của system prompt, system message quyết định và danh mục tool một lần
(`system_prompt.turn_cache`); `recent`, `summary` và `earlier_reads` cũng đọc một lần. Tin nhắn quyết định xếp khóa từ
phần cố định cả lượt tới `observations` và `remaining_steps`, để cache prefix của nhà cung cấp dùng lại được tin nhắn
của bước trước. Một bước có thể chạy thêm tối đa 3 tool đọc độc lập cùng lúc (`Decision.parallel`,
`runtime._read_batch`); `PROTOCOL` nói cho model biết trường này ở mục «Các trường của JSON». Đo offline:
`scripts/measure_agent_turn_cost.py`; số đo ở `docs/bk_agent_progress.md`, mục «Chi phí một lượt của vòng agent».
