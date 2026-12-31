# Kế hoạch: bốn luồng tìm kiếm linear, hybrid, local, global

Trạng thái: **đã làm bước 1–5 (không đổi tên lớp ở bước 6)**, lập và làm ngày 2026-12-23. Kết quả chạy thật:
`evals/report/search_modes_20261223.md`. Mục 2 mô tả hiện trạng trước khi sửa.

> **Đổi quyết định Q1 (chủ dự án, 2026-12-23):** `local` và `global` kèm đoạn văn bản để có trích dẫn. Các mục bên dưới
> nói hai chế độ này "không trích dẫn", "trả thẳng chữ GraphRAG" hay có `answerable` là bản cũ. Luồng hiện tại:
>
> 1. tìm đoạn theo câu hỏi như linear; không có đoạn nào thì từ chối, không gọi GraphRAG;
> 2. gọi GraphRAG `local` hoặc `global`; lỗi thì trả lời bằng `linear`;
> 3. tách bản tổng hợp thành từng ý (`graph_points`, tối đa 12), tìm đoạn khớp cho mỗi ý, thêm tối đa 6 đoạn mới;
> 4. model trả lời viết theo `ANSWER_RULES` từ các đoạn; ý chỉ có trong bản tổng hợp thì không nêu.
>
> Khác `hybrid` ở bước 3: `hybrid` chỉ có đoạn tìm theo câu hỏi.

## 1. Mục tiêu

| Chế độ | Thành phần | Dùng khi | Nguồn trích dẫn |
|---|---|---|---|
| `linear` | BM25 + E5 + entity graph | tra cứu một thông tin cụ thể | có |
| `hybrid` | linear + GraphRAG local search | so sánh, nhiều ý, câu chưa rõ dạng | có (từ phần linear) |
| `local` | GraphRAG local search | hỏi quan hệ quanh một đối tượng | không |
| `global` | GraphRAG global search | hỏi tổng quan cả một mảng | không |

`auto` vẫn là giá trị yêu cầu (router tự chọn). `local` không kèm đoạn linear, vì kèm vào thì trùng với `hybrid`.
`global` theo cùng cách để bốn chế độ tách bạch (Q1 ở mục 7).

## 2. Hiện trạng

| Chế độ | Đã có chưa |
|---|---|
| linear | Đủ: `LinearGraphRetriever.search` (BM25 + một bước nhảy entity graph), gộp E5 bằng RRF (`rrf_k` = 60). Không sửa phần xếp hạng |
| hybrid | Đủ: linear + `graphrag query --method local` |
| local | Có một nửa, tên là `graph`. Router tự động không bao giờ chọn. Nếu gọi thì tìm được nhưng **không trả lời được**: `answer_searched` từ chối mọi kết quả không có đoạn linear |
| global | Chưa có trong app, chỉ có lớp `GlobalSearch` trong `scripts/benchmark_search.py` |

## 3. Chia luồng

### 3.1. Router (`regulations/routing.py`)

Router từ khóa, không gọi model, so khớp trên chữ đã bỏ dấu. Luật nào khớp trước thì dừng:

| # | Điều kiện | Chế độ |
|---|---|---|
| 1 | nơi gọi nội bộ truyền chế độ cụ thể | đúng chế độ đó |
| 2 | có tệp đính kèm, hoặc câu đòi bỏ qua hướng dẫn (`STEERING`) | không được là `local`/`global` (chuyển thành `hybrid`) |
| 3 | có từ **tổng quan**, không có từ tra cứu trực tiếp | `global` |
| 4 | có từ **quan hệ**, không có từ tra cứu trực tiếp, chỉ một câu hỏi | `local` |
| 5 | có từ **so sánh/tổng hợp ý**, hoặc từ tổng quan, từ quan hệ, hoặc hai câu hỏi | `hybrid` |
| 6 | có từ tra cứu trực tiếp | `linear` |
| 7 | không có tín hiệu nào | `hybrid` |

Luật 2 đặt ở `service.py` (router chỉ nhận câu hỏi). Lý do: câu trả lời của `local`/`global` không đi qua
`ANSWER_RULES` và GraphRAG không được thấy tệp của sinh viên.

Nhóm từ (tách từ `_graph` hiện có):

