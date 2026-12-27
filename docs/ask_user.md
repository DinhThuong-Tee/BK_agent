# Hỏi lại sinh viên giữa chừng (`ask_user`, human in the loop)

Khi thiếu một thông tin thật sự quyết định kết quả, agent dừng lại và hỏi sinh viên ngay trong khung chat bằng một
thẻ câu hỏi, rồi chạy tiếp với câu trả lời mà không mất ngữ cảnh. Chỉ có trên đường chính (`AGENT_MAIN_PATH`); vòng
lịch cũ khi tắt cờ vẫn dùng `ask` dạng chữ (prompt của nó là golden chỉ đổi sau probe trả phí).

Code: `app/core/agent/questions.py` (tool, kiểm câu trả lời, lấy câu trả lời), `agent/runtime.py` (dừng và tiếp tục),
`chat/main_path.py` (định tuyến), `chat/api.py::answer_question` (kiểm trước khi chạy), `chat/routes.py`
(`GET …/messages`), `web/src/cards/AskUserCard.tsx` (thẻ). Test: `tests/agent/test_ask_user.py`,
`web/src/cards/AskUserCard.test.tsx`.

## Schema của tool `ask_user`

Đầu vào (`questions.AskUser`, các model ở `app/schemas.py`):

```json
{"questions": [
  {"id": "when", "question": "Bạn muốn học buổi nào?", "header": "Buổi học", "type": "single_choice",
   "options": [{"label": "Tối thứ 6", "description": "18:00–22:00", "recommended": true},
               {"label": "Sáng thứ 7"}]},
  {"id": "hours", "question": "Mỗi buổi mấy giờ?", "type": "number", "min": 1, "max": 4, "required": false}
]}
```

| Trường | Ràng buộc |
|---|---|
| `questions` | 1–4 câu, `id` khác nhau |
| `id` | `^[A-Za-z0-9_-]{1,40}$`, bắt buộc |
| `question` | 1–300 ký tự, bắt buộc |
| `header` | nhãn ngắn ≤ 24 ký tự, tùy chọn |
| `type` | `single_choice` \| `multi_choice` \| `text` \| `number` \| `confirm` (mặc định `text`) |
| `options` | chỉ cho `single_choice`/`multi_choice`: 2–4 lựa chọn `{label ≤ 80, description ≤ 200, recommended}`, label khác nhau, tối đa một `recommended` |
| `placeholder` | ≤ 80 ký tự |
| `min` / `max` | chỉ cho `number`, `min ≤ max` |
| `required` | mặc định `true` |

Không cần option «Khác»: mỗi câu lựa chọn và có/không luôn có hàng «Khác…» (câu `text`/`number` đã là ô nhập), và thẻ luôn có nút «Bỏ qua».
Đầu vào sai schema thành lỗi trong observations như mọi tool, và model chọn lại.

Câu trả lời (`ChatRequest.ask_user`, `AskUserAnswer`):

```json
{"question_id": "<uuid của thẻ>", "answers": {"when": {"value": "Tối thứ 6"}, "hours": {"other": "tùy hôm"}}}
{"question_id": "<uuid của thẻ>", "skipped": true}
```

`value` là label (single), danh sách label (multi), chữ, số hoặc `true`/`false` (confirm); `other` là chữ gõ ở
«Khác…». Model nhận kết quả của lần gọi `ask_user` đã chuẩn hóa, ví dụ
`{"answers": [{"id": "when", "question": "…", "answer": "Tối thứ 6"}]}`; câu không bắt buộc bị bỏ trống là
`"không trả lời"`.

## Agent quyết định khi nào hỏi

Mô tả tool (`questions.DESCRIPTION`) và `PROTOCOL` (`prompt_builder.py`, golden `tests/golden/agent_system_prompt.txt`):

- Chỉ hỏi khi thiếu một thông tin thật sự quyết định kết quả, hoặc ngay trước một việc khó hoàn tác mà yêu cầu còn
  mơ hồ.
- Không hỏi điều suy ra được từ `goal`, `recent`, `observations`, «Về sinh viên», hay điều đã có mặc định hợp lý (tối
  là 18:00–22:00, tuần tới bắt đầu thứ Hai tới…): khi đó tự chọn và nói rõ trong câu trả lời.
- Gộp mọi điều cần hỏi vào một lần gọi; ưu tiên `single_choice` với lựa chọn cụ thể.
- Việc không tool nào làm được thì `finish` và nói rõ, không dùng thẻ câu hỏi để thông báo.
- Có câu trả lời: làm tiếp đúng theo đó, không hỏi lại. `skipped`/`timed_out`: tự chọn mặc định hợp lý và nói rõ đã
  chọn gì; model viết câu trả lời cuối nhận `student_answers` cùng `ASKED_NOTE` (`agent/answer.py`).
- Quyết định `ask` kiểu cũ trên đường chính được đổi thành thẻ một câu `text`.

## Luồng dừng và tiếp tục

