# Trace từng lượt chat bằng Langfuse (chạy trên máy)

Mỗi lượt chat thành một trace trong Langfuse, đọc từ trên xuống theo đúng thứ tự đã chạy:

```
chat-turn (agent)            input: tin nhắn · output: câu trả lời, nguồn · session: cuộc trò chuyện
├─ agent-init                từ lúc nhận tin tới bước đầu tiên (model đã chọn, lệnh, tệp đính kèm, dự án)
├─ intent (generation)       model hiểu yêu cầu: prompt, JSON trả về, token, thời gian
├─ Phân tích yêu cầu         mỗi bước khung chat hiện là một span, kèm dòng "tìm được gì"
├─ agent-run (agent)         vòng lặp agent (lịch, giờ trống…)
│  ├─ agent-decide (generation)   model chọn công cụ
│  ├─ read_schedule (tool)        tham số và kết quả của công cụ
│  ├─ agent-decide (generation)
│  └─ find_free_slots (tool)
├─ Tra cứu quy chế sinh viên: “…”
├─ regulations-search (retriever) câu tìm, các đoạn và nguồn, có GraphRAG hay không
└─ answer (generation)       model viết câu trả lời (stream: ghi cả đoạn khi viết xong)
```

Mã: [app/core/tracing.py](../app/core/tracing.py). Gắn vào: `chat_api.serialize_session` (trace của lượt),
`progress.report`/`detail` (bước), `routed_client.RoutedClient.create` (`app/core/models/client.py`) và `llm.make_client` (mọi lần gọi model),
`agent_runtime` (vòng lặp và công cụ), `StudentAdvisoryService.search` (tìm quy chế, cũng dùng cho `POST /retrieval`).
Langfuse lỗi hay tắt thì lượt chat chạy y như cũ.

## Dữ liệu nào vào trace

- Langfuse ở **máy này** (`LANGFUSE_BASE_URL` là `localhost`/`127.0.0.1`): ghi đủ, gồm câu hỏi, prompt gửi model, câu
  model trả, tham số và kết quả công cụ (lịch, hồ sơ học tập đã đọc), câu trả lời. Dữ liệu không rời máy.
- Langfuse ở **nơi khác** (Langfuse Cloud): chỉ tên bước, model, thời gian, số token, số đoạn/nguồn; không gửi chữ hay
  dữ liệu của sinh viên. `LANGFUSE_CAPTURE_CONTENT=true|false` trong `.env` ghi đè quy tắc này.
- Mỗi trường chữ cắt ở 20.000 ký tự.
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
