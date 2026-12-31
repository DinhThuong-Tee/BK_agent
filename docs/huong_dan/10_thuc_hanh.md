# 10. Thực hành đọc code

[Về mục lục](00_muc_luc.md)

## 1. Chuẩn bị

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000   # chỉ server
.\.venv\Scripts\python.exe -X utf8 bk_agent.py                            # app desktop
cd web; npm install; npm test; npm run build
```

Chưa build web thì mọi trang trả 503. Không chạy cùng lúc với app BK-Copilot cũ.

## 2. Đi từng dòng một công cụ: `find_place`

Công cụ nhỏ nhất và đủ mọi phần. File
[handler.py](../../mcp_servers/tools/campus/find_place/handler.py):

```python
from mcp_servers.services.wayfinding import directions, places   # logic nằm ở services

def run(arguments: dict, context) -> dict:                        # chữ ký chung của mọi handler
    text = arguments["text"]                                      # không cần kiểm: executor đã kiểm theo schema
    found = places.find(text)                                     # tìm địa điểm trong dữ liệu trên máy
    if found is None:                                             # không thấy: nói rõ phạm vi, không đoán
        return {"found": False, "text": f"Chưa nhận ra «{text}» trong khu Bách khoa. {directions.SCOPE}"}
    latitude, longitude = found.place.point
    return {"found": True, "text": directions.where(found), "lat": latitude, "lon": longitude}
```

Đi kèm là `tool.yaml`:

| Phần | Ý nghĩa |
|---|---|
| `name`, `description` | model đọc để quyết định có gọi không |
| `inputSchema` | `text` dài 1–120 ký tự, cấm khóa lạ |
| `outputSchema` | bắt buộc có `found` và `text`; sai là lỗi `INTERNAL` |
| `annotations.readOnlyHint` | chỉ đọc |
| `timeout_s: 10` | quá 10 giây là `TIMEOUT` |
| `runs: local` | chạy ngay trong server |
| `agent_prompt` | chữ mà vòng agent của app đọc |

Đường đi của câu "D9 ở đâu?":

```
chat/api.py -> main_path -> agent.handle -> runtime._loop
  -> decide(): model chọn mcp__campus__find_place {"text": "D9"}
  -> mcp_tools -> server 8001 -> executor.call -> handler.run -> places.find
  -> kết quả vào trace -> model viết câu trả lời -> SSE -> giao diện
```

Để ý bốn lớp kiểm: schema đầu vào, công tắc quyền, thời hạn, schema đầu ra. Handler nhờ vậy rất ngắn.

## 3. Lộ trình đọc theo tuần

| Chặng | Đọc | Tự trả lời |
|---|---|---|
| 1 | `bk_agent.py`, `desktop/shell.py`, `app/main.py` | Ai mở cổng 8001? Việc gì chạy nền lúc khởi động? |
| 2 | `app/schemas.py`, `app/core/http_guard.py` | Yêu cầu từ trang web lạ bị chặn ở dòng nào? |
| 3 | `app/core/chat/api.py` từ hàm `chat` | Thứ tự kiểm tra và vì sao mật khẩu đứng trước? |
| 4 | `app/core/chat/main_path.py` | Gõ "chốt" khi không có nháp thì sao? |
| 5 | `app/core/skills/api.py`, `skills/registry.py` | Khai báo sai thì lỗi lúc nào? |
| 6 | `app/core/agent/tools.py`, `runtime.py` | Kể năm cách một run kết thúc |
| 7 | `app/core/tasks/task_agent.py`, `app/agent/confirmations.py` | Khi nào một bản nháp bị bỏ? |
| 8 | `student_qa/regulations/`, `service.py` | Khi nào hệ thống từ chối trả lời? |
| 9 | `mcp_servers/core/` | Khác nhau giữa `TIMEOUT` và `INTERNAL`? |
| 10 | `web/src/pages/ChatPage.tsx`, `chat/runs.ts`, `cards/` | Chuyển trang giữa lúc đang trả lời thì sao? |

## 4. Bài tập

Làm trên một nhánh git riêng.

1. **Đọc:** vẽ lại sơ đồ một lượt chat mà không nhìn tài liệu.
2. **Quan sát:** đặt `print` hoặc breakpoint trong `decide`, hỏi một câu, xem `context` gồm gì. Gọi model thật có thể tốn
   phí; muốn miễn phí thì đọc `tests/agent/` để xem cách dùng model giả.
3. **Test:** chạy `pytest tests/student_qa`, sửa một trọng số BM25, xem test nào đỏ, rồi trả lại.
4. **Truy hồi:** chạy `scripts/benchmark_retrieval.py` (không gọi API trả phí) trước và sau một thay đổi.
5. **Công cụ mới:** tạo tool `count_places` đếm số địa điểm, viết test.
6. **Kiến trúc:** thử cho một file trong `app/core/` import từ `app/skill_runtime/` rồi chạy `tests/structure`.
7. **An toàn:** giải thích bằng lời vì sao một tệp PDF độc hại không thể khiến app tự gửi mail.

## 5. Hỏi đáp thường gặp

**Vì sao một skill có hai thư mục?** Chữ cho người và model đọc (`skills/`) tách khỏi mã chạy (`app/skill_runtime/`).

**Sao có `app/agent/` và `app/core/agent/`?** `app/agent/` giữ luật xác nhận bản nháp (tên cũ còn lại), `app/core/agent/`
là vòng agent.

**Sao hàm `chat` dài và nhiều `if`?** Nó là nơi quyết định thứ tự ưu tiên; dự án cố ý để thứ tự đó đọc được ở một chỗ.

**Mã `review F012`, `T-X-04`, `D28` là gì?** Mã phát hiện review, mã tình huống trong đặc tả, mã quyết định. Tìm trong
`docs/` và `mcp_servers/DECISIONS.md`.

**Tắt vòng agent được không?** Không: chuỗi cũ và cờ của nó đã gỡ, mọi tin nhắn của một cuộc trò chuyện đều qua vòng
agent. Sửa đường này thì chạy `tests/agent/`.

**Đọc đâu khi bí?** Docstring đầu module, rồi test của module, rồi `git log -p <file>`.
