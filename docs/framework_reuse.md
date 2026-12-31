# Tái sử dụng code và logic từ các framework agent

27/11/2026 · đọc mã nguồn, không chạy · trạng thái: **đề xuất, chưa duyệt**

Tài liệu này trả lời câu hỏi: BK-Copilot lấy được gì từ các framework agent mã nguồn mở hay được nhắc tới. Nó bổ sung cho [skill_expansion_plan.md](lich_su/skill_expansion_plan.md). Các mã việc C1–C8, Đ0–Đ5 ở đây là mã của kế hoạch đó.

**Cách đọc mã.**
- LangGraph 1.2.19, deepagents 0.7.32 và langchain đọc trong `.venv`, vì đã là dependency của dự án.
- 9 gói còn lại tải dạng wheel (`pip download --no-deps --only-binary`), giải nén vào thư mục tạm chỉ để đọc, không cài, không chạy: openai-agents 0.26.0, pydantic-ai-slim 2.75.0, pydantic-graph 2.75.0, llama-index-core 0.14.26, haystack-ai 3.5.0, dspy 3.5.0, browser-use 1.0.8, mcp 2.3.0, letta 0.34.12.
- Số dòng `file:line` của framework tính theo đúng các phiên bản này.

**Giấy phép.** Tất cả đều cho phép chép logic nếu giữ ghi chú bản quyền:
- MIT: LangGraph, deepagents, pydantic-graph, openai-agents, pydantic-ai, LlamaIndex, DSPy, browser-use, mcp.
- Apache-2.0: Haystack, Letta. Khi chép phải ghi rõ đã sửa.

---

## 1. Kết luận

**Không thêm framework nào vào runtime.** Chỉ chép một số logic nhỏ, khoảng 25–80 dòng mỗi chỗ, kèm ghi chú giấy phép. Có một ngoại lệ là saver Postgres cho orchestrator DeepAgents.

Bốn lý do chặn việc thay thế lớn:

1. **LangGraph `interrupt()` chạy lại node từ đầu khi resume.** Docstring ở `langgraph/types.py:918` ghi: "The graph resumes from the start of the node, **re-executing** all logic". Bước bấm Xác nhận trên QLĐT hay lưu lịch nằm trong cùng node sẽ chạy hai lần.
   - BK làm ngược lại: tác vụ đang `confirmed` + `running` mà bị ngắt thì đánh dấu "chưa rõ kết quả" và không chạy lại (`app/core/tasks/task_agent.py:78-87`).
   - `Command(resume=…)` không có TTL, cũng không gắn với hash của bản xem trước. `confirmations.py` có cả hai.
2. **OpenAI Agents SDK và Pydantic AI cần `openai` 3.x**, còn dự án ghim `openai>=2.20,<3` (`requirements.txt:11`). Cụ thể:
   - Agents SDK 0.26: `openai<4,>=3.0.0`.
   - Extra `openai` của Pydantic AI 2.75: `>=3.50.0`.
   - Cả hai đều async, trong khi BK gọi đồng bộ.
   - Riêng Agents SDK luôn gửi `response_format=json_schema` cho output có cấu trúc, mà DeepSeek chỉ nhận `json_object`.
