# Bộ nhớ của agent

Chủ dự án chốt ngày 2026-12-03: làm bộ nhớ giống Hermes Agent, chỉ chạy trên SQLite. Code chép từ
`T:\~\ref\hermes-agent` (giấy phép MIT) rồi sửa cho BK-Agent, không import từ thư mục tham khảo. Toàn bộ nằm trong
`app/core/memory/`.

| Lớp | Hermes | BK-Agent |
|---|---|---|
| Ngắn hạn: cuộc trò chuyện | `agent/context_compressor.py` | `memory/context.py` |
| Dài hạn: `USER.md` / `MEMORY.md` | `tools/memory_tool_store.py`, `tools/memory_tool.py` | `memory/store.py`, tool `memory` (`memory/tool.py`) |
| Tìm lại phiên cũ | `tools/session_search_tool.py` | tool `session_search` (`memory/tool.py`) |
| Review nền | `agent/background_review.py` | `memory/review.py` |
| Tìm ghi chú theo từng tin | (Claude: tự tìm phần đã lưu liên quan) | `memory/recall.py` |
| Dreaming (OpenClaw `docs/concepts/dreaming.md`) | | `memory/dreaming.py` |
| Tự học cách dùng skill | `agent/background_review.py` (`_SKILL_REVIEW_PROMPT`) | `memory/skill_review.py`, `memory/skill_lessons.py` |
| Quét nội dung độc | `tools/threat_patterns.py` | `memory/threats.py` (thêm mẫu tiếng Việt) |

## 1. Cuộc trò chuyện (ngắn hạn)

- Nguồn là bảng `chat_messages` (bản ghi đầy đủ mọi lượt), không còn là `state['history']` (11 tin, chỉ cho các bộ
  phân loại cũ, vẫn giữ nguyên).
- `context.conversation(session)` trả về `summary` (tóm tắt các lượt cũ, bảng `chat_summaries`, có `upto_id`) và
  `recent` (tối đa 16 tin sau đó, ≤ 12.000 ký tự, mỗi tin ≤ 2.000).
- Ai đọc nó (qua `context.for_prompt()` / `as_messages()`, phiên của lượt do `chat_api.one_turn` đặt vào
  `context.turn_session`):
  - model quyết định của vòng agent (đường chính): `recent`, `summary` trong JSON;
  - model viết câu trả lời (`agent/answer.py::write`): `recent`, `summary`; `WRITE_TASK` cho dùng ngữ cảnh khi sinh viên
    hỏi lại điều đã nói, nhưng ngữ cảnh không phải nguồn về quy chế;
  - câu trả lời xã giao (`chat_api.small_talk_answer`): các lượt thành tin nhắn chat.
  - Câu trả lời quy chế giữ nguyên bộ viết có nguồn và cách nối câu hỏi tiếp theo cũ.
- **Nén** (`context.compact`, sau lượt, trong nền): khi có ≥ 24 tin, ≥ 16.000 ký tự hoặc ≈ 5.000 token sau bản tóm tắt, phần cũ (trừ
  10 tin cuối) được model `agent` gộp vào bản tóm tắt; lần sau cập nhật bản cũ chứ không viết lại. Cấu trúc tóm tắt:
  «Sinh viên đã cho biết», «Đã trao đổi», «Đã làm», «Còn dang dở».
  - Phần giữ nguyên văn luôn bắt đầu bằng một tin của sinh viên (`split_point`), không cắt câu hỏi khỏi câu trả lời.
  - Bản tóm tắt bị cắt hoặc có dưới 2 trong 4 mục thì hỏi lại một lần; vẫn hỏng thì không đổi gì (`usable`, theo «safeguard»
    của OpenClaw).
  - Trước khi thay phần cũ, `review.flush` rút điều đáng nhớ từ nó, chỉ khi `review_every` > 1 (bằng 1 thì đã đọc từng tin).
  - Số tin và số token ước tính lưu ở bảng `chat_compactions`; `GET …/messages` trả `compaction`, trang chat hiện vạch «Đã
    tóm tắt N tin cũ» (`web/src/chat/CompactionDivider.tsx`). Tin cũ vẫn còn đủ trong lịch sử.
