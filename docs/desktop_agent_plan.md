# Kế hoạch BK-Agent: app desktop, agent cá nhân kiểu CLI

> **Ghi chú 2026-12-31:** dòng «chờ chủ dự án duyệt» bên dưới đã cũ: kế hoạch đã được làm. Chưa phải mọi bước đều xong; trạng thái từng bước xem [bk_agent_progress.md](bk_agent_progress.md).

Trạng thái: **bản nháp, chờ chủ dự án duyệt**. Chưa sửa code. Viết ngày 2026-11-27, từ cuộc trao đổi cùng ngày.

Tài liệu này nằm trong repo cũ (`T:\Studen_Rag`) vì repo mới chưa được tạo. Bước 0 sẽ mang tài liệu sang `T:\BK-Agent` cùng với code.

## 1. Mục tiêu

Biến BK-Copilot thành **agent cá nhân cho một người**, mở như một phần mềm desktop. Cách làm việc giống CLI agent (Antigravity, Claude Code):
- Bạn gõ yêu cầu hoặc lệnh `/` ngay trong cửa sổ app.
- Agent tự lên kế hoạch, gọi nhiều công cụ liên tiếp và hiện từng bước.
- Mỗi việc có hệ quả đều dừng lại hỏi bạn ngay tại chỗ.

**Không làm:**
- Nhận lệnh qua Telegram hay ứng dụng chat khác.
- Đưa app lên Internet, làm đăng nhập hay mở web ra điện thoại.
- Phục vụ nhiều người dùng.

## 2. Các quyết định đã chốt

| # | Quyết định | Ghi chú |
|---|---|---|
| Q1 | **Sao chép (fork) sang repo mới `T:\BK-Agent`**; `T:\Studen_Rag` giữ nguyên | Kế hoạch cải tiến trong `improvement_progress.md` tiếp tục ở repo cũ |
| Q2 | **App desktop dùng pywebview** (WebView2 có sẵn trong Windows 11), bọc giao diện React hiện có | Không làm lại giao diện |
| Q3 | **Mỗi lần ghi lịch đều phải bấm duyệt**, không có "Luôn cho phép" | Đăng ký/hủy lớp, gửi mail, ghi Google luôn hỏi từng lần |
| Q4 | ~~Telegram chỉ để nhắc lịch~~ → **bỏ Telegram, lịch chỉ nhắc qua Google Calendar** (chủ dự án, 2026-12-19; các đoạn nói về nhắc Telegram bên dưới là lịch sử) | Không nhận lệnh, không chốt việc qua kênh chat nào |
| Q5 | **Chọn model từ nhiều nguồn, ưu tiên gói API miễn phí**, có bộ đếm hạn mức theo ngày | Không dùng gói tháng Claude Pro, ChatGPT Plus, Gemini Advanced (trái điều khoản) |
| Q6 | **Agent là đường chính** của app mới | Lệnh `/` và câu hỏi quy chế thuần vẫn đi đường tắt |

## 3. Kiến trúc đích

```
┌──────────── Cửa sổ BK-Agent (pywebview / WebView2) ─────────────┐
│ Giao diện React: ô nhập kiểu CLI, dòng bước, thẻ duyệt, Cài đặt │
└──────────────────────────┬──────────────────────────────────────┘
                           │ HTTP + SSE tới 127.0.0.1:8000
┌──────────────────────────▼──────────────────────────────────────┐
│ FastAPI (chạy ẩn trong cùng tiến trình)                         │
│  Đường tắt: lệnh /, task_gate (câu hỏi quy chế thuần)            │
│  Vòng lặp agent ── công cụ sinh từ skill (read_only/side_effect)│
│  Cổng duyệt: confirmations.py + hash payload (approvals.py)     │
│  Bộ định tuyến model: nhà cung cấp → hạn mức → dự phòng         │
│  Skill HUST: quy chế (BM25+GraphRAG), lịch, TKB, CPA, đơn/mail, │
│              đăng ký QLĐT (Playwright, cửa sổ Chrome riêng)     │
│  Tiến trình nhắc lịch Telegram                                  │
└─────────────────────────────────────────────────────────────────┘
Khay hệ thống (pystray): Mở · Tạm dừng nhắc · Thoát
```

**Không thêm framework agent vào runtime**, theo kết luận của [framework_reuse.md](framework_reuse.md) mục 1. LangGraph chạy lại node khi resume; Agents SDK và Pydantic AI cần `openai` 3.x và chạy async. Vòng lặp agent được mở rộng từ `app/core/agent/runtime.py`.

