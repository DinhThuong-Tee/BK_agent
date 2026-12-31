# Hướng dẫn đọc mã nguồn BK-Agent cho người mới học IT

Tài liệu này trả lời bốn câu hỏi: hệ thống làm gì, cần biết gì trước khi đọc code, code được xếp ra sao, và **vì sao**
nó được viết như vậy.

Viết theo mã nguồn ngày 2026-12-23. Khi tài liệu và code khác nhau, **code đúng**.

Mục lục:

1. [Hệ thống làm gì](#1-hệ-thống-làm-gì)
2. [Kiến thức và công nghệ cần biết](#2-kiến-thức-và-công-nghệ-cần-biết)
3. [Năm ý tưởng cốt lõi](#3-năm-ý-tưởng-cốt-lõi)
4. [Bức tranh tổng thể](#4-bức-tranh-tổng-thể)
5. [Cấu trúc thư mục](#5-cấu-trúc-thư-mục)
6. [Theo dấu một tin nhắn](#6-theo-dấu-một-tin-nhắn)
7. [Giải thích từng phần](#7-giải-thích-từng-phần)
8. [Các quy tắc và lý do](#8-các-quy-tắc-và-lý-do)
9. [Nguyên lý thiết kế rút ra](#9-nguyên-lý-thiết-kế-rút-ra)
10. [Kiểm thử và đánh giá](#10-kiểm-thử-và-đánh-giá)
11. [Lộ trình đọc code](#11-lộ-trình-đọc-code)
12. [Từ điển thuật ngữ](#12-từ-điển-thuật-ngữ)

---

## 1. Hệ thống làm gì

BK-Agent là **trợ lý cá nhân cho một sinh viên** Đại học Bách khoa Hà Nội, chạy trên máy Windows của chính người đó.
Sinh viên gõ yêu cầu bằng tiếng Việt, ví dụ:

| Sinh viên gõ | Hệ thống làm |
|---|---|
| "Điều kiện xét tốt nghiệp là gì?" | Tìm trong quy chế, trả lời kèm trích dẫn nguồn |
| "Nhắc tôi nộp bài 9h sáng mai" | Lập bản nháp lịch, **chờ bấm duyệt**, rồi mới lưu |
| "Tìm 3 buổi rảnh tuần này để ôn thi" | Đọc lịch thật, tính giờ trống, lập bản nháp |
| "Đường tới D9" | Chỉ đường đi bộ trong khu Bách khoa |
| "Soạn đơn xin bảo lưu" | Mở thẻ đơn theo mẫu, gửi chỉ khi bấm xác nhận |

Điểm khác một chatbot thường: chatbot chỉ **trả lời**; agent còn **tự chọn công cụ, chạy nhiều bước và làm việc hộ**.

Nguồn gốc: repo này được sao từ BK-Copilot (chatbot web), rồi đổi thành app desktop. Vì vậy bạn sẽ thấy nhiều chỗ
còn tên "BK-Copilot" và một "chuỗi xử lý cũ" nằm cạnh đường xử lý mới.

---

## 2. Kiến thức và công nghệ cần biết

### 2.1. Nền tảng lập trình (học trước)

| Kiến thức | Cần hiểu gì | Gặp ở đâu |
|---|---|---|
| Python | hàm, class, kế thừa nhiều lớp (mixin), decorator (`@...`), type hint, `dataclass`, exception, context manager (`with`) | toàn bộ backend |
| Đồng thời | thread, lock, `ContextVar`, thread pool | khóa phiên chat, chạy tool song song |
| HTTP | method GET/POST, mã lỗi (403, 404, 409, 422), header, JSON | API giữa giao diện và server |
| SQL, SQLite | bảng, khóa chính, `INSERT OR IGNORE`, migration | lưu chat, lịch |
| TypeScript, React | component, state, hook, props | `web/` |
| Git | commit, branch, diff | quản lý mã |

### 2.2. Công nghệ trong dự án

| Công nghệ | Nó là gì | Dùng để làm gì ở đây | Vì sao chọn |
|---|---|---|---|
| **FastAPI** | khung viết API web bằng Python | toàn bộ server (`app/main.py`) | ngắn gọn, tự kiểm kiểu dữ liệu, tự sinh tài liệu `/docs` |
| **Uvicorn** | chương trình chạy app FastAPI | nghe cổng 8000 | chuẩn đi cùng FastAPI |
| **Pydantic** | kiểm tra dữ liệu theo class | kiểm JSON từ người dùng **và từ model** (`app/schemas.py`) | dữ liệu sai bị chặn ngay ở cửa |
| **React + Vite** | thư viện giao diện + công cụ build | `web/`, build ra `app/web/dist` | giao diện tách khỏi server |
| **pywebview** (WebView2) | cửa sổ desktop hiển thị trang web | `desktop/` | tái dùng giao diện React, không viết lại |
| **pystray** | biểu tượng ở khay hệ thống | `desktop/tray.py` | app chạy nền khi đóng cửa sổ |
| **API kiểu OpenAI** | cách gọi mô hình ngôn ngữ (LLM) | `app/core/models/` | nhiều nhà cung cấp và Ollama cùng dùng chuẩn này |
| **Ollama** | chạy LLM ngay trên máy | tùy chọn, tải khi người dùng bấm | không cần khóa API |
| **BM25** | thuật toán tìm kiếm theo từ khóa | `regulations/retrieval.py` | rẻ, nhanh, giải thích được |
| **Embedding E5 + ONNX** | biến câu thành vector số, chạy trên CPU | tìm theo **ý nghĩa** | chạy tại máy, miễn phí |
| **GraphRAG** | thư viện của Microsoft dựng đồ thị tri thức | câu hỏi cần liên kết nhiều nơi | BM25 khó trả lời loại câu này |
| **MCP** (Model Context Protocol) | chuẩn để agent gọi công cụ | `mcp_servers/` | công cụ dùng lại được, agent ngoài cũng gọi được |
| **Playwright** | điều khiển trình duyệt bằng code | đọc cổng đào tạo, đăng ký lớp | cổng trường không có API công khai |
| **Google OAuth + API** | cho phép app dùng Calendar, Gmail | `app/core/oauth/`, `connections/` | app không bao giờ giữ mật khẩu Google |
| **DPAPI** | mã hóa sẵn của Windows | lưu khóa API | không để khóa dạng chữ thường |
| **WASI (wasmtime)** | hộp cát WebAssembly | chạy script của skill do người dùng tải lên | mã lạ không chạm được máy |
| **Langfuse** | công cụ theo dõi lời gọi LLM | `app/core/tracing.py` | xem agent đã nghĩ và gọi gì để gỡ lỗi |
| **pytest, vitest** | khung kiểm thử Python và JS | `tests/`, `web/src/**/*.test.tsx` | sửa code mà biết ngay có hỏng không |

Vòng agent chính được
**tự viết** trong `app/core/agent/runtime.py`.

---

## 3. Năm ý tưởng cốt lõi

Hiểu năm ý này trước, phần còn lại sẽ dễ.

### 3.1. LLM chỉ là "người đề xuất", code mới là "người quyết định"

LLM có thể bịa giờ, bịa điều khoản, bịa đường link, hoặc bị một đoạn chữ độc hại dụ làm việc xấu. Vì vậy:

- model chỉ được trả về **JSON theo khuôn**; sai khuôn thì bị từ chối;
- model không bao giờ tự ghi ra ngoài, nó chỉ **lập bản nháp**;
- code Python kiểm lại mọi thứ trước khi làm.

Ví dụ: `find_free_slots` ghi các khung giờ trống nó tính được vào bộ nhớ tạm của lượt chạy. `draft_calendar` chỉ nhận
`slot_id` nằm trong danh sách đó, nên model **không thể bịa ra một giờ**.

### 3.2. Agent = LLM + công cụ + vòng lặp

```
lặp tối đa N bước:
    model nhìn mục tiêu + kết quả các bước trước
    model chọn MỘT công cụ và tham số (JSON)
    code kiểm tham số, chạy công cụ
    ghi kết quả lại
    nếu model chọn "finish" hoặc cần người dùng -> dừng
```

Đây là kiểu **ReAct** (suy luận rồi hành động).

### 3.3. RAG: tra tài liệu trước, trả lời sau

LLM không thuộc quy chế của trường. **RAG** (Retrieval-Augmented Generation) giải quyết bằng cách: tìm các đoạn quy
chế liên quan, đưa chúng cho model, bảo model chỉ trả lời dựa trên đó, rồi hiện nguồn để sinh viên tự kiểm.

### 3.4. Người dùng duyệt mọi việc có hậu quả

Thứ tự bắt buộc: **nháp → xác nhận → kiểm lại → thực hiện → biên nhận (receipt)**. Không có nút "luôn cho phép".

### 3.5. Lõi hẹp, năng lực ở rìa

Phần lõi (`app/core/`) không biết "lịch" hay "quy chế" là gì. Mỗi năng lực là một **skill** tự khai báo mình có công
cụ và hành động nào. Thêm năng lực thì không phải sửa lõi.

---

## 4. Bức tranh tổng thể

```mermaid
flowchart TD
    U[Sinh viên] --> W[Cửa sổ pywebview<br/>giao diện React]
    W -->|HTTP và SSE, cổng 8000| API[Server FastAPI]
    API --> CHAT[chat: thứ tự ưu tiên một lượt]
    CHAT --> LOOP[Vòng agent]
    CHAT --> QA[Hỏi đáp quy chế]
    LOOP --> TOOL[Công cụ của skill]
    TOOL -->|HTTP, cổng 8001| MCP[Server MCP, tiến trình riêng]
    TOOL --> TASK[TaskAgent: nháp và xác nhận]
    QA --> RAG[BM25 + vector E5<br/>và GraphRAG]
    LOOP <--> LLM[Mô hình ngôn ngữ]
    TASK --> EXT[Lịch, Google, cổng đào tạo, Gmail]
    API --> DB[(SQLite hoặc PostgreSQL)]
```

Khi chạy có hai tiến trình chính:

1. **App** (cổng 8000): cửa sổ và server FastAPI nằm chung một tiến trình.
2. **Server MCP** (cổng 8001): vỏ desktop mở cùng app và tắt cùng app.

`127.0.0.1` nghĩa là "chính máy này": server không mở ra mạng ngoài.

---

## 5. Cấu trúc thư mục

```
BK-Agent/
├── bk_agent.py          Điểm khởi động app desktop
├── desktop/             Vỏ cửa sổ, khay hệ thống, chỉ chạy một bản
├── app/
│   ├── main.py          Lắp ráp FastAPI: gắn mọi router
│   ├── schemas.py       Khuôn dữ liệu yêu cầu và trả lời
│   ├── core/            PHẦN LÕI, mọi skill dùng chung
│   │   ├── chat/        Nhận một tin nhắn, quyết định đi đường nào
│   │   ├── agent/       Vòng agent, prompt, danh mục công cụ
│   │   ├── tasks/       TaskAgent: nháp, xác nhận, receipt
│   │   ├── models/      Chọn và gọi mô hình
│   │   ├── memory/      Trí nhớ dài hạn
│   │   ├── mcp/         Nối app với server MCP
│   │   ├── persona/     Tên, giọng điệu, cá nhân hóa
│   │   ├── skills/      Hợp đồng mà mỗi skill phải theo
│   │   └── *.py         Tiện ích: bảo mật, che thông tin, tiến trình, tracing
│   ├── agent/           Luật xác nhận bản nháp (confirmations.py, approvals.py)
│   ├── contracts/       Kiểu dữ liệu dùng chung
│   ├── db/              Kho lưu trữ và migration
│   └── skill_runtime/   CODE của từng skill
├── skills/              CHỮ của từng skill (SKILL.md, ví dụ) và registry.py
├── mcp_servers/         Server công cụ MCP (mỗi công cụ một thư mục)
├── web/                 Giao diện React
├── input/               Kho văn bản quy chế đã cắt đoạn (SINH TỰ ĐỘNG)
├── data/                Dữ liệu trên máy và nguồn gốc của văn bản
├── config/              Cấu hình dạng YAML/JSON
├── scripts/             Dựng kho văn bản, đánh chỉ mục, đánh giá
├── tests/               Kiểm thử
├── evals/               Bộ câu hỏi đo chất lượng
├── output/              Chỉ mục GraphRAG đang chạy (không đụng vào)
└── docs/                Tài liệu thiết kế
```

**Chỗ dễ nhầm:** một skill nằm ở hai nơi.

- `skills/personal_calendar/SKILL.md`: **mô tả bằng chữ** (khi nào dùng, khi nào không), cho người và cho model đọc.
- `app/skill_runtime/personal_calendar/`: **code chạy thật**.

---

## 6. Theo dấu một tin nhắn

Đây là cách học nhanh nhất. Cửa vào là hàm `chat` trong [app/core/chat/api.py](../app/core/chat/api.py).

### 6.1. Thứ tự ưu tiên của một lượt

```mermaid
flowchart TD
    M[Tin nhắn] --> A{Trả lời thẻ câu hỏi?}
    A -->|có| RESUME[Chạy tiếp đúng lượt agent đã hỏi]
    A -->|không| B{Có mật khẩu?}
    B -->|có| REF1[Từ chối, không lưu, không gửi model]
    B -->|không| C{Yêu cầu nguy hại?}
    C -->|có| REF2[Trả lời của bộ lọc]
    C -->|không| D{Lệnh /hoi?}
    D -->|có| QA[Tra quy chế, không qua agent]
    D -->|không| E{Chat trong dự án?}
    E -->|có| PRJ[Hỏi đáp tài liệu dự án]
    E -->|không| F[Chào hỏi thì đáp ngay,<br/>còn lại vào vòng agent]
```

Thứ tự này có chủ ý: **kiểm tra an toàn đứng trước mọi thứ**, rồi đến đường tắt rẻ, cuối cùng mới đến đường tốn tiền.

### 6.2. Ví dụ 1: hỏi quy chế

"Điều kiện xét tốt nghiệp là gì?"

1. Giao diện gửi `POST /v1/chat/stream` kèm `session_id` (cuộc trò chuyện) và `request_id` (mã riêng của lần gửi).
2. `chat/api.py` lấy khóa phiên, đi qua các kiểm tra, vào vòng agent.
3. Trong lúc model còn đang nghĩ bước đầu, app **tìm trước** các đoạn quy chế (`prefetch`) để đỡ chờ.
4. Model chọn công cụ `search_regulations`.
5. Bộ truy hồi trả về vài đoạn có nguồn.
6. Một lời gọi model khác viết câu trả lời **chỉ từ các đoạn đó**.
7. Server phát chữ dần về giao diện, kèm danh sách nguồn.

### 6.3. Ví dụ 2: đặt lịch

"Nhắc tôi họp nhóm 14h thứ Sáu"

1. Model chọn công cụ lập nháp lịch.
2. Công cụ trả về một `Draft`, vòng agent **dừng tại đây**.
3. TaskAgent lưu bản nháp ở trạng thái chờ, hiện thẻ có nút **Cho phép một lần**, **Sửa…** và **Hủy bản nháp**.
4. Thẻ mang `draft_id`, `draft_hash` (dấu vân tay của nội dung) và hạn hết hiệu lực.
5. Khi bấm, server kiểm: đúng bản nháp không, nội dung có đổi không, còn hạn không
   ([app/agent/confirmations.py](../app/agent/confirmations.py), hàm `refusal`).
6. Đạt cả ba mới ghi lịch, rồi trả biên nhận.

Nhờ `draft_hash`, sinh viên luôn duyệt **đúng cái đã nhìn thấy**.

### 6.4. Ví dụ 3: mạng chập chờn, tin bị gửi hai lần

Mỗi lần gửi có `request_id`. Server ghi "tôi đang xử lý mã này" vào bảng `receipts` bằng `INSERT OR IGNORE`
(thao tác nguyên tử, chỉ một bên thắng).

- Gửi lại cùng mã, cùng nội dung: trả lại kết quả cũ, **không làm lại**.
- Cùng mã nhưng nội dung khác: lỗi 409.

Đây gọi là **idempotency** (gọi nhiều lần cho hiệu quả như một lần). Nếu thiếu nó, một lần bấm đúp có thể tạo hai lịch
hoặc gửi hai mail.

---

## 7. Giải thích từng phần

### 7.1. Vỏ desktop (`bk_agent.py`, `desktop/`)

Server chạy trong một luồng nền, cửa sổ pywebview mở địa chỉ `http://127.0.0.1:8000`. Đóng cửa sổ thì app thu xuống
khay.

- **Cổng 8000 cố định** vì địa chỉ quay về sau đăng nhập Google được ghi cứng theo cổng đó.
- **Đăng nhập Google mở bằng trình duyệt hệ thống** vì Google chặn đăng nhập trong cửa sổ nhúng.
- **Chỉ chạy một bản** để hai tiến trình không cùng ghi một dữ liệu.

### 7.2. Server FastAPI (`app/main.py`)

File này chỉ **lắp ráp**: gắn các router, rồi khai `lifespan` (việc lúc khởi động và lúc tắt): dọn dữ liệu cũ, nạp chỉ
mục tìm kiếm trong luồng nền để server trả lời được ngay, và tắt gọn khi thoát.

### 7.3. Vòng agent (`app/core/agent/runtime.py`)

Đây là trái tim. Đọc theo thứ tự:

| Thành phần | Việc |
|---|---|
| `Decision` | khuôn JSON model phải trả: `tool`, `arguments`, `plan`, `step`, `note`, `parallel`, `last` |
| `decide` | gọi model một lần; JSON sai thì gửi lại lỗi cho model sửa **một lần** |
| `run` | bọc ngoài: nếu bấm Dừng hoặc model lỗi thì trả trạng thái chat về như trước lượt |
| `_loop` | vòng lặp: quyết định, kiểm, chạy một công cụ, ghi kết quả |
| `observations` | cắt gọn kết quả cũ để prompt không phình ra |

Các "phanh" của vòng lặp:

- trần **8 bước, 120 giây, 180.000 token** mỗi lượt (đường chính), để không chạy vô tận và không tốn tiền ngoài dự kiến;
- chữ ký `seen`: model gọi lặp đúng một công cụ với đúng tham số thì bị chặn;
- `progress.checkpoint()` chỉ đặt **giữa các bước**: nút Dừng không bao giờ cắt ngang một thao tác ghi.

Tối ưu tốc độ nên để ý: ngoài công cụ chính, một bước được chạy kèm tối đa 3 lệnh đọc song song (`parallel`), và xếp các khóa của ngữ cảnh từ "ít đổi" đến
"hay đổi" để nhà cung cấp model **cache** được phần đầu prompt.

### 7.4. Công cụ và skill

Hợp đồng ở [app/core/skills/api.py](../app/core/skills/api.py):

- `Skill`: id, công cụ (`agent_tools`), hành động (`actions`), skill phụ thuộc (`requires`).
- `AgentTool`: tên, mô tả, khuôn tham số (`ToolArguments`, cấm khóa lạ), hàm `run`.
- Luật: `run` **không bao giờ ghi ra ngoài**. Muốn có tác động thì trả `Draft`.
- `ToolRetry`: "chọn sai rồi, chọn lại". `ToolStop`: "dừng, chờ người dùng".

`skills/registry.py` gom mọi skill và **từ chối khởi động** nếu khai báo sai (trùng ID, trùng tên công cụ, thiếu
`SKILL.md`). Phát hiện lỗi lúc khởi động rẻ hơn nhiều so với lúc người dùng đang dùng.

Có 15 skill: hỏi đáp quy chế, lịch cá nhân, tra thời khóa biểu, đăng ký học, tiến độ học tập, hồ sơ học tập, đơn và
mail, chỉ đường, dự án học tập, đọc tài liệu, kế hoạch ôn thi, kế hoạch học tập, tác vụ nhiều bước, kết nối dịch vụ, skill mở rộng.

**Đọc hướng dẫn khi cần** (progressive disclosure): prompt chỉ chứa tên và một câu tóm tắt của mỗi skill. Khi model
cần chi tiết, nó gọi `skill_view` để mở `SKILL.md`. Nhờ vậy prompt ngắn, rẻ, và model đỡ rối.

### 7.5. TaskAgent (`app/core/tasks/`)

Giữ trạng thái công việc: bản nháp đang chờ, việc đang làm dở, việc chưa rõ kết quả.

- Lớp `TaskAgent` được **ghép lúc chạy** từ `TaskAgentCore` cộng các **mixin** của skill (hàm `_assemble`). Lõi không
  cần import skill mà vẫn có hàm của skill.
- Mỗi phiên chat có **khóa riêng** (`session_locks.py`). Trước đây dùng một khóa chung nên một việc chậm làm mọi cuộc
  trò chuyện khác đứng chờ.
- Nếu app tắt giữa lúc đang ghi, việc đó được đánh dấu **"chưa rõ kết quả"** và không tự chạy lại. Chạy lại có thể
  thành đăng ký hai lần.

Chuỗi cũ (model ý định phân loại tin nhắn) đã gỡ. `intents.py` nay chỉ đọc chữ điều khiển («chốt», «hủy», «tiếp tục»),
ngày và số thứ tự, không gọi model. Route từ khóa (`chat/dispatcher.py`) chỉ còn dùng để gợi ý skill cho vòng agent.

### 7.6. Server MCP (`mcp_servers/`)

MCP trả lời câu hỏi: "làm sao một agent bất kỳ (kể cả Claude Code) dùng được công cụ của mình?"

- 42 công cụ, chia **8 server con** theo chủ đề: `academic`, `profile`, `timetable`, `calendar`, `campus`,
  `documents`, `files` (tệp trên máy, [computer_files.md](computer_files.md)), `system`.
- Mỗi công cụ một thư mục: `tool.yaml` (khai báo: mô tả, schema đầu vào và đầu ra, thời hạn) và `handler.py` (code).
- `mcp_servers/core/executor.py` chạy mọi lời gọi theo cùng một dây chuyền: kiểm đầu vào → kiểm công tắc quyền → giới
  hạn số lời gọi cùng lúc → chạy có thời hạn → kiểm đầu ra → trả mã lỗi chuẩn.
- Tên agent thấy: `mcp__<server con>__<tool>`.
- Công tắc "Cho agent ngoài gọi" **mặc định tắt**. **Không có công cụ gửi mail.**

Vì sao tách tiến trình: công cụ lỗi không kéo sập app, và client ngoài kết nối được. Giao thức được tự viết để hiểu rõ
và kiểm soát được.

### 7.7. Hỏi đáp quy chế (`app/skill_runtime/student_qa/`)

**Bước A: chuẩn bị kho văn bản (làm trước, không phải lúc hỏi)**

```
PDF/HTML chính thức  ->  data/corpus_sources/   (bản gốc, chữ trích, ghi chú đối chiếu)
      importer       ->  data/corpus_updates/   (Markdown đã biên tập)
   rebuild_input.py  ->  input/                 (2344 đoạn nhỏ, tối đa 640 token)
```

Mỗi đoạn mở đầu bằng ngữ cảnh: văn bản nào, áp dụng cho khóa nào, nguồn nào. Đoạn bị tách rời vẫn biết nó thuộc về
đâu. Cắt đoạn (**chunking**) vì không thể đưa cả cuốn quy chế vào model.

**Bước B: tìm khi có câu hỏi**

1. **BM25** (`retrieval.py`): chấm điểm theo từ trùng. Từ càng hiếm càng nặng (IDF), đoạn dài bị hạ bớt. Công thức
   dùng k1 = 1,5 và b = 0,75. Có thêm luật riêng: thưởng khi trùng tiêu đề; hạ điểm quy chế sau đại học khi người hỏi
   không nói tới; đổi cách nói đời thường sang cách nói của quy chế (bảo lưu → nghỉ học tạm thời).
2. **Vector E5** (`hybrid_retrieval.py`): tìm theo ý nghĩa, bắt được câu dùng từ khác.
3. **RRF** (Reciprocal Rank Fusion): gộp hai bảng xếp hạng theo **thứ hạng** (`1/(60 + hạng)`), vì hai loại điểm không
   cùng thang nên không cộng trực tiếp được.
4. Vector chưa nạp xong hoặc lỗi thì **lùi về BM25**, người dùng vẫn được trả lời.
5. `QuestionRouter` (`routing.py`) chia bốn chế độ bằng từ khóa (không gọi LLM): `linear` (tra cứu cụ thể và mọi câu
   không cần tổng hợp), `hybrid`
   (so sánh, nhiều ý: linear + GraphRAG local), `local` (quan hệ quanh một đối tượng) và `global` (tổng quan).

**Bước C: trả lời** (`service.py`): không tìm được đoạn nào thì **từ chối**, không gọi model. Bản tổng hợp của GraphRAG
không bao giờ là căn cứ duy nhất vì nó không trích được nguồn. Ở `local` và `global`, app tìm thêm đoạn văn bản cho từng ý
của bản tổng hợp (`with_graph_passages`) rồi model viết từ các đoạn đó; GraphRAG lỗi thì quay về `linear`.

### 7.8. Mô hình (`app/core/models/`)

Người dùng tự thêm model (địa chỉ, tên, khóa) ở trang Cài đặt. Có thể chọn model riêng cho từng việc. Model lỗi tạm
thời thì gọi lại chính nó **một lần**, vẫn lỗi thì báo tên model và lý do, **không âm thầm đổi model khác**. Người dùng
luôn biết ai đã trả lời và dữ liệu đã đi đâu.

### 7.9. Trí nhớ và prompt (`app/core/memory/`, `app/core/agent/system_prompt.py`)

- Lịch sử gần: các lượt cuối cộng bản tóm tắt các lượt cũ.
- Trí nhớ dài: hai tệp `USER.md` (về người dùng) và `MEMORY.md` (việc đã làm), xem và sửa được.
- System prompt ghép ba tầng: **cố định** (danh tính, giới hạn) → **theo việc** → **hay đổi** (trí nhớ, ngày hôm nay).

### 7.10. Giao diện (`web/`)

- `pages/ChatPage.tsx` là trang chính; `api/client.ts` là nơi duy nhất gọi HTTP.
- Câu trả lời được truyền dần bằng **SSE** (server-sent events): các dòng `status`, `step`, rồi `final`.
- Mỗi loại hành động có một **thẻ** riêng trong `cards/registry.tsx`.
- Chữ của model được dựng thành phần tử React, **không bao giờ chèn HTML trực tiếp**, để chống XSS (mã độc chạy trong
  trang). Link chỉ bấm được khi địa chỉ có trong nguồn đã dùng.
- Kiểu TypeScript của API được sinh từ schema FastAPI (`npm run gen:api`), nên hai đầu không lệch nhau.

### 7.11. Dữ liệu và tracing

- Lịch sử chat: SQLite (hoặc PostgreSQL nếu cấu hình). Lịch, skill, đồ thị cá nhân: mỗi thứ một tệp SQLite.
- Thay đổi cấu trúc bảng bằng **migration đánh số**, không sửa tay.
- Tracing (Langfuse chạy trên máy) ghi từng bước, từng lời gọi model. Quy tắc: tracing **không bao giờ** được làm hỏng
  một lượt chat.

---

## 8. Các quy tắc và lý do

### 8.1. An toàn

| Quy tắc | Lý do |
|---|---|
| Ghi lịch, đăng ký lớp, gửi mail, ghi Google luôn hỏi từng lần | việc khó hoặc không thể hoàn tác |
| Mail chỉ đi qua chuẩn bị → «Xác nhận gửi» → gửi, không có công cụ agent nào gửi mail | agent bị chữ độc hại dụ cũng không gửi được |
| Không có công cụ shell | model không chạy được lệnh trên máy |
| Kiểm Origin, Host, chỉ nhận JSON (`core/http_guard.py`) | app không có đăng nhập, nên phải chặn trang web khác trong trình duyệt gọi vào (CSRF, DNS rebinding) |
| Che thông tin cá nhân trước khi gửi model (`core/pii.py`) | giảm lộ dữ liệu |
| Kết quả công cụ được coi là **dữ liệu, không phải lệnh** (`core/guardrails.py`) | chống prompt injection |
| Script người dùng chạy trong hộp cát, không mạng | mã lạ không đáng tin |
| Bí mật chỉ nằm trong `.env` hoặc tệp mã hóa | không lọt lên git |

### 8.2. Độ đúng

| Quy tắc | Lý do |
|---|---|
| Trả lời quy chế phải có nguồn, không có thì từ chối | sai quy chế làm sinh viên thiệt thật |
| Chỉ dùng nguồn chính thức `*.hust.edu.vn` | nguồn khác có thể lỗi thời |
| Không suy đoán, không làm tròn số | 1,99 và 2,0 có thể khác nhau giữa bị cảnh báo và không |
| Không sửa tay `input/` | lần dựng sau sẽ mất; sửa ở nguồn để truy vết được |
| Không đổi model embedding | phải đánh chỉ mục lại, tốn phí |

### 8.3. Tổ chức mã

| Quy tắc | Lý do | Ai kiểm |
|---|---|---|
| Module không quá 700 dòng | file ngắn dễ đọc, ép tách theo chủ đề | `tests/structure/test_claude_md.py` |
| Tầng dưới không import tầng trên | tránh phụ thuộc vòng, sửa trên không vỡ dưới | `tests/structure/test_architecture_imports.py` |
| Lõi không import skill | thêm skill không sửa lõi | cùng file trên |
| Chuyển tên thì sửa mọi import, không để file "chuyển tiếp" | một thứ chỉ có một chỗ | quy ước |
| Patch ở nơi tên được tra cứu | đặc điểm của `mock.patch` trong Python | quy ước |

Thứ tự tầng: **contracts → platform → engine → skills → composition**. Tầng sau được dùng tầng trước, không ngược lại.

### 8.4. Chi phí

Các lệnh `graphrag index`, `scripts/index_entities.py`, `scripts/repair_index.py --execute`,
`scripts/embed_existing_index.py --execute` và mọi `scripts/eval_*` có `--with-model` **tốn tiền thật**. Người mới
không chạy.

---

## 9. Nguyên lý thiết kế rút ra

| Nguyên lý | Nghĩa đơn giản | Ví dụ trong code |
|---|---|---|
| Phân tách trách nhiệm | mỗi phần làm một việc | chat / agent / tasks / skills |
| Đảo ngược phụ thuộc | lõi định nghĩa hợp đồng, skill làm theo | `core/skills/api.py`, `bridge.py` |
| Fail fast | sai thì dừng sớm và nói rõ | `registry.validate` |
| Kiểm ở ranh giới | không tin dữ liệu từ ngoài, kể cả từ model | Pydantic, JSON Schema |
| Quyền tối thiểu | chỉ cho đúng quyền cần | công tắc MCP mặc định tắt |
| Human in the loop | người duyệt việc quan trọng | thẻ «Cho phép một lần» |
| Idempotency | làm lại không gây hại | `request_id` + receipt |
| Suy giảm có kiểm soát | một phần hỏng, phần còn lại vẫn chạy | vector lỗi thì dùng BM25 |
| Quan sát được | nhìn thấy hệ thống đã làm gì | các bước trong chat, tracing |
| Đo trước khi đổi | thay đổi prompt hay truy hồi phải có số liệu | `evals/`, golden test |

---

## 10. Kiểm thử và đánh giá

**Test** trả lời "code có chạy đúng không". **Eval** trả lời "câu trả lời có tốt không".

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q -p no:cacheprovider tests mcp_servers
cd web; npm test
```

- `tests/` chia theo chủ đề, khớp với các phần ở trên. Test dùng dữ liệu tạm và không đụng DB thật.
- **Golden test**: lưu nguyên văn một đầu ra (ví dụ system prompt) và so từng byte. Đổi prompt vô tình là test báo.
- `tests/structure/`: kiểm chính **quy tắc kiến trúc**, không để quy tắc chỉ nằm trên giấy.
- `evals/`: bộ câu hỏi có đáp án, đo truy hồi có trúng nguồn không.

---

## 11. Lộ trình đọc code

Đừng đọc từ trên xuống. Đi theo thứ tự này, mỗi chặng tự trả lời được câu hỏi rồi mới sang chặng sau.

| Chặng | Đọc | Câu hỏi tự kiểm |
|---|---|---|
| 1 | `CLAUDE.md`, tài liệu này | App có mấy tiến trình, cổng nào? |
| 2 | `bk_agent.py`, `app/main.py`, `app/schemas.py` | Một yêu cầu chat gồm những trường gì? |
| 3 | `app/core/chat/api.py` (hàm `chat`), `chat/main_path.py` | Tin chứa mật khẩu đi đâu? |
| 4 | `app/core/skills/api.py`, `skills/registry.py` | Muốn thêm skill phải tạo gì? |
| 5 | một skill đơn giản: `app/skill_runtime/wayfinding/` | Công cụ khai báo tham số ở đâu? |
| 6 | `app/core/agent/tools.py`, `runtime.py` | Vòng lặp dừng khi nào? |
| 7 | `app/core/tasks/task_agent.py`, `app/agent/confirmations.py` | Bấm duyệt hai lần thì sao? |
| 8 | `student_qa/regulations/retrieval.py`, `hybrid_retrieval.py`, `service.py` | Vì sao gộp bằng thứ hạng? |
| 9 | `mcp_servers/core/executor.py`, một thư mục trong `mcp_servers/tools/` | Tham số sai thì trả mã lỗi gì? |
| 10 | `web/src/pages/ChatPage.tsx`, `web/src/cards/registry.tsx` | Thẻ duyệt được vẽ ở đâu? |

Mỗi vùng có file `CLAUDE.md` riêng ghi quy ước của vùng đó. Đọc trước khi sửa.

**Mẹo:**

- Chạy app rồi mở `http://127.0.0.1:8000/docs` để xem và thử API.
- Đọc docstring đầu mỗi module: dự án giải thích **lý do** ngay tại đó.
- Đọc test của một module để biết nó được mong đợi làm gì.
- Ghi chú dạng `review F012`, `T-X-04` là mã lỗi hay tình huống cũ, giải thích vì sao có đoạn code đó.
- Một số tài liệu đã cũ: `docs/current_architecture.md` còn ghi code skill ở `skills/<skill>/skill.py`
  (nay ở `app/skill_runtime/`). `docs/student_ai_agent_architecture.md` là thiết kế đích, **chưa làm**.
  `notes/`, `scripts/archive/` là lịch sử.

**Bài tập nhỏ:**

1. Gõ `/hoi điều kiện xét tốt nghiệp` và lần theo hàm `run_command`.
2. Thêm một câu thử vào một test trong `tests/wayfinding/` rồi chạy riêng nhóm đó.
3. Dùng `mcp_servers/scripts/new_tool.py` tạo một công cụ nháp trên một **nhánh git riêng**, xem nó sinh ra file gì.

---

## 12. Từ điển thuật ngữ

| Thuật ngữ | Nghĩa |
|---|---|
| LLM | mô hình ngôn ngữ lớn |
| Token | mẩu chữ model xử lý; tính tiền theo token |
| Prompt, system prompt | chữ gửi cho model; phần "luật chơi" của nó |
| Agent | LLM biết chọn và gọi công cụ nhiều bước |
| Tool | một hàm mà agent được phép gọi |
| Skill | một nhóm năng lực: hướng dẫn cộng công cụ |
| RAG | tra tài liệu rồi mới trả lời |
| Chunk | một đoạn tài liệu đã cắt |
| Embedding | vector số biểu diễn ý nghĩa của câu |
| MCP | chuẩn kết nối agent với công cụ |
| Endpoint | một địa chỉ API |
| Schema | khuôn dữ liệu |
| SSE | server đẩy dữ liệu dần về trình duyệt |
| OAuth | cấp quyền mà không đưa mật khẩu |
| Mixin | class nhỏ ghép thêm hàm vào class khác |
| Receipt | biên nhận: kết quả đã lưu của một yêu cầu |
| Prompt injection | chữ độc hại dụ model làm sai |