- Mọi chữ gửi model đi qua `pii.redact_user_data` như trước (email, số điện thoại, tên người khác bị che), nhưng
  **họ tên của chính sinh viên được giữ** (chủ dự án, 2026-12-03), để bộ nhớ lưu được họ tên đầy đủ:
  - câu tự giới thiệu ngôi thứ nhất ở đầu tin nhắn hoặc đầu mệnh đề ("tôi là Đỗ Văn Thượng", "Chào bạn, tên mình
    là …") không bị che (`pii.self_names`);
  - tên có trong `USER.md` và họ tên ở trang Cá nhân hóa được giữ ở mọi tin nhắn sau (`pii.own_names`, đặt cho mỗi
    lượt trong `chat_api.begin_memory` và cho việc nền trong `review.run`, từ `store.own_names()`);
  - vẫn che: "họ tên: …" (có thể là người khác, như trong mẫu đơn), "bạn em là …", "thầy Đinh Công Minh".

## 2. `USER.md` / `MEMORY.md` (dài hạn)

- Thư mục `data/memories/`:
  - `USER.md`: sinh viên là ai, giới hạn 1.400 ký tự;
  - `MEMORY.md`: ghi chú của agent, giới hạn 2.200 ký tự;
  - `config.json`: bật/tắt, giới hạn, `review_every`;
  - `pending.json`: đề xuất sửa/xóa chờ duyệt;
  - `.lock`: khóa tệp.
- Các mục trong một tệp cách nhau bằng `\n§\n`. Ghi tệp nguyên tử (tệp tạm rồi đổi tên), có khóa luồng và khóa tệp.
  Tệp tồn tại mà không đọc được thì từ chối ghi, để khỏi xóa mất bộ nhớ.
- **Tool `memory`** (chỉ trên đường chính, khi bộ nhớ bật):
  - Tham số `{target: user|memory, operations: [{action: add|patch|remove, content?, old_text?}]}`. Cả lô áp dụng hoặc
    không gì cả; giới hạn chỉ tính trên kết quả cuối.
  - Đầy thì add bị từ chối kèm các mục hiện có, để model gửi lại một lô có xóa/rút gọn.
  - Chọn mục bằng `old_text`: trùng nguyên mục trước, rồi chuỗi con, rồi bản đã gập dấu nháy/gạch. Khớp nhiều mục thì
    từ chối.
  - Không cho xóa hết tệp trong một lô (trừ lô chỉ có một remove).
- **Lượt có tệp đính kèm hoặc có đọc lịch Google** là ngoại lệ: mọi thay đổi bộ nhớ chờ sinh viên duyệt, và lượt xem lại chạy nền không đọc câu trả lời
  viết từ lịch Google ([google_calendar.md](google_calendar.md), mục «Model nào được nhận lịch Google»).
- **Không duyệt từng lần:** bộ nhớ chỉ ghi trên máy, không tác động ra ngoài, nên không qua thẻ xác nhận (quy tắc duyệt
  của repo dành cho lịch, lớp, mail, Google). Ghi bộ nhớ cũng không hiện thành bước trong chat, và câu trả lời
  không nhắc tới việc đã ghi nhớ (chủ dự án, 2026-12-03: `agent/runtime.py`; kết quả tool `memory` không vào `results`
  của model viết câu trả lời, `WRITE_TASK` dặn không nhắc tới bộ nhớ); sinh viên xem, sửa, xóa trong Cá nhân hóa → Bộ
  nhớ.
- **Kiểm tra trước khi ghi:**
  - `threats.scan` (chèn lệnh, rút dữ liệu, ký tự ẩn, bí mật viết cứng; có mẫu tiếng Việt như "bỏ qua mọi chỉ dẫn
    trước");
  - `pii.contains_secret` (mật khẩu, OTP, token, khóa API).
  Mục đã nằm trên đĩa mà khớp mẫu thì hiện trong prompt dưới dạng `[BLOCKED …]`.
- **Bản chụp theo cuộc trò chuyện**: lượt đầu của cuộc trò chuyện chụp hai tệp vào `state['memory_snapshot']`
  (`store.conversation_snapshot`). `agent/system_prompt.py` (qua `store.format_for_system_prompt`) đặt khối «# Trí nhớ» ở tầng volatile như Hermes:
  sau «# Nhiệm vụ của lượt này» và «# Về sinh viên», trước dòng ngày. Khác Hermes: tool `memory` của vòng agent ghi thành công thì chụp lại ngay
  (`store.refresh_snapshot`, `agent/runtime.py`; 2026-12-04, sau lỗi "tôi là Đinh Đức Thượng" rồi "tôi là ai" vẫn
  ra tên cũ). Bấm Dừng sau lần ghi đó vẫn giữ bản chụp mới. Điều review nền ghi chỉ vào prompt từ cuộc trò chuyện sau.
- **Ghi chú theo chủ đề** (chủ dự án, 2026-12-14, theo cách bộ nhớ của Claude: điểm chính theo chủ đề, không chép
  tin nhắn): mục của `MEMORY.md` có dạng «[Chủ đề] dd/mm/yyyy: điểm chính», chủ đề trong `store.TOPICS` (Học tập, Lịch,
  Đăng ký học phần, Đơn và mail, Quy chế, Khác). Hai đường ghi:
  - **Ngay, bằng code, không gọi model** (`store.note_done`): bản nháp sinh viên xác nhận và đã làm xong
    (`task_agent.remember_done`: tên việc, số lượng, tối đa 3 tên lịch hoặc mã lớp; không giờ, không điểm) và mail đã gửi
    (`mail_send.confirm`: chỉ tiêu đề, không địa chỉ). `MEMORY.md` đầy thì ghi chú có ngày cũ nhất bị bỏ trước; dòng
    không có ngày (sinh viên hoặc agent ghi) không bao giờ bị bỏ ở đây. Từ 2026-12-30 phần thêm của review nền và của giấc mơ cũng
    vậy (`store._room_for`), nhưng chỉ bỏ ghi chú việc đã làm hay đã hỏi; điều sinh viên muốn về lâu dài thì giữ. Trước đó bộ nhớ đầy
    thì mọi ghi chú nền bị từ chối.
  - **Review nền sau mỗi tin** (mục 4): rút điểm chính của việc đã làm, điều sinh viên quan tâm, quy ước lâu dài.
  Ghi chú vào prompt từ cuộc trò chuyện sau (bản chụp); trong cuộc đang chat, các lượt gần nhất đã có việc đó.
- **Bộ nhớ theo dự án** (chủ dự án, 2026-12-14, theo cách bộ nhớ dự án của Claude): mỗi dự án học tập có ghi chú riêng
  `data/memories/projects/<id>.md` (target `project:<id>`, giới hạn như `MEMORY.md`, khối «GHI CHÚ CỦA DỰ ÁN NÀY»).
  - Chat trong một dự án đọc `USER.md`, `MEMORY.md` và ghi chú của dự án đó; chat thường và dự án khác không đọc.
  - Dự án của lượt: `chat_api.turn_project` (`project_id` của yêu cầu, hoặc dự án đã gắn với phiên), đặt vào
    `store.turn_project` trong `begin_memory`; review nền nhận lại nó (`review.run(..., project)`).
  - Trong chat dự án, ghi chú (`store.note_done`, phần `memory` của review) vào dự án đó (`store.notes_target`); điều
    về sinh viên (`user`) vẫn vào `USER.md` chung.
  - Trang Bộ nhớ liệt kê ghi chú của từng dự án (`GET /v1/memory` → `projects`, sửa bằng
    `PUT /v1/memory/project/{id}`); xóa dự án thì xóa ghi chú và đề xuất chờ duyệt của nó
    (`store.delete_project_memory`).
- **Tìm ghi chú liên quan theo từng tin** (chủ dự án, 2026-12-15, theo cách bộ nhớ của Claude; `memory/recall.py`):
  mỗi tin, các mục của `USER.md`, `MEMORY.md` và ghi chú dự án của chat được xếp hạng với tin nhắn bằng các từ chung
  (gập dấu, bỏ từ phổ biến và từ chủ đề, không gọi model). Chỉ lấy mục **mới hơn bản chụp** (review nền, việc vừa xác
  nhận, cuộc khác vừa ghi), vì bản chụp đã mang mọi mục có từ đầu cuộc nên không lặp lại. Tối đa 3 mục, 600 ký tự, điểm
  ≥ 2 (một từ dài từ 5 chữ trở lên tính 2); mục khớp mẫu nguy hiểm bị bỏ. Kết quả là khối «# Ghi chú liên quan» ngay sau
  «# Trí nhớ». `chat_api.begin_memory` đặt tin của lượt vào `recall.turn_query`; ngoài lượt hoặc lỗi thì không có khối.
- Kết quả tool `memory` có `entries` (bộ nhớ sau khi ghi) và `previous_entries` (chữ cũ của mục bị sửa/xóa).
- Vòng agent trên đường chính: model gửi lại đúng bước đã có kết quả (ví dụ cùng một patch bộ nhớ) thì chuyển sang
  `finish` và trả lời, không dừng với câu "đã dừng để tránh lặp".
- Khi «Trí nhớ» khác với «Về sinh viên» (trang Cá nhân hóa), «Về sinh viên» đúng.
- Bộ nhớ không trở về như cũ khi bấm Dừng: một lần ghi đã xong vẫn giữ (dữ liệu cục bộ, như Hermes).

## 3. `session_search`

- Tool đọc, chỉ trên đường chính, chỉ khi chat ở SQLite (`CHAT_DATABASE_URL` trống). Không gọi model, trả về tin nhắn
  thật.
- Bảng ảo FTS5 `chat_search` trong `data/chat.sqlite3`. Nội dung được gập dấu (`routing_text.fold`), nên "thuong" tìm
  được "thượng".
  - `record_exchange` ghi chỉ mục cùng lúc với tin nhắn.
  - Tin cũ được đánh chỉ mục một lần khi mở tệp.
  - `delete_conversation` xóa cả chỉ mục và bản tóm tắt.
- Cách gọi:
  - `query`: tìm trong mọi cuộc trò chuyện;
  - `query` + `session_id`: tìm trong một cuộc;
  - chỉ `session_id`: đọc lại cuộc đó (tối đa 30 tin: 4 đầu và các tin cuối).
- Kết quả được hiện cho model viết câu trả lời (`agent_tools.render_result`).

## 4. Review nền

- `chat_api.one_turn` gọi `review.after_turn(session)` khi lượt đã có câu trả lời. Một thread nền cho mỗi phiên chạy
  `context.compact` rồi `review.review`: cứ mỗi `review_every` (mặc định 1 từ 2026-12-14, trước là 10) tin của sinh viên, một lần gọi model
  `agent` đọc các lượt gần đây cùng bộ nhớ hiện tại và trả JSON `{"user": [...], "memory": [...]}`.
- Prompt chép quy tắc của Hermes: mỗi điều vào đúng một nơi; chỉ lưu điều có căn cứ trong hội thoại; không suy đoán;
  không biến yêu cầu một lần thành sở thích; không chắc thì bỏ qua.
- Khác Hermes (chủ dự án, 2026-12-14): model đọc 3 lượt gần nhất (nguồn có «HÔM NAY») và ghi `memory` theo dạng
  «[Chủ đề] ngày: điểm chính» bằng lời của nó, không chép nguyên văn; không ghi việc đã xác nhận (code đã ghi), số liệu,
  giờ lịch, nội dung tệp hay địa chỉ email. Mỗi tin một lần gọi model `agent` chạy nền; lượt đến khi review trước của
  cùng phiên chưa xong thì bị bỏ qua.
- Lệnh add được áp dụng. Lệnh patch/remove vào `pending.json`, gắn với nguyên văn mục lúc đề xuất, và chờ sinh viên bấm
  «Áp dụng» / «Bỏ». Nếu mục đã đổi thì không áp dụng.
- Không bao giờ đổi chat, trạng thái hay lượt nào; lỗi (kể cả `ModelFailed`) chỉ ghi log. Tắt bằng
  `MEMORY_BACKGROUND=false`; test tắt sẵn trong `tests/conftest.py` và tự gọi `review.run` / `context.compact`.

## 5. Dreaming

Mỗi ngày nhiều nhất một lần, khi đã `DREAM_IDLE_MINUTES` (30) phút không có lượt chat và lần trước cách ≥ 20 giờ. Chạy ở
thread riêng để không làm trễ nhắc lịch. Một lượt tốn một lần gọi model `agent`; không có tin mới thì không gọi.

1. **Light** (code): tin của sinh viên từ mốc lần trước (tối đa 400 tin, 20 cuộc), bỏ tin trùng, thêm bản tóm tắt, đếm từ có ở
   nhiều cuộc. Chat trong dự án bị bỏ qua: ghi chú dự án không được lẫn vào bộ nhớ chung.
2. **REM + Deep** (model): chủ đề nổi bật và thao tác trên `MEMORY.md`.
3. **Cổng** (`gate`): thêm phải dẫn cuộc trò chuyện làm căn cứ; sửa/xóa phải trúng mục đang có; xóa tối đa 25% số mục.

Thêm thì ghi ngay; gộp, sửa, xóa chờ sinh viên duyệt. `MEMORY.md` trước khi ghi được chép vào `data/memories/dreams/` (giữ 7
bản, nên mục vừa xóa còn trong đó tới khi bản cũ bị thay). Nhật ký `DREAMS.md` giữ 30 đoạn, không bao giờ là nguồn của bộ
nhớ. Model lỗi thì nhật ký ghi lại và lần sau đọc lại cùng các tin. Tắt: công tắc ở trang Bộ nhớ hoặc `MEMORY_DREAMING=false`.

## 6. Tự học cách dùng skill

- Sau lượt, nếu tin cuối của sinh viên sửa agent hoặc nêu cách muốn làm («không phải thế», «lần sau…», «từ giờ…»), một lần gọi
  model `agent` rút bài học «Khi …, …» cho skill mà lượt đó dùng. Không có tín hiệu thì không gọi model.
- Bài học nằm ở `data/memories/skills/<id>.md` (1.200 ký tự mỗi skill, 240 mỗi bài), **không sửa `SKILL.md` của repo**: golden và
  `scripts/lint_skills.py` giữ nguyên. Model đọc nó trong `skill_view` (`lessons`) và khối «# Bài học khi dùng skill».
- Thêm thì ghi ngay, sửa/xóa chờ duyệt (cùng một thay đổi chỉ chờ một lần; model được báo các đề xuất đang chờ; nhiều đề xuất khác nhau cho một bài học thì trang Trí nhớ gộp vào một thẻ, áp dụng một cái thì các cái còn lại bị bỏ); qua cùng bộ quét với bộ nhớ. Bài học không bỏ được bước duyệt: việc duyệt do code giữ.

## API và giao diện

- `GET /v1/memory`: hai kho, mức dùng, đề xuất chờ duyệt, cài đặt.
- `PUT /v1/memory/settings`: `{enabled, review_every}`; `review_every` = 0 thì tắt review.
- `PUT /v1/memory/{user|memory}`: `{entries}`, danh sách do sinh viên sửa.
- `POST /v1/memory/pending/{id}`: `{approve}`.
- `POST /v1/memory/dream`: «Mơ ngay». `PUT /v1/memory/skills/{skill}`, `POST /v1/memory/skills/pending/{id}`: bài học skill.
- Giao diện là mục «Bộ nhớ» trong trang Cá nhân hóa (`web/src/pages/MemorySection.tsx`). Mục mới nhất hiện trên cùng; trong tệp vẫn là cũ trước, mới sau.

## Test

`tests/persona_memory/test_memory.py`: kho, quét nội dung, bản chụp, nén, tìm kiếm, review, và một cuộc chat trên đường chính nhớ được
trong cùng cuộc trò chuyện và sang cuộc mới. `web/src/pages/MemorySection.test.tsx`: trang Bộ nhớ.