## 4. Các ràng buộc kỹ thuật đã kiểm tra

1. **Cổng 8000 phải giữ cố định.** Địa chỉ quay về sau đăng nhập ghi cứng `127.0.0.1:8000`:
   - `app/skill_runtime/connections/google_calendar.py:26` (`REDIRECT_URI`);
   - `app/skill_runtime/student_requests/mail_providers.py:30` (`REDIRECT_BASE`);
   - `app/core/http_guard.py:21,39` mặc định 8000.

   Không chọn cổng ngẫu nhiên. Nếu cổng 8000 bận thì báo lỗi rõ ràng: app đang chạy rồi, hoặc một chương trình khác đang chiếm cổng.
2. **Google chặn đăng nhập trong cửa sổ nhúng** (lỗi `disallowed_useragent`). Bước kết nối Google Calendar và hộp thư phải **mở trình duyệt hệ thống**. Trình duyệt quay về `127.0.0.1:8000`, rồi cửa sổ app tự cập nhật trạng thái kết nối.
3. **Link mở tab mới** (`target="_blank"` trong `Markdown.tsx`, `Sources.tsx`, `cards/registry.tsx`, `RequestCard.tsx`, `Telegram.tsx`, `GoogleSetupPage.tsx`) phải mở bằng trình duyệt hệ thống, không mở trong cửa sổ app. `mailto:` giao cho ứng dụng mail của Windows.
4. **Tải tệp** ("Tải bản nháp đơn" trong `RequestCard.tsx`): bật cho phép tải trong pywebview, hoặc đổi sang hộp thoại lưu tệp của app.
5. **Đăng ký QLĐT** vẫn mở cửa sổ Chrome riêng qua Playwright (`qldt_portal.py`, `headless=False`). Giữ nguyên.
6. **Đường dẫn dữ liệu** (`data/`, `output/`, `.env`, `logs/`) hiện tính từ thư mục dự án. Mức 1 giữ nguyên. Chỉ chuyển sang `%LOCALAPPDATA%\BK-Agent\` khi làm bộ cài (bước 8).

## 5. Lộ trình

Mỗi bước kết thúc bằng: chạy đủ pytest, commit, ghi vào tệp tiến độ của repo mới.

### Bước 0: Tạo repo mới

- `git clone T:\Studen_Rag T:\BK-Agent` (thư mục đang trống), để giữ lịch sử và lấy lại được bản sửa lỗi từ repo cũ khi cần.
- Chép riêng những thứ git không mang theo: `.env`, `output/` (chỉ mục đang dùng), các tệp cần thiết trong `data/` (lịch, người nhận Telegram, hồ sơ), mô hình E5. **Không chép** `output_runs/`, `cache/`.
- Tạo `.venv` mới, cài `requirements*.txt`, build `web/`.
- Kiểm chứng: số test pass bằng repo cũ; app chạy ở 8000 giống bản cũ.
- Tạo `docs/bk_agent_progress.md` theo mẫu của `improvement_progress.md`.
- **Không chạy cùng lúc hai app** (cùng cổng 8000, cùng bot Telegram).

### Bước 1: Vỏ desktop

- Tệp khởi động mới (dựa trên `run_local.py`, giữ `configure_logging` và `RedactSecrets`):
  - chạy uvicorn trong luồng nền ở `127.0.0.1:8000`, chờ phần nền sẵn sàng rồi mới mở cửa sổ;
  - `webview.create_window("BK-Agent", "http://127.0.0.1:8000/")`;
  - đóng app thì dừng uvicorn và tiến trình nhắc lịch gọn gàng (đường `stop_worker` đã có trong `app/main.py`).
- Chỉ chạy một bản: dùng mutex có tên của Windows. Bấm biểu tượng lần hai thì đưa cửa sổ cũ lên.
- Xử lý ràng buộc 4.2, 4.3, 4.4: link ngoài, đăng nhập Google/mail, tải tệp.
- Lối tắt Desktop và Start Menu chạy `pythonw.exe` của `.venv` (không hiện cửa sổ console). Thêm biểu tượng app.
- Kiểm chứng: bấm lối tắt là mở cửa sổ; hỏi quy chế, đặt lịch, kết nối Google, tải bản nháp đơn đều chạy.

### Bước 2: Khay hệ thống và chạy nền

- Biểu tượng khay (pystray): Mở, Tạm dừng nhắc, Thoát hẳn.
- Đóng cửa sổ thì app thu xuống khay, vẫn nhắc lịch Telegram.
- Tự chạy cùng Windows (bật/tắt trong Cài đặt, ghi khóa `HKCU\...\Run`), khởi động thẳng xuống khay.
- Thông báo Windows (toast) khi việc dài xong hoặc cần duyệt.

### Bước 3: Hiện từng bước, thẻ duyệt, nút Dừng

- **Stream sự kiện có kiểu**: `plan`, `todo`, `tool_call`, `tool_result`, `approval_request`, `message`, `done`, `error`. Lưu vào lịch sử để mở lại phiên vẫn thấy đủ.
- **Giao diện** (`web/src/chat/`): mỗi bước là một dòng gọn, bấm để mở chi tiết; danh sách todo; câu trả lời cuối ở dưới.
- **Thẻ duyệt trong luồng**:
  - Hiện đúng nội dung sẽ thực hiện, kèm hash payload.
  - Nút **Cho phép một lần** và **Từ chối và góp ý**. Theo Q3, không có "Luôn cho phép".
  - Các câu "chốt lịch", "tiếp tục" vẫn được hiểu để tương thích.
- **Nút Dừng / Esc**: dừng ở ranh giới giữa các bước. Không ngắt giữa thao tác ghi ra ngoài. Tác vụ đang `running` mà bị ngắt thì giữ luật "chưa rõ kết quả", không chạy lại.
- Kiểm chứng: test cho thứ tự sự kiện, duyệt sai hash bị từ chối, dừng không để lại bản ghi nửa chừng.

### Bước 4: Nhiều nguồn model, hạn mức, chọn model cho cuộc trò chuyện

- `config/providers.yaml`: mỗi nhà cung cấp gồm tên, `base_url`, tên biến chứa key, loại `free`/`paid`, giới hạn mỗi ngày, các model. Ứng viên: Google AI Studio (Gemini), OpenRouter (`:free`), Groq, Mistral, GitHub Models, Ollama, XAH (trả phí, hiện tại).
- Chuỗi ưu tiên cho từng vai trò (`intent`, `advisory`, `vision`, GraphRAG query) gồm các cặp (nhà cung cấp, model). Sửa `make_client` và `first_answer` trong `app/core/models/llm.py`: hiện mỗi vai trò chỉ có một endpoint, và danh sách dự phòng chỉ đổi tên model.
- Bộ đếm hạn mức theo ngày. Gặp `429` thì đánh dấu nguồn đó tạm hết tới giờ reset và chuyển sang nguồn kế tiếp. Công tắc **"Chỉ dùng miễn phí"** để không âm thầm chuyển sang key trả phí.
- Trang **Cài đặt model**:
  - nhập key, lưu bằng DPAPI qua `app/core/local_secrets.py`;
  - nút "Thử" để kiểm tra key;
  - xem hạn mức đã dùng hôm nay;
  - bộ chọn model cạnh ô nhập đổi model cho cuộc trò chuyện đang dùng;
  - mỗi câu trả lời ghi tên model đã trả lời.
- Ràng buộc:
  - **Không đổi model embedding của GraphRAG** (đổi là phải tạo lại chỉ mục, tốn phí).
  - Việc mang dữ liệu cá nhân (lịch, mail, MSSV) chỉ đi qua nguồn không dùng dữ liệu để huấn luyện. Hỏi quy chế (dữ liệu công khai) được đi qua nguồn miễn phí.

### Bước 5: Agent làm đường chính

- Mỗi action trong `skills/<skill>/skill.py` thành một công cụ có schema đầu vào và nhãn `read_only`/`side_effect`, sinh từ `skills/registry.py`. Danh sách này thay 6 công cụ cố định trong `app/core/agent/tools.py`.
- Bỏ trần `MAX_STEPS = 6` và 90 giây, thay bằng trần số bước và chi phí có thể cấu hình.
- Thu gọn chuỗi ưu tiên trong `chat_api.py` và `chat_tasks.py`; định tuyến từ khóa nhường cho agent. Giữ đường tắt lệnh `/` và `task_gate`.
- **Luật cứng giữ nguyên, nằm trong công cụ để agent không vượt qua được:**
  - câu trả lời quy chế bắt buộc có đoạn BM25 làm nguồn; GraphRAG chỉ bổ sung;
  - luật link (`app/core/links.py`, `linkPolicy`);
  - không có công cụ shell;
  - đăng ký lớp kiểm tra lại trang QLĐT trước mỗi nút gửi.
- Kiểm chứng: chạy eval 82 câu thật trước và sau bước này. Nếu dùng model trả phí thì cần chủ dự án cho phép. Cập nhật golden test có ghi lý do.

### Bước 6: Trải nghiệm CLI đầy đủ

- Chế độ làm việc: **Hỏi trước** (mặc định) và **Lập kế hoạch** (chỉ đọc, duyệt kế hoạch rồi mới chạy).
- Ô nhập:
  - gõ `/` hiện gợi ý lệnh và skill;
  - gõ `@` để gắn ngữ cảnh (`@tkb`, `@lich`, `@tep:`, `@quyche:`);
  - ↑ lấy lại lệnh trước;
  - gõ thêm khi agent đang chạy để đổi hướng.
- Phiên: `/moi`, `/tieptuc`, `/gon` (tóm tắt lịch sử), `/chiphi`. Thanh trạng thái hiện chế độ, mức dùng ngữ cảnh và chi phí.
- Trần chi phí theo ngày.

### Bước 7: Bộ nhớ cá nhân

- Trang **"Về tôi"** sửa được (giống `CLAUDE.md`): MSSV, khóa, CTĐT, mục tiêu, thói quen. Agent đọc trang này đầu mỗi phiên. Gom hồ sơ học tập và `task_memory` về đây.
- Lệnh `/nho` và `/quen`: chỉ lưu khi bạn yêu cầu, không tự lưu điều model đoán.

### Bước 8 (tùy chọn): Đóng gói

- PyInstaller hoặc Nuitka, bộ cài Inno Setup. Chuyển dữ liệu sang `%LOCALAPPDATA%\BK-Agent\`.
- Khó khăn đã biết: GraphRAG, mô hình E5 (ONNX), chỉ mục `output/` và trình duyệt Playwright làm bộ cài có thể nặng hơn 1 GB. Chỉ làm khi cần cài sang máy khác.

## 6. Thứ tự và phụ thuộc

| Bước | Phụ thuộc | Dùng được gì sau bước |
|---|---|---|
| 0 | — | Repo mới chạy như repo cũ |
| 1 | 0 | Mở app bằng cửa sổ riêng |
| 2 | 1 | Chạy nền, nhắc lịch không gián đoạn |
| 3 | 0 | Thấy agent làm gì, duyệt bằng nút |
| 4 | 0 | Dùng model miễn phí, có thể làm song song với 3 |
| 5 | 3, 4 | Agent kiểu CLI thật |
| 6 | 5 | Trải nghiệm CLI đầy đủ |
| 7 | 5 | Nhớ lâu dài |
| 8 | 2 | Cài sang máy khác |

## 7. Rủi ro

| Rủi ro | Cách giảm |
|---|---|
| Bước 5 đổi hành vi định tuyến, làm sai những câu đang trả lời đúng | Eval trước và sau; giữ đường tắt; golden test |
| Model miễn phí gọi công cụ hoặc trả JSON kém, hạn mức hết giữa phiên | Thử từng model với bộ tác vụ mẫu; chuỗi dự phòng; báo rõ khi hết |
| Chi phí tăng vì mỗi lượt gọi model nhiều lần | Trần chi phí theo ngày, `/chiphi`, ưu tiên nguồn miễn phí |
| Hai repo khác nhau dần, sửa lỗi phải làm hai lần | Giữ lịch sử git để `cherry-pick` bản sửa lỗi từ repo cũ |
| Chạy cùng lúc app cũ và app mới | Cùng cổng 8000 nên app thứ hai báo lỗi; tắt nhắc lịch ở repo cũ khi dùng BK-Agent hằng ngày |

## 8. Việc chủ dự án cần duyệt

1. Toàn bộ lộ trình bước 0–8, đặc biệt thứ tự 3 → 4 → 5.
2. Danh sách nhà cung cấp model miễn phí sẽ thử ở bước 4, và vai trò nào được đi qua nguồn miễn phí.
3. Cho phép chạy eval trả phí ở bước 5 (nếu chuỗi model khi đó còn dùng nguồn trả phí).
4. Sau khi BK-Agent dùng ổn định: giữ hay ngừng app cũ (`T:\Studen_Rag`).