- **Tổng quan:** tổng quan, tổng hợp, khái quát, nhìn chung, nói chung, toàn bộ, tất cả các, các chủ đề, những chủ đề,
  bức tranh chung.
- **Quan hệ:** liên quan, mối quan hệ, quan hệ giữa, gắn với những.
- **So sánh, tổng hợp ý:** so sánh, khác nhau, khác gì, giống nhau, ảnh hưởng, các đơn vị, kết hợp, đồng thời, trường
  hợp nào, những trường hợp, vì sao, tại sao, lộ trình, kế hoạch, nên chọn, ưu tiên, lợi ích, rủi ro.
- **Tra cứu trực tiếp:** giữ nguyên `_direct`.

Ví dụ:

| Câu hỏi | Luật | Chế độ |
|---|---|---|
| Điều kiện bảo lưu là gì? | 6 | linear |
| So sánh bảo lưu và thôi học | 5 | hybrid |
| Em muốn bảo lưu | 7 | hybrid |
| Mối quan hệ giữa cảnh báo học tập và học bổng | 4 | local |
| Phòng Đào tạo liên quan đến những thủ tục nào? | 5 (có "thủ tục") | hybrid |
| Tổng quan các quy định về học bổng | 3 | global |
| Tổng quan về học phí | 5 (có "học phí") | hybrid |

Mô phỏng trên 385 câu trong `evals/`: 259 linear, 126 hybrid, **0 local, 0 global**, trùng số với router hiện tại.
Không đổi luồng của câu eval nào, và cũng nghĩa là **chưa có câu eval nào thử local hay global** (bước 5 bổ sung).

### 3.2. Sơ đồ

```mermaid
flowchart TD
    Q[Câu hỏi] --> D[Khôi phục dấu] --> R{Router}
    R -- linear, hybrid --> P[Linear: BM25 + entity graph<br/>+ E5, gộp RRF]
    P --> E{Có đoạn nào không?}
    E -- không --> N[Từ chối, không gọi model]
    E -- "có, linear" --> A[Model trả lời<br/>theo ANSWER_RULES]
    E -- "có, hybrid" --> H[GraphRAG local<br/>thêm vào ngữ cảnh] --> A
    R -- local --> L[GraphRAG local, 45 s]
    R -- global --> G[GraphRAG global, 100 s]
    L --> S[Hiện thẳng câu trả lời GraphRAG<br/>kèm nhãn chưa đối chiếu]
    G --> S
    L -. lỗi, quá giờ, không có dữ liệu .-> P
    G -. lỗi, quá giờ, không có dữ liệu .-> P
```

Khi `local`/`global` lỗi thì chạy lại bằng **linear** (không phải hybrid), kèm dòng báo lý do.

### 3.3. So sánh bốn luồng

| | linear | hybrid | local | global |
|---|---|---|---|---|
| Tìm đoạn văn bản | có | có | không | không |
| GraphRAG | không | local | local | global |
| Ai viết câu trả lời | model trả lời | model trả lời | GraphRAG | GraphRAG |
| Trích dẫn và link bấm được | có | có | không | không |
| Số model gọi | 1 | GraphRAG local + 1 | GraphRAG local | xem mục 4 |

## 4. Chi phí của global search

Đo từ 5 câu trả lời global đã lưu trong `reports/eval_runs/` (community level 2, `sypham98/deepseek-flash`),
trung vị mỗi câu:

| Lượt gọi model | Token vào | Token ra | Thời gian |
|---|---|---|---|
| 161 | khoảng 1,85 triệu | khoảng 31.000 | 50 s (44 đến 60 s) |

Chi phí phụ thuộc số community report phải đọc. Index hiện có: level 0: 34, level 1: 329, level 2: 553.

| `--community-level` | Số report | Ước tính token vào |
|---|---|---|
| 0 | 34 | khoảng 70.000 |
| 1 | 363 | khoảng 730.000 |
| 2 (mặc định CLI, đã đo) | 916 | 1,85 triệu |

Hai dòng đầu là **ước tính theo tỷ lệ số report, chưa đo**. Đề xuất mặc định **level 0**, đo thật trước khi chốt.

Index `output/` cũ hơn corpus, nên `local` và `global` có thể thiếu văn bản mới, và không có đoạn linear để bù.
Đánh index lại tốn phí, không nằm trong kế hoạch này.

