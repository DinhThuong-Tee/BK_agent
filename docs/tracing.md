# Trace từng lượt chat bằng Langfuse (chạy trên máy)

Một cuộc trò chuyện là **một Session** trong Langfuse (`session_id` = id cuộc trò chuyện, không sinh mới mỗi lượt);
mỗi lượt (một tin nhắn → câu trả lời cuối) là **một trace**. Mọi lần gọi model, mọi tool và việc nền sau lượt đều
là observation con trong trace của lượt đó, đọc từ trên xuống theo đúng thứ tự đã chạy:

```
chat-turn (agent)            input: tin nhắn · output: câu trả lời, nguồn · session: cuộc trò chuyện · user: LANGFUSE_USER_ID
├─ agent-init                từ lúc nhận tin tới bước đầu tiên (model đã chọn, lệnh, tệp đính kèm, dự án)
├─ <bước khung chat hiện>    mỗi progress.report là một span, kèm dòng "tìm được gì"
├─ agent-run (agent)         vòng lặp agent
│  ├─ agent-decide (generation)   input: messages đủ · output: {reasoning, content} · token (input, cache, output, suy luận, total) · giây
│  ├─ mcp__mcp_servers__school_week (tool)   input: tham số · output: kết quả
│  │  └─ mcp_servers/school_week (tool)       lời gọi tới tiến trình mcp_servers (8001): tham số, kết quả, mã lỗi
│  ├─ agent-decide (generation)
│  ├─ mcp__mcp_servers__school_week (tool)   level ERROR · status: "ToolRetry: <lời của tool>"; vòng agent đi tiếp
│  ├─ search_regulations (tool)
│  │  └─ regulations-search (retriever)      câu tìm, các đoạn và nguồn
│  ├─ agent-decide (generation)              tool "finish"
│  └─ agent-answer (generation)              câu trả lời (stream: ghi cả đoạn khi viết xong)
└─ memory-after-turn (chain)  việc nền sau lượt (thread riêng), vẫn trong trace này
   ├─ memory-compaction (generation)
   └─ memory-review (generation)
```

- **Reasoning:** khi model trả `reasoning_content` hoặc `reasoning` (DeepSeek, Qwen, OpenRouter, Ollama), output của
  generation là `{"reasoning": …, "content": …}` (có `tool_calls` nếu model gọi tool kiểu OpenAI); không có thì output
  là chữ trả lời như cũ. Token: `input`/`output` không gồm phần cache và phần suy luận, hai phần đó là `input_cached_tokens` và
  `output_reasoning_tokens`, `total` là số nhà cung cấp tính (không bị cộng hai lần). Độ dài phần suy luận vào `metadata.reasoning_chars`.
- **Lỗi:** model hay tool lỗi thì observation có level ERROR và `status_message` = loại lỗi kèm lời của nó (đã che bí
  mật); Dừng là WARNING. Tool lỗi kiểu `ToolRetry` không dừng lượt: model đọc lời đó và chọn bước khác.
- **Không đứt trace:** context (OpenTelemetry, contextvars) theo sang mọi thread của lượt: bước chậm
  (`progress.interruptible`), tool đọc song song, prefetch, và việc nền sau lượt (`tracing.carried`). Một tool đang
  chạy là observation hiện hành (`tracing.within`), nên những gì nó gọi (tiến trình `mcp_servers`, tìm quy chế, model)
  nằm dưới nó.
- Ngoài lượt chat (API `POST /retrieval`, nút kiểm tra kết nối model) mỗi lần gọi vẫn thành trace riêng, không có
  session: đó không phải cuộc trò chuyện.
- **Link trong chat (2026-12-18):** khi Langfuse chạy trên máy (`localhost`), `tracing.trace_url()` cho địa chỉ
  `…/project/<id>/traces/<trace id>` của lượt; `progress.note_trace` lưu nó cùng câu trả lời (`trace_url`), và trang chat
  hiện «Mở trace ↗» dưới «Đã làm N bước». Mã project được hỏi một lần trong thread nền, nên lượt đầu sau khi mở app có thể
  chưa có link; lượt chat không bao giờ chờ mạng vì việc này. Langfuse ở nơi khác thì không có link.

Mã: [app/core/tracing.py](../app/core/tracing.py) (module duy nhất nói chuyện với Langfuse). Gắn vào:
`chat_api.serialize_session` (trace của lượt), `progress.report`/`detail` (bước), `routed_client.RoutedClient.create`
(`app/core/models/client.py`) và `llm.make_client` (mọi lần gọi model), `agent_runtime` (vòng lặp và tool),
`mcp/server_link.call` (lời gọi tới `mcp_servers`), `StudentAdvisoryService.search` (tìm quy chế, cũng dùng cho
`POST /retrieval`), `memory/review.after_turn` (việc nền). Langfuse lỗi hay tắt thì lượt chat chạy y như cũ: mọi lệnh
gọi Langfuse đều được bọc, và khi tắt mọi hàm là no-op. Khi app tắt, `tracing.shutdown()` (lifespan của
`app/main.py`) gửi nốt trace còn lại.

## Bật tracing

Trong `.env`:

| Biến | Ý nghĩa |
|---|---|
| `LANGFUSE_ENABLED` | `true` để bật; thiếu một trong hai key thì vẫn tắt |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | cặp key của dự án (`scripts/langfuse_local.py env` in ra) |
| `LANGFUSE_BASE_URL` | `http://localhost:3000` cho Langfuse trên máy (`LANGFUSE_HOST` cũng được đọc) |
| `LANGFUSE_CAPTURE_CONTENT` | tùy chọn, `true`/`false` ghi đè quy tắc "chỉ ghi chữ khi ở localhost" |
| `LANGFUSE_USER_ID` | tùy chọn, `user_id` của mọi trace (một nhãn; không đặt tên thật nếu gửi đi nơi khác) |