3. **LlamaIndex, Haystack và DSPy không giải được lỗi còn mở của student-qa.** Không framework nào kiểm trích dẫn sau khi model trả lời (#3 trong REVIEW-SKILLS). RRF của BK đã cho cùng thứ hạng với Haystack. Ngưỡng điểm chỉ là một phép so sánh; phần khó là hiệu chỉnh ngưỡng, và việc đó framework không làm.
4. **browser-use trái chính sách của dự án**:
   - model viết Python vào REPL và có cả shell (`agent/prompt.py:5-7`, `:31`);
   - hộp thoại JS tự được chấp nhận (`ax.py:325-333`);
   - có bộ giải captcha (`prompt.py:69-74`);
   - để LLM tự chấm thành công (`agent/judge.py:37-56`).
   
   Đăng ký lớp không đảo ngược được, nên giữ Playwright tất định.

---

## 2. Bảng đối chiếu theo nhu cầu của BK-Copilot

### 2.1 Bộ máy tác vụ và xác nhận (chat_tasks, confirmations, agent_runtime)

| Cơ chế | Framework (file:line) | Chỗ tương ứng BK | Khuyến nghị |
|---|---|---|---|
| `interrupt` / `Command(resume)` | langgraph `types.py:903-1046`, `:833-857` | `confirmations.py:15-53`, `chat_tasks.py:474-487` | **Không dùng** (lý do 1) |
| Chế độ ghi checkpoint `sync`/`async`/`exit` | langgraph `types.py:98-104`; mặc định `async` ở `pregel/main.py:2692` | `persist()` sau mỗi bước (`agent_runtime.py:88-189`), đồng bộ | **Chép ý**: ghi thành quy tắc "luôn đồng bộ". `async` có thể mất bước cuối khi app sập |
| Lịch sử trạng thái (time travel) | langgraph `get_state_history` `pregel/main.py:1510-1518` | `put_state` ghi đè toàn bộ; `agent_run_history` chỉ giữ 8 tóm tắt | **Chép logic**: bảng chỉ ghi thêm `agent_steps(session, run_id, step, state_json)` để gỡ lỗi |
| Saver bền | Trong `.venv` chỉ có `checkpoint/memory` (InMemorySaver) | orchestrator `InMemorySaver` + LRU 200 luồng (`orchestrator.py:32-55`) | **Dùng thư viện** `langgraph-checkpoint-postgres` trước khi bật cờ orchestrator (psycopg 3 đã có) |
| HITL của deepagents | `create_deep_agent(interrupt_on=…)` `deepagents/graph.py:289-305`, middleware `langchain/agents/middleware/human_in_the_loop.py:758-815` | Orchestrator chỉ đọc | **Không dùng** cho tới khi orchestrator có tool ghi |
| `allowed_decisions` (approve/edit/reject) theo từng action | `human_in_the_loop.py:72-112` | `confirm_draft` chỉ có chốt hoặc hủy | **Chép ý** (tùy chọn): cho "sửa" với bản nháp lịch, không cho với đăng ký |
| Duyệt theo `call_id` | openai-agents `tool.py:500-512`, `run_state.py:1381-1420` | draft_hash + TTL, kiểm lại hash khi thực thi (`approvals.py:112`) | **Không dùng**: kém chặt hơn BK |
| Hash trên tham số đã validate; duyệt kèm sửa | pydantic-ai `_deferred.py:42-70` (`validated_args`), `:179-197` (`ToolApproved(override_args)`), `:236-255` (`answered_by`) | `confirmations.draft_hash` | **Chép 2 ý**: tính hash trên intent đã chuẩn hóa; sửa thì validate lại và tính hash mới; thêm `answered_by` vào sự kiện `action.confirmed` |
| Graph nhẹ | pydantic-graph 2.75 không còn module persistence | — | **Không dùng** |

Hai lỗ hổng thật mà không framework nào vá:
- `session_lock` chỉ có hiệu lực trong một tiến trình (`chat_tasks.py:29-45`);
- `put_state` ghi đè mà không kiểm phiên bản.

Đề xuất thêm cột `version` và ghi bằng `UPDATE … WHERE version=?`. Việc này chỉ cần khi chạy nhiều worker.

### 2.2 Validator, guardrail, trace, handoff

| Cơ chế | Framework (file:line) | Chỗ tương ứng BK | Khuyến nghị |
|---|---|---|---|
| `ModelRetry` + đếm lần sửa + feedback lỗi | pydantic-ai `exceptions.py:84-100`, `_agent_graph.py:1041-1066`, `messages.py:2994-3013` (lỗi pydantic dạng JSON, bỏ `input`) | `task_intents.py:917-937`: sửa một lần, nhưng lần sửa chạy trên **model dự phòng tiếp theo** | **Chép logic** → `app/core/validation.py::validate_with_repair(call, schema, checks, max_repairs=2)`. Sửa trên **cùng** model; chuyển model chỉ khi lỗi API. Đây là "validator chung" (skill_specs mục 3.4, P0) |
| FallbackModel | pydantic-ai `models/fallback.py:79-136` | `llm.first_answer` (`llm.py:73-89`) | **Không dùng**: tương đương; BK còn coi câu trả lời rỗng là lỗi |
| UsageLimits kiểm trước mỗi request | pydantic-ai `usage.py:548-574`, `:635-648` | `MAX_STEPS=6`, `MAX_SECONDS=90` | **Chép**: thêm trần token cho `agent_run` |
| Guardrail chặn và guardrail song song | openai-agents `guardrail.py:20-31`, `:100`; `run_internal/guardrails.py:213-242` | Chặn mật khẩu (`chat_tasks.py:73`), câu "dữ liệu không tin cậy" trong prompt | **Chép mẫu**: danh sách `(tên, blocking, fn)`; chặn mật khẩu là blocking; mỗi lần chặn phát `answer.refused`. Che PII vẫn là bước biến đổi riêng, không phải guardrail |
| Trace / span / processor | openai-agents `tracing/processor_interface.py:9-136`, `span_data.py:28-297`; mặc định gửi về `api.openai.com` (`processors.py:46`) | `telemetry.py` (một span Langfuse); danh mục sự kiện skill_specs 7.0 chưa có | **Chép API tối thiểu** → C6 `app/core/trace.py`: `emit(event, **fields)` + sink SQLite, tùy chọn sink Langfuse. Không lấy SDK vì exporter gửi dữ liệu ra ngoài |
| Handoff + `input_filter` | openai-agents `handoffs/__init__.py:72-195`, `history.py:83-98` (tự nhận "not a redaction mechanism") | `advisory_topic`, `recent_dates`, `last_registration` | **Chép ý** → C8: model `HandoffPackage(from, to, reason, citations, slots, hop)` thay vì chuyển transcript; tự đếm `hop ≤ 3` |

### 2.3 Hỏi đáp quy chế (RAG)

| Cơ chế | Framework (file:line) | Chỗ tương ứng BK | Khuyến nghị |
|---|---|---|---|
| Đánh số nguồn trong context | llama `query_engine/citation_query_engine.py:39-60`, `:343` | `regulations/search.py:171-179` (header `[Nguồn: …]`, chưa có số) | **Chép ý**: header `[n] [Nguồn: …]`. Không cắt lại đoạn, vì đoạn của BK đã là một Điều/mục |
| Đọc `[n]` từ câu trả lời | haystack `components/builders/answer_builder.py:14-15` (`\[(\d+)\]`, bản mở rộng `[1,3-4]`), `:226-232`, `:281-306` | Không có | **Chép logic** (~25 dòng, Apache-2.0) vào `student_qa/citations.py` |
| Kiểm trích dẫn sau khi trả lời | **Không framework nào có** | #3 còn mở (RS 9) | **Tự viết**, thiết kế ở mục 3.1 |
| RRF | haystack `utils/misc.py:194-206` (k=61, rank từ 0); llama `retrievers/fusion_retriever.py:122-135` | `hybrid_retrieval.py:158-164` (k=60, rank từ 1) | **Không đổi**: cùng thứ hạng |
| Ngưỡng điểm | llama `postprocessor/node.py:70-100` | `retrieval.py:434` (`score > 0`) | **Chép ý**, kèm hiệu chỉnh offline (mục 3.2) |
| Rerank bằng LLM | llama `postprocessor/llm_rerank.py`; haystack `rankers/llm_ranker.py` | — | **Không dùng**: mỗi câu hỏi tốn thêm một lần gọi trả phí |
| Cross-encoder | llama `postprocessor/sbert_rerank.py` (cần torch) | `remaining_work.md`: "cross-encoder rerank" chưa thử | **Không dùng thư viện**. Nếu thử thì xuất bge-reranker-v2-m3 sang ONNX, chạy trên `onnxruntime` sẵn có, chỉ rerank top 24. Cần đo độ trễ CPU trước (model ~568M tham số; chưa kiểm trong mã) |
| Chấm faithfulness bằng LLM | haystack `evaluators/faithfulness.py:18-50`, `:133-139` (tách câu khẳng định, mỗi câu 0/1) | `scripts/eval_regulations.py:191-220` `_outside_evidence` (so khớp cố định) | **Chép prompt**, dịch tiếng Việt, vào eval script; chỉ chạy khi chủ dự án duyệt (trả phí) |
| Tối ưu prompt | dspy `teleprompt/mipro_optimizer_v2.py:46-49`, `:285` | `tests/golden/intent_system_prompt.txt` khóa từng byte | **Không dùng ở runtime**. Có thể thử offline một lần (vài trăm đến ~1000 lần gọi), chỉ lấy chỉ dẫn nó đề xuất rồi chép tay. Rủi ro overfit vì tập routing chỉ ~270 câu |
| `Refine` / BestOfN | dspy `predict/refine.py:41-63` | — | **Chép ý**: kiểm thất bại thì gọi lại đúng một lần |
| Hiệu lực văn bản (#11) | Không framework nào có (`node_recency` chỉ xếp theo ngày) | `> Văn bản:` trong context | **Tự viết**: đọc thành metadata, nhân trọng số như `POSTGRAD_WEIGHT` |

### 2.4 Cổng QLĐT, MCP, bộ nhớ

| Cơ chế | Framework (file:line) | Chỗ tương ứng BK | Khuyến nghị |
|---|---|---|---|
| Kiểm domain trước hành động | browser-use `domains.py:214-231` (tự ghi "a guard for an aligned model, not a sandbox") | `_on_portal` (`qldt_portal.py:120-126`) chỉ được gọi ở `:116` | **Chép ý** (vài dòng): gọi lại `_on_portal(page.url)` ngay trước khi bấm nút xác nhận ở `qldt_portal.py:334` và `:340`, sai thì dừng |
| Hộp thoại JS | browser-use tự chấp nhận (`ax.py:325-333`) | Hộp xác nhận của cổng là dialog trong trang (`get_by_role("dialog")`), không phải hộp JS gốc | **Không dùng**. Có thể gắn `page.on("dialog")` để ghi lại rồi dừng, nhưng giá trị thấp |
| MCP server | mcp `mcpserver/server.py:157-186`, `:404-419`, `:669` (`annotations`); v2 đã bỏ `fastmcp` (`fastmcp.py:1-16`) | `regulations/search.py`, `agent_tools.py:87-94` | **Dùng thư viện, tùy chọn, ở tiến trình riêng** qua stdio: trước tiên chỉ mở `regulation_search` với `readOnlyHint`. Tool lịch và đồ thị chỉ bật khi sinh viên chủ động bật. **Không** đưa tool ghi, gửi mail hay đăng ký nào vào |
| Elicitation | mcp `mcpserver/context.py:196-227` (client là agent có thể "automatically generating a response") | Nháp → chốt | **Không dùng làm xác nhận**: không chứng minh được người thật đã bấm |
| Dùng MCP server ngoài (Google Calendar) | mcp `client/session.py:388`, `:993` | Client Google riêng, nhãn `google-confirmed` | **Không dùng**: không kiểm soát được tool ghi của server ngoài; mất phần đối chiếu trùng lịch |
| Khối bộ nhớ có giới hạn và trường read-only | letta (bản Node) `memory-constraints.js:33-71`, `:161-186` | `private_graph` (xung đột, `node_history`, `user-confirmed`) | **Chép ý**: hồ sơ sinh viên (khóa, CTĐT, lớp, sở thích) là một node có schema cố định và giới hạn cỡ; các trường do Trường cấp để model chỉ đọc; sửa qua nháp → chốt. **Không** cho model tự sửa bộ nhớ như Letta |

Wheel letta 0.34.12 là Letta Code (bản Node đóng gói). Wheel này không có schema `Block` hay các tool `core_memory_*` của Python, nên phần Letta chỉ dựa trên các file JS.

---

## 3. Thiết kế chi tiết cho hai việc đáng làm nhất

### 3.1 Kiểm trích dẫn (#3), không gọi model thêm

File mới `app/skill_runtime/student_qa/citations.py`, khoảng 80 dòng:

1. `search.py:171-179` thêm số vào header: `[n] [Nguồn: … | …]`. Context và danh sách citation dựng từ **cùng** một danh sách đoạn; việc này cũng đóng #6.
2. Prompt (`service.py`) thêm câu: "Mỗi câu nêu quy định kết thúc bằng [n] của đoạn làm căn cứ; không có đoạn nào thì không nêu." Đây là thay đổi prompt, nên gom vào lần eval trả phí RS 9 / Đ2.
3. Hậu kiểm:
   - (a) Đọc `[n]` theo cách Haystack (`answer_builder.py:281-306`); bỏ `n` ngoài khoảng 1..N.
   - (b) Với mỗi câu, lấy số hiệu văn bản bằng regex `_LEGAL_REFERENCE` (`scripts/eval_regulations.py:53-55`). Thêm mẫu "QĐ" vì regex hiện chưa có. Chuẩn hóa rồi đòi chuỗi đó có trong đoạn `[n]` được gắn.
     - Khớp với đoạn khác thì sửa số `[n]`.
     - Không khớp đoạn nào thì xóa số hiệu hoặc ghi "(chưa đối chiếu được)".
   - (c) `citations` chỉ giữ các đoạn thực sự được trích.
   - (d) Câu có số liệu mà không có `[n]`: gọi lại một lần qua `validate_with_repair`, sau đó mới đánh dấu.
   - (e) Khi hiển thị, đổi `[n]` thành số chú thích. Khi stream, kiểm sau khi nhận đủ câu trả lời.
4. Test: ca "Điều 99 QĐ 9999" bịa (REVIEW #3) phải bị xóa hoặc đánh dấu.

### 3.2 Ngưỡng liên quan (#5), không trả phí

- Tín hiệu 1: BM25 của đoạn đứng đầu chia cho Σ idf các từ trong câu hỏi. Chia như vậy vì BM25 thô tăng theo độ dài câu hỏi.
- Tín hiệu 2: cosine E5 lớn nhất (`hybrid_retrieval.py:131`). Cosine E5 thường sát nhau (comment ở `:152-154`).
- Chỉ từ chối khi **cả hai** dưới ngưỡng; trả `no-retrieval` như hiện tại.
- Hiệu chỉnh offline:
  - tập dương: real, vague, holdout;
  - tập âm: 14 câu `unanswerable` cộng ~50 câu ngoài phạm vi viết mới;
  - chọn ngưỡng sao cho tập dương không mất câu nào.
- Cờ `no_evidence` do model tự báo thì phải chờ RS 9.

---

## 4. Các framework trong danh sách nhưng không đọc mã

Các mục dưới đây đánh giá theo vai trò, không đọc mã, vì không khớp nhu cầu nào ở mục 2:

| Nhóm | Framework | Lý do không đọc hoặc không dùng |
|---|---|---|
| Đa agent theo vai trò | CrewAI, AG2/AutoGen, Microsoft Agent Framework, Google ADK, smolagents, Mastra, Agno | BK là một trợ lý, skill khai báo trong code. Đa agent làm tăng số lần gọi model mà không giải lỗi nào đang mở. smolagents cho model viết code để gọi tool: cùng rủi ro như browser-use |
| Agent lập trình | OpenHands, SWE-agent, Aider, Cline, Roo Code | Không cùng bài toán |
| Điều khiển trình duyệt và giao diện | Stagehand (TS), Skyvern, UI-TARS | Cùng kết luận như browser-use: đăng ký lớp phải tất định |
| Low-code | Dify, n8n, Langflow, Flowise, Coze Studio | Chạy thêm một nền tảng song song với app FastAPI; trái quyết định "chạy local một người dùng" |
| Agent nghiên cứu | GPT Researcher, STORM, OpenDeepResearch | Tìm trên web tự do, trái quy tắc "chỉ nguồn `*.hust.edu.vn`" |
| Giao thức | A2A | Không có agent ngoài nào cần nói chuyện với BK |
| Kho vector và embedding | Qdrant, pgvector, bge-m3 | BK đã có E5 ONNX + RRF chạy local. Đổi sang bge-m3 thì phải dựng lại chỉ mục và đo lại toàn bộ eval truy hồi (miễn phí, nhưng tốn công). Chỉ nên thử nếu eval truy hồi còn câu trượt mà E5 là nguyên nhân |

Về các gợi ý kèm danh sách ("LlamaIndex/Haystack + Qdrant + bge-m3", "LangGraph cho điều phối", "Pydantic AI / Agents SDK"):
- Các gợi ý này hợp với một dự án bắt đầu từ đầu.
- BK đã có những thành phần tương đương, được kiểm bằng test và eval.
- Thay framework vào lúc này sẽ mất các bảo đảm đã có: receipt, draft_hash/TTL, golden prompt, cổng BM25. Đổi lại không đóng được lỗi nào trong số đang mở (#3, #5, #11).

## 5. Việc đề xuất, theo thứ tự

| # | Việc | Nguồn ý tưởng | Đổi golden? | Gắn với kế hoạch |
|---|---|---|---|---|
| 1 | `validate_with_repair` (sửa ≤ 2 lần trên cùng model, tách khỏi chuyển model dự phòng) | Pydantic AI | Không | skill_specs 3.4, P0 |
| 2 | `app/core/trace.py` `emit()` + sink SQLite/Langfuse | Agents SDK tracing | Không | C6, Đ0 |
| 3 | Gọi lại `_on_portal` trước nút xác nhận QLĐT | browser-use | Không | academic-registration |
| 4 | Kiểm trích dẫn `[n]` (mục 3.1) | LlamaIndex + Haystack | **Có** (một câu prompt) | RS 9, Đ2 |
| 5 | Ngưỡng liên quan hai tín hiệu (mục 3.2) | LlamaIndex | Không | #5 |
| 6 | Hash trên intent đã chuẩn hóa, `answered_by`, `allowed_decisions` | Pydantic AI, LangChain HITL | Không | C5 |
| 7 | Bảng `agent_steps` chỉ ghi thêm; `version` cho `put_state` | LangGraph | Không | C3, chạy nhiều worker |
| 8 | `HandoffPackage` (hop ≤ 3) | Agents SDK | Có thể | C8 |
| 9 | Saver Postgres cho orchestrator (khi bật cờ) | LangGraph | Không | orchestrator |
| 10 | MCP server chỉ đọc qua stdio (`regulation_search`) | MCP SDK | Không | tùy chọn |
| 11 | Prompt faithfulness cho eval (trả phí) | Haystack | Không | eval |
| 12 | Thử cross-encoder ONNX, DSPy offline | — | — | chỉ khi eval cho thấy cần |

Chưa kiểm chứng (không chạy mã):
- Tên và phiên bản gói saver Postgres tương thích với checkpoint 4.3.1.
- DeepSeek có nhận `json_schema` với `strict=False` không.
- langchain-openai 1.x có chạy với openai 3.x không.
- Độ trễ của cross-encoder trên CPU.
- Claude Desktop/Jan có hỗ trợ elicitation trên thực tế không.