## 5. Sửa những gì

### Bước 1. Enum, router, tìm kiếm

| File | Sửa |
|---|---|
| `app/schemas.py` (`RetrievalMode`) | đổi `GRAPH = "graph"` thành `LOCAL = "local"`, thêm `GLOBAL = "global"`; sửa chú thích ở `ChatRequest._always_auto` |
| `regulations/routing.py` | ba nhóm từ và thứ tự luật ở mục 3.1; câu `reason` cho từng chế độ |
| `regulations/search.py` | `use_linear` = linear, hybrid; `use_graph` = hybrid, local, global; quy tắc "không có đoạn thì không gọi GraphRAG" chỉ còn cho hybrid; truyền `method` cho adapter |

Lịch sử chat đã lưu không chứa `graph` (chat luôn gửi `auto`, router tự động không chọn `graph`), nên đổi tên không
cần chuyển dữ liệu. Bước 1 và 2 commit chung.

### Bước 2. GraphRAG adapter (`regulations/graphrag_adapter.py`)

- `query(question, method)`; `_query_cli` nhận `method` thay cho chuỗi cố định `"local"`.

| | local | global |
|---|---|---|
| Giới hạn thời gian | 45 s | 100 s |
| Số truy vấn cùng lúc | 2 | 1 (slot riêng) |
| Tham số thêm | không | `--community-level` (`GRAPHRAG_GLOBAL_LEVEL`, mặc định 0), `--no-dynamic-selection` |
| Model dự phòng khi lỗi nhanh | có | không (tránh trả tiền hai lần) |

- Giữ CLI trong tiến trình con. Không dùng `graphrag.api` trong app: docstring của adapter ghi cách đó đã làm server
  treo khi reload.
- Câu `NO_DATA_ANSWER` của GraphRAG ("I am sorry but I am unable to answer…") coi như không có kết quả.
- Vẫn đi qua `redact_user_text`.
- Ghi `GRAPHRAG_GLOBAL_LEVEL`, `GRAPHRAG_GLOBAL_ENABLED` vào `.env.example` (tắt global thì câu đó chạy hybrid).
- 100 s để còn dưới `UPSTREAM_TIMEOUT_S = 110` của tool MCP và `timeout_s: 120` trong `tool.yaml`.
- Đổi `subprocess.run` sang `Popen` có vòng chờ gọi `progress.checkpoint()`, để nút Dừng cắt được.

### Bước 3. Trả lời cho `local` và `global`

Hiện mọi nơi coi "không có đoạn linear" là "không trả lời được". Phải sửa từng nơi:

| File | Sửa |
|---|---|
| `student_qa/service.py` (`answer_searched`) | `local`/`global` có kết quả: trả thẳng văn bản GraphRAG (đã bỏ `[Data: …]`), mở đầu bằng nhãn "tổng hợp từ đồ thị tri thức, chưa đối chiếu với văn bản gốc", `citations=[]`, `links=[]`, `generated_by="graphrag-local"` hoặc `"graphrag-global"`, không gọi model trả lời. Không có kết quả: tìm lại bằng linear |
| `student_qa/service.py` | luật 2 ở mục 3.1; `found_detail` ghi "GraphRAG local/global" thay vì "Không thấy đoạn nào"; báo bước chờ trước global |
| `app/core/chat/api.py` (ba chỗ kiểm `retrieval.linear`) | chấp nhận thêm câu trả lời có `retrieval.graph` ở chế độ local/global |
| `student_qa/agent_tools.py` (`answer`, `render`) | cùng điều kiện trên |
| `student_qa/retrieval/api.py` | `found` và `detail` đúng cho local/global (kết quả nằm ở `graph_summary`); mô tả trường `mode` |

Nên viết một hàm chung (ví dụ `answerable(retrieval)`) và dùng ở mọi chỗ trên, để điều kiện không lệch nhau.

`link` trong văn bản GraphRAG không bấm được (`links=[]`). Dòng cảnh báo sẵn có ở `web/src/chat/Message.tsx` vẫn
hiện. Sinh lại `web/src/api/schema.d.ts` bằng `npm run gen:api`.