```
Trang chat                         Server (POST /v1/chat/stream, SSE)                 Kho chat (SQLite/PostgreSQL)
──────────                         ──────────────────────────────────                 ────────────────────────────
tin nhắn "Lập lịch ôn thi" ──────▶ lượt 1: vòng agent → model chọn ask_user
                                   questions.ask: work['question'] = {id, questions,
                                     asked_at, expires_at}; status needs_information ─▶ put_state (bền vững)
             ◀── step "Hỏi lại bạn", final {actions: [ask_user card]} ──
thẻ câu hỏi (đang chờ)                    … server có thể khởi động lại ở đây …
bấm «Tối thứ 6» ─────────────────▶ lượt 2: ChatRequest.ask_user {question_id, answers}
                                   chat/api.answer_question (trong khóa phiên):
                                     receipt đã có → trả lại câu trả lời cũ
                                     refusal(): 404 không có / 409 đã trả lời /     ◀─ get_state
                                       410 hết hạn / 422 sai schema → SSE error
                                   main_path.turn_intent → tiếp tục đúng run đó
                                   runtime._answered_question: questions.take lấy
                                     thẻ ra khỏi run, ghi kết quả ask_user vào trace,
                                     span Langfuse 'ask_user' (outcome, wait_seconds) ─▶ put_state
                                   vòng agent chạy tiếp → finish / bản nháp / hỏi tiếp
             ◀── steps…, final {answer} ──
thẻ chỉ đọc, hiện câu trả lời
```

Sự kiện SSE là các sự kiện sẵn có (`status`, `step`, `delta`/`replace`, `final`, `error`): thẻ đi trong
`final.actions` dưới dạng action `ask_user` `{question_id, questions, expires_at}`. Không có kết nối treo nào giữ câu
hỏi: trạng thái nằm trong state của phiên, nên khởi động lại server không mất câu hỏi đang chờ.

## Trường hợp biên

| Tình huống | Cách xử lý |
|---|---|
| Bấm «Bỏ qua» | kết quả `{"skipped": true, "instruction": SKIPPED}`; agent tự chọn mặc định và nói rõ |
| Gõ tin nhắn thay vì bấm thẻ | mọi tin nhắn gõ khi thẻ đang chờ (kể cả "tiếp tục", chào hỏi) tới run đó: `{"answered_by_message": …}`; model coi là câu trả lời hoặc yêu cầu mới thay câu hỏi và nói rõ hướng đã chọn |
| Thẻ của một tool tự hỏi (chỉ đường thiếu điểm đi) | không phải thẻ `ask_user`: run giữ `needs_information` và `asks` = tên tool; tin nhắn trả lời đúng câu đó (`AgentTool.takes_answer`, ví dụ «tôi ở bể bơi») làm tiếp run cũ, tin nhắn khác là yêu cầu mới |
| Quá hạn (`ASK_USER_TIMEOUT_MINUTES`, mặc định 60) | thẻ bị từ chối (410) và hiện «đã hết hạn»; tin nhắn gõ sau đó cho kết quả `{"timed_out": true, "message": …}` |
| Gửi trùng | cùng `request_id`: trả lại câu trả lời đầu (receipt); `request_id` khác: 409, agent không chạy lại |
| Sai `question_id` / sai phiên / thẻ của run cũ | 404 hoặc 409, không ghi gì, thẻ đang chờ giữ nguyên |
| Câu trả lời sai schema | 422 kèm lý do; thẻ mở lại để sửa |
| Nhiều câu hỏi | mỗi phiên chỉ một thẻ chờ (`work['question']` của run hiện tại); thẻ mới thay thẻ cũ, thẻ cũ thành chỉ đọc |
| Dừng giữa lượt trả lời | câu trả lời đã lấy vẫn được giữ cùng run (`interrupted`), "tiếp tục" làm tiếp |

## Hiện lại khi tải lại trang

`GET /v1/chat/sessions/{id}/messages` trả thêm `question` (thẻ đang chờ: `question_id`, `expires_at`, `expired`) và
`answered_questions` (`{question_id: {status, answers, at}}` của 30 thẻ gần nhất; `status` là `answered`,
`skipped`, `message` hoặc `timed_out`). Thẻ trong lịch sử vẫn trả lời được nếu nó là `question`; thẻ khác chỉ đọc,
hiện câu trả lời hoặc lý do đã đóng.

## Trên giao diện

Mọi câu hỏi lựa chọn (`single_choice`, `multi_choice`, cả `confirm` với hai hàng «Đồng ý» / «Không») dùng chung một kiểu: danh sách dọc, mỗi lựa chọn một hàng có dấu chọn ở đầu (tròn: chọn một, vuông: chọn nhiều), nhãn, «Nên chọn» cho lựa chọn `recommended` và mô tả. Hàng cuối luôn là «Khác…»: chọn nó thì ô nhập mở ngay dưới hàng đó. Thẻ chỉ có một câu chọn một (hoặc có/không) thì bấm hàng là gửi; còn lại chọn rồi bấm «Gửi» (cũng hiện khi chọn «Khác…»). `text`/`number` là ô nhập (number có min/max), Enter để gửi. Khi đang chờ, thẻ ghi «BK-Agent đang chờ bạn trả lời» và ô soạn tin gợi ý trả lời câu hỏi; focus vào
lựa chọn đầu, dùng được bằng Tab/Enter/Space, nút cao tối thiểu 44px và xếp dọc dưới 600px. Gửi xong thẻ chuyển chỉ
đọc ngay; câu trả lời đi thành một tin nhắn của sinh viên trong cuộc trò chuyện.

## Tracing

Lượt hỏi: span tool `ask_user` của bước đó có `input` là các câu hỏi, metadata `awaiting_answer` và `question_id`.
Lượt trả lời: một span tool `ask_user` (trong trace của lượt đó, cùng Session Langfuse của cuộc trò chuyện) có
`input` câu hỏi, `output` câu trả lời đã chuẩn hóa, metadata `question_id`, `outcome` và `wait_seconds` (thời gian
sinh viên đã chờ). Chữ đi qua `tracing.content`, nên chỉ ghi toàn văn khi Langfuse chạy ở localhost.