Khởi động lại BK-Agent, chat vài lượt, rồi mở http://localhost:3000 → dự án BK-Agent → Sessions (một dòng mỗi cuộc
trò chuyện) hoặc Tracing. Test: `tests/core/test_tracing.py`, `tests/core/test_tracing_session.py` (một cuộc trò
chuyện hai lượt qua `/v1/chat` với model giả: một session, hai trace, không trace mồ côi, thứ tự quyết định → tool →
quyết định, tool lỗi ERROR, reasoning, việc nền trong trace của lượt).

## Dữ liệu nào vào trace

- Langfuse ở **máy này** (`LANGFUSE_BASE_URL` là `localhost`/`127.0.0.1`): ghi đủ, gồm câu hỏi, prompt gửi model, câu
  model trả, tham số và kết quả công cụ (lịch, hồ sơ học tập đã đọc), câu trả lời. Dữ liệu không rời máy.
- Langfuse ở **nơi khác** (Langfuse Cloud): chỉ tên bước, model, thời gian, số token, số đoạn/nguồn; không gửi chữ hay
  dữ liệu của sinh viên. `LANGFUSE_CAPTURE_CONTENT=true|false` trong `.env` ghi đè quy tắc này.
- Mỗi trường chữ cắt ở 20.000 ký tự.
- **Bí mật luôn bị che** trước khi gửi, ở mọi chế độ (`tracing.redact`): giá trị của khóa tên `api_key`, `token`,
  `password`, `secret`, `authorization`, `cookie`, `X-BK-Agent-Key`…, và chữ có dạng key/token ở bất cứ đâu
  (`sk-…`, `pk-lf-…`, `Bearer …`, token Google `ya29.…`/`1//…`, token bot Telegram, `password=…`) thành `[đã che]`.
  Lời lỗi trong `status_message` cũng qua bước này, và chỉ gửi khi trace được ghi chữ (ở nơi khác chỉ có loại lỗi).
- Đường DeepAgents cũ vẫn có trace riêng tối giản (`app/skill_runtime/student_qa/telemetry.py`).

## Chạy Langfuse trên máy

Cần Docker Desktop. Mã nguồn Langfuse clone từ GitHub vào `T:\~\ref\langfuse` (docker-compose.yml của họ, image bản 4).

```powershell
git clone --depth 1 https://github.com/langfuse/langfuse.git T:\~\ref\langfuse   # một lần
.\.venv\Scripts\python.exe -X utf8 scripts/langfuse_local.py up       # tải image (vài GB lần đầu) và chạy
.\.venv\Scripts\python.exe -X utf8 scripts/langfuse_local.py status   # container và UI đã sẵn sàng chưa
.\.venv\Scripts\python.exe -X utf8 scripts/langfuse_local.py env      # 4 dòng LANGFUSE_* để chép vào .env
.\.venv\Scripts\python.exe -X utf8 scripts/langfuse_local.py down     # dừng; dữ liệu còn trong volume Docker
```

- Lần `up` đầu tạo `data/langfuse/langfuse.env` (không commit): mật khẩu ngẫu nhiên thay cho các giá trị `CHANGEME`
  của compose, tắt telemetry của Langfuse, tạo sẵn tổ chức và dự án «BK-Agent», cặp key API và tài khoản đăng nhập
  `owner@bk-agent.local` (mật khẩu: `LANGFUSE_INIT_USER_PASSWORD` trong tệp đó).
- [ops/langfuse/compose.override.yml](../ops/langfuse/compose.override.yml): chỉ mở `127.0.0.1:3000` (giao diện, API)
  và `127.0.0.1:9090` (MinIO, nơi SDK tải media lên). Postgres, Redis, ClickHouse chỉ trong mạng Docker (cổng 5432 của
  máy là PostgreSQL riêng). Không chạy AI gateway.
- Container có `restart: always`: bật lại cùng Docker Desktop. Không cần thì `down`.
- **Đổi email hay mật khẩu đăng nhập:** Langfuse chỉ đọc `LANGFUSE_INIT_USER_*` khi tạo tài khoản lần đầu, và nút
  «Change Password» của nó gửi mã qua email (bản cài này không gửi mail). Vì vậy:
  - `scripts/langfuse_local.py password`: gõ mật khẩu mới hai lần (không hiện ra), hoặc `--generate` để lấy mật khẩu
    ngẫu nhiên; script ghi vào tài khoản và vào `langfuse.env`;
  - sửa tay `LANGFUSE_INIT_USER_EMAIL`/`LANGFUSE_INIT_USER_PASSWORD` trong `langfuse.env` rồi chạy
    `scripts/langfuse_local.py sync`.

  Mã băm bcrypt (cost 12) được tính bằng chính thư viện của Langfuse trong container `langfuse-web`, rồi ghi vào bảng
  `users` của Postgres. Tổ chức, dự án và trace giữ nguyên.

Sau khi chép 4 dòng vào `.env` (`LANGFUSE_ENABLED=true`, `LANGFUSE_BASE_URL=http://localhost:3000`, hai key), khởi
động lại BK-Agent rồi mở http://localhost:3000 → dự án BK-Agent → Tracing. Mỗi cuộc trò chuyện là một Session.