Đánh đổi: `local`/`global` không theo `ANSWER_RULES`, nên không kiểm hạn đã qua, không lọc theo khóa hay chương
trình. Đó là lý do quy tắc router cho hai chế độ này hẹp.

### Bước 4. Đo thật (tốn phí, chỉ chạy khi bạn cho phép)

- 3 đến 5 câu tổng quan ở level 0 và level 1: số lượt gọi, token, thời gian, đọc câu trả lời.
- 3 đến 5 câu quan hệ chạy `local`: đọc câu trả lời, so với `hybrid`.
- Chốt level mặc định và giới hạn thời gian theo số đo.

### Bước 5. Test, eval, tài liệu

Test sửa: `test_student_qa_router.py`, `test_routing_controls.py`, `test_request_fingerprint.py`,
`test_regulations_pii_boundary.py` (đổi `GRAPH` sang `LOCAL`), `tests/chat/test_api.py` và `test_retrieval_api.py`
(chỗ gửi `"mode": "graph"`).

Test thêm (giả lập `subprocess`, không gọi model):

- router chọn đúng bốn chế độ;
- adapter truyền đúng `--method`, level, giới hạn thời gian, slot;
- `local`/`global` có kết quả thì trả lời không gọi model trả lời, không có trích dẫn, không link;
- `local`/`global` lỗi, quá giờ, `NO_DATA_ANSWER` thì trả lời bằng linear;
- có tệp đính kèm hoặc câu `STEERING` thì không vào `local`/`global`;
- Dừng giữa chừng thì tiến trình con bị kết thúc.

Eval: đổi 16 dòng `"mode": "graph"` trong `evals/regulations/graph_questions.jsonl` thành `local`; thêm bộ câu hỏi
quan hệ và tổng quan (khoảng 20 câu mỗi loại) để kiểm router.

Tài liệu: `app/skill_runtime/student_qa/CLAUDE.md`, `SKILL.md`, `references/retrieval_api.md`, `docs/current_architecture.md`,
`docs/huong_dan_nguoi_moi.md`, `README.md`, `mcp_servers/tools/documents/search_regulations/tool.yaml`, rồi chạy
`scripts/lint_skills.py`; cuối cùng cập nhật `docs/bk_agent_progress.md`.

`SKILL.md` và tài liệu kiến trúc đang ghi "bản tổng hợp GraphRAG không bao giờ là căn cứ duy nhất". Với `local` và
`global` quy tắc này đổi, phải ghi lại rõ.

### Bước 6 (tùy chọn). Đổi tên cho đỡ nhầm

`HybridRegulationRetriever` thực ra là linear (BM25 + E5). Có thể đổi thành `FusedRegulationRetriever`, commit riêng.
Giữ biến `EMBEDDING_HYBRID_ENABLED` và giá trị `retriever="hybrid"` của trích dẫn vì đã nằm trong cấu hình và lịch sử.

## 6. Không đổi

- Cách xếp hạng linear.
- Khi E5 đang nạp hoặc lỗi, linear tạm chạy BM25 + entity graph (dự phòng, không phải chế độ riêng).
- `linear` và `hybrid` vẫn giữ quy tắc "không có đoạn có nguồn thì không trả lời".
- Người dùng không chọn chế độ trong giao diện.
- `output/`, `settings.yaml`, prompts. `drift_search`, `basic_search` là cấu hình của thư viện GraphRAG, app không gọi.

## 7. Cần bạn chốt

| # | Câu hỏi | Đề xuất | Phương án khác |
|---|---|---|---|
| Q1 | `local`, `global` là GraphRAG thuần? | **Thuần**: đúng bốn luồng tách bạch | Kèm đoạn linear để có nguồn; khi đó `local` gần như trùng `hybrid` |
| Q2 | Ai chọn `local`, `global`? | **Router tự chọn** với quy tắc hẹp | Chỉ khi gõ lệnh |
| Q3 | Community level của global | **0**, chốt sau khi đo | 1 hoặc 2: tốn gấp khoảng 10 đến 27 lần |
| Q4 | Câu không có tín hiệu (luật 7) | **Giữ `hybrid`** | `linear`: nhanh và rẻ hơn; đo ngày 2026-12-23 không thấy bật local cải thiện có ý nghĩa (p = 1,00, 98 câu) |
