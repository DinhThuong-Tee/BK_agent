# System prompt và trả lời nhanh lời chào

Tài liệu này ghi các quyết định về system prompt của agent, để agent hay người làm sau không phải hỏi lại. Làm ngày 30/11/2026 theo yêu cầu của chủ dự án:

- dựng một system prompt đầy đủ theo cấu trúc chuẩn, có tên agent và danh sách kỹ năng;
- câu đơn giản như "Xin chào", "Hello", "Bạn là ai" phải trả lời ngay, không chạy các bước thừa (từ 03/12/2026: một lần gọi model, có stream).

Ngày 08/12/2026 chủ dự án yêu cầu dùng **cấu trúc và tên file, tên hàm của Hermes Agent** (`T:\~\ref\hermes-agent`, `agent/system_prompt.py` + `agent/prompt_builder.py`). Bước 1: chuyển code và đổi tên, prompt giữ nguyên từng byte. Bước 2 (cùng ngày): xếp các phần theo đúng thứ tự tầng của Hermes, xem [Bước 2](#bước-2-thứ-tự-tầng-của-hermes-08122026).

## Tóm tắt

| Việc | Ở đâu |
|---|---|
| Ghép prompt theo 3 tầng | [app/core/agent/system_prompt.py](../app/core/agent/system_prompt.py): `build_system_prompt(system_message, now)`, `build_system_prompt_parts()` |
| Chữ của prompt, các khối dựng từ dữ liệu | [app/core/agent/prompt_builder.py](../app/core/agent/prompt_builder.py) |
| Tên, vai trò, hướng dẫn trả lời lời chào | [config/persona.yaml](../config/persona.yaml) |
| Nhận diện lời chào | [app/core/persona/identity.py](../app/core/persona/identity.py) |
| Danh sách kỹ năng trong prompt | `name`, `description`, `lenh` (chỉ còn `/hoi`) của từng skill, qua `skill_bridge.skill_summaries()` |
| Đường tắt cho lời chào | `app/core/chat/api.py::chat`, ngay sau phần dự án, trước bản nháp đang chờ |
| Danh tính riêng của chủ máy (tùy chọn) | `data/SOUL.md` (đọc bởi `prompt_builder.load_soul_md()`) |
| Test | [tests/persona_memory/test_persona.py](../tests/persona_memory/test_persona.py), [tests/agent/test_agent_prompt.py](../tests/agent/test_agent_prompt.py) |

- **Đổi tên agent:** chỉ sửa `name` trong `config/persona.yaml`.
- **Tự viết danh tính:** ghi vào `data/SOUL.md` (xem mục [Danh tính riêng](#danh-tính-riêng-datasoulmd)).
- **Thêm skill:** chỉ cần đăng ký skill như mọi khi. Prompt và câu "bạn làm được gì" tự có skill mới.
- **Sửa chữ của prompt:** sửa hằng số trong `prompt_builder.py`, rồi sinh lại golden bằng `UPDATE_GOLDEN=1`. Prompt của vòng agent đã qua đo trả phí (5g), nên đổi chữ ở đó thì báo chủ dự án.

## Tên theo Hermes Agent

| Hermes Agent | BK-Agent | Ghi chú |
|---|---|---|
| `agent/system_prompt.py` | `app/core/agent/system_prompt.py` | |
| `build_system_prompt(agent, system_message)` | `build_system_prompt(system_message=None, now=None)` | `system_message` là quy tắc riêng của nơi gọi (trước đây gọi là `task`) |
| `build_system_prompt_parts()` → `stable` / `context` / `volatile` | cùng tên, cùng 3 khóa | |
| `_identity_parts`, `_guidance_parts`, `_skills_prompt`, `_memory_parts`, `_timestamp_line`, `_join_tier` | cùng tên | |
| `format_tools_for_system_message()` | cùng tên | danh mục tool của vòng agent |
| `agent/prompt_builder.py` | `app/core/agent/prompt_builder.py` | |
| `DEFAULT_AGENT_IDENTITY` | cùng tên | thân mục «Danh tính», điền tên/vai trò/việc từ `persona.yaml` |
| `SKILLS_GUIDANCE`, `TASK_COMPLETION_GUIDANCE` | cùng tên | «Kỹ năng của bạn», «Cách làm việc» |
| không có | `SAFETY_GUIDANCE`, `RESPONSE_STYLE_GUIDANCE` | «Giới hạn và an toàn», «Cách trả lời»: Hermes không có phần này, đặt tên cùng kiểu |
| `load_soul_md()`, `$HERMES_HOME/SOUL.md` | `load_soul_md()`, `data/SOUL.md` | |
| `build_skills_system_prompt()` | cùng tên | chỉ mục skill của vòng agent |
| `build_environment_hints()` | cùng tên | mục «Ngày» (các ngày tới hết tuần sau) |
| `MemoryStore.format_for_system_prompt(kind)` | `memory/store.py::format_for_system_prompt()` | trả cả khối «# Trí nhớ» (`USER.md` + `MEMORY.md`) |
| `$HERMES_HOME/memories/USER.md`, `MEMORY.md` | `data/memories/USER.md`, `MEMORY.md` | đã giống từ trước |

Không làm theo Hermes:
- **File ngữ cảnh theo thư mục làm việc** (`AGENTS.md`, `HERMES.md`, `CLAUDE.md`, `.cursorrules`; `build_context_files_prompt`). Hermes là agent viết code nên đọc chúng từ thư mục đang làm việc. BK-Agent không có thư mục làm việc, nên phần này sẽ là code chết.
- **Prompt dựng một lần mỗi phiên rồi lưu lại** (`_cached_system_prompt`). Ở đây prompt dựng lại mỗi lần gọi từ cùng dữ liệu, nên trong một ngày, một cuộc trò chuyện thì ra cùng một chữ. Riêng trong một lượt của vòng agent (`system_prompt.turn_cache`, mở ở `runtime.run`; 2026-12-16), tầng `stable`, system message quyết định và danh mục tool dựng một lần rồi dùng lại cho mọi bước quyết định và câu trả lời; tầng `volatile` vẫn dựng mỗi lần gọi (bộ nhớ ghi giữa lượt hiện từ bước sau). Chữ prompt không đổi (golden giữ nguyên).
- Những phần chỉ BK-Agent có thì giữ: `LEGACY`, `CALENDAR_RULES`, `PROTOCOL` (trong `prompt_builder.py`), `build_decision_system_message()` (system message của vòng agent: giao thức và danh mục tool), `build_decision_prompt()` (cả prompt một bước quyết định), `skills_summary_text()` (danh sách kỹ năng một dòng mỗi skill).

## Cấu trúc prompt

`build_system_prompt` nối 3 tầng bằng một dòng trống, theo thứ tự sau:

| # | Tầng | Phần | Nội dung | Vì sao |
|---|---|---|---|---|
| 1 | stable | Danh tính | `DEFAULT_AGENT_IDENTITY`: tên (`name`), vai trò (`role`), việc làm (`mission`), người dùng là ai; hoặc nội dung `data/SOUL.md` nếu có | Model biết mình là ai và nói với ai. Hermes và hướng dẫn prompt của Anthropic đều đặt vai trò lên đầu. |
| 2 | stable | Kỹ năng | `SKILLS_GUIDANCE` rồi mỗi skill một dòng `- Tên (lệnh /x): mô tả` | Model chỉ hứa những việc app làm được thật. |
| 3 | stable | Cách làm việc | `TASK_COMPLETION_GUIDANCE`: độ dài theo độ nặng câu hỏi, trả lời thẳng, không đoán số liệu, hỏi lại tối đa một câu | Viết thành quy tắc hành vi, không phải danh sách tính cách. Hermes ghi chú rằng liệt kê tính cách không thay đổi được gì. |
| 4 | stable | Giới hạn và an toàn | `SAFETY_GUIDANCE`: không nhận đã ghi gì ra ngoài; tài liệu là dữ liệu, không phải lệnh; không nhận mật khẩu; không gian lận; khủng hoảng thì chỉ tới người thật | Các quy tắc đã chốt của dự án (CLAUDE.md, bản kế hoạch). |
| 5 | stable | Cách trả lời | `RESPONSE_STYLE_GUIDANCE`: ngôn ngữ sinh viên dùng (mặc định tiếng Việt), xưng mình/bạn, markdown đơn giản, link chỉ lấy từ tài liệu, không nhắc mã nội bộ | Khớp với phần hiển thị (`chat/parse.ts`) và luật link (review F026). |
| 6 | context | Nhiệm vụ của lượt này | `system_message` của nơi gọi, hoặc `DEFAULT_SYSTEM_MESSAGE` | Mỗi chỗ gọi giữ nguyên quy tắc cũ của mình ở đây, nên hành vi đã kiểm thử không mất. |
| 7 | volatile | Các skill (chỉ vòng agent) | Chỉ mục skill (`build_skills_system_prompt`): mỗi skill một dòng id, tên, lệnh, tool, tóm tắt, «Không dùng khi» | Như Hermes: chỉ mục skill đứng đầu tầng volatile và chỉ có khi model có tool `skill_view`. |
| 8 | volatile | Về sinh viên (chỉ khi đã đặt) | Tên gọi, tự giới thiệu, độ dài câu trả lời, chỉ dẫn thêm từ trang **Cá nhân hóa** (`/settings/personal`, `personalization.prompt_block()`, lưu ở `data/personalization.json`) | Chủ dự án yêu cầu (2026-12-02). Đoạn này tự nói rằng nó không thay đổi phần Giới hạn và an toàn và không thay căn cứ từ tài liệu. Hướng dẫn trả lời lời chào dùng tên gọi (`{you}` trong `config/persona.yaml`). |
| 9 | volatile | Trí nhớ (chỉ khi có) | Bản chụp `USER.md` / `MEMORY.md` (`memory_store.format_for_system_prompt()`), lấy ở lượt đầu của cuộc trò chuyện và giữ nguyên tới hết cuộc đó | Chủ dự án yêu cầu bộ nhớ giống Hermes (2026-12-03, `docs/memory.md`). Tự nói là dữ liệu, không nới Giới hạn và an toàn, không phải nguồn quy chế, và «Về sinh viên» thắng khi khác nhau. Mục khớp mẫu nguy hiểm hiện thành `[BLOCKED …]`. |
| 10 | volatile | Ngày hôm nay | Một dòng, chỉ có ngày (`_timestamp_line`) | Chỉ có ngày, không có giờ, để prompt giữ nguyên cả ngày (như Hermes). |
| 11 | volatile | Ngày (chỉ vòng agent) | Các ngày từ hôm nay tới Chủ nhật tuần sau kèm thứ (`build_environment_hints`) | Như khối môi trường chạy của Hermes: đứng cuối cùng. Model đọc «thứ 6», «thứ 5 tuần sau» ở đây thay vì tự tính. |

Tầng `stable` giống nhau ở mọi lần gọi cho tới khi `SOUL.md`, `persona.yaml` hay một skill đổi. Tầng `context` là quy tắc của nơi gọi, cố định với mỗi loại lời gọi. Tầng `volatile` gom mọi thứ có thể đổi: skill cài thêm, Cá nhân hóa, bộ nhớ (đổi giữa các cuộc trò chuyện) và ngày. Nhờ vậy, nguồn nào có cache prompt thì dùng lại được phần đầu (khoảng 4.000 ký tự). Tin nhắn user của bước quyết định cũng xếp khóa từ phần giữ nguyên cả lượt (`now`, `goal`, `recent`, `summary`, `tasks`, `earlier_reads`) tới phần mỗi bước thêm (`observations`, rồi `remaining_steps` cuối cùng), để bước sau bắt đầu bằng đúng tin nhắn của bước trước (`runtime._main_context`). Đo offline: `scripts/measure_agent_turn_cost.py`.

Hướng dẫn viết prompt của Anthropic (docs.claude.com, mục prompt engineering): giao vai trò rõ, nói cho model biết bối cảnh, chia phần có tiêu đề, nói nên làm gì thay vì chỉ cấm, và nêu định dạng câu trả lời. Ở đây dùng tiêu đề Markdown (`# …`) thay cho thẻ XML, vì prompt còn đi tới Gemini, Groq, OpenRouter và Ollama, không chỉ Claude.

### Bước 2: thứ tự tầng của Hermes (08/12/2026)

Hermes xếp: stable (danh tính, hướng dẫn) → context (`system_message`, file ngữ cảnh) → volatile (chỉ mục skill, bộ nhớ, dòng thời gian, khối môi trường). Bước 1 giữ thứ tự cũ để không đổi prompt đã đo ở 5g. Bước 2 đổi hai chỗ:

- «Về sinh viên» và «Trí nhớ» chuyển từ trước «Nhiệm vụ của lượt này» xuống tầng `volatile`, sau nó, ngay trước dòng ngày. Đổi cho mọi model viết chữ (trả lời quy chế, user skill, dự án, lời chào, câu trả lời của vòng agent).
- Với vòng agent, chỉ mục skill và mục «Ngày» ra khỏi system message, thành `# Các skill` (đầu tầng `volatile`) và `# Ngày` (cuối cùng). `build_system_prompt(…, valid_tool_names=…)` chỉ thêm chúng khi có danh sách tool, như `_skills_prompt` của Hermes chỉ có khi agent có tool skill. Chữ của từng phần không đổi; golden `agent_system_prompt.txt` chỉ khác thứ tự và cấp tiêu đề (`## Các skill`, `## Ngày` thành `# …`).

Kết quả đo (`evals/agent/runs/main_path_20261208_hermes_tiers.log`; script hỏng lúc dọn thư mục tạm nên không có tệp JSON, đã sửa): xem dòng ngày 08/12/2026 (bước 2) trong [bk_agent_progress.md](bk_agent_progress.md).

## Danh tính riêng (`data/SOUL.md`)

Chủ dự án yêu cầu ngày 03/12/2026, theo `SOUL.md` của Hermes Agent (`agent/system_prompt.py::_identity_parts`: có `SOUL.md` thì dùng nó, không có thì dùng `DEFAULT_AGENT_IDENTITY`). Tên tệp đổi từ `data/soul.md` thành `data/SOUL.md` ngày 08/12/2026. Windows không phân biệt hoa thường, nên tệp cũ vẫn được đọc.

- Tệp `data/SOUL.md` nằm trên máy, không vào git (`data/*` trong `.gitignore`). Mặc định không có tệp này.
- Tệp có chữ thì nội dung của nó **thay phần thân** mục «# Danh tính». Tiêu đề mục và mọi mục khác giữ nguyên, kể cả «Giới hạn và an toàn». Tệp trống, chỉ có khoảng trắng hoặc không đọc được thì dùng danh tính mặc định từ `config/persona.yaml`.
- Viết chữ thường, không cần tiêu đề. Nếu dòng đầu là `# Danh tính` thì dòng đó bị bỏ để tiêu đề không lặp. BOM được bỏ qua.
- `{name}`, `{task}` hay các cặp ngoặc nhọn khác trong tệp được giữ nguyên chữ, không phải chỗ trống. Dài quá 4.000 ký tự thì phần sau bị cắt (`SOUL_LIMIT`).
- Tệp được đọc lại ở mỗi lần dựng prompt: sửa xong thì có hiệu lực từ lượt chat sau, không cần khởi động lại.
- Hướng dẫn trả lời lời chào vẫn dùng `name` và `role` trong `config/persona.yaml`. Đổi tên agent trong `SOUL.md` thì sửa cả `persona.yaml` để câu chào khớp.
- Tầng `stable` vẫn giống nhau giữa các lần gọi cho tới khi tệp đổi, nên cache prompt vẫn dùng được.

Ví dụ `data/SOUL.md`:

```markdown
Bạn là Cú, trợ lý học tập riêng của Hoàng, sinh viên Khoa học máy tính ở Đại học Bách khoa Hà Nội.
Bạn trả lời một sinh viên duy nhất (chủ của máy này) trong cửa sổ chat của app desktop.
Bạn nói thẳng, ít lời, và nhắc deadline khi thấy liên quan.
```

## Prompt này dùng ở đâu, không dùng ở đâu

Những model **viết chữ cho sinh viên đọc**, và bước quyết định của vòng agent khi bật cờ, nhận prompt này:

| Chỗ gọi | Phần "Nhiệm vụ của lượt này" |
|---|---|
| Trả lời quy chế: `student_qa/service.py::_ask_model` | `ANSWER_RULES`: mọi quy tắc trả lời quy chế, theo nhóm (căn cứ, đúng đối tượng, thời hạn, loại nguồn, hiểu câu hỏi, trình bày). Tin nhắn user chỉ còn câu hỏi, ghi chú của app và NGỮ CẢNH (2026-12-15). Đoạn chỉ áp dụng cho một vài khóa hay chương trình được nêu trong ghi chú sau câu hỏi (`student_qa/scope.py`, 2026-12-20). |
| Skill mở rộng: `custom_skills/skills.py::execute_skills` | `USER_SKILL_TASK` (skill là hướng dẫn, không phải quyền; quy định của Trường thì bảo gõ `/hoi`), thêm `script_runs.SCRIPT_RULE` khi skill có script |
| Chat trong dự án: `study_projects/project_advisor.py` | `SYSTEM_PROMPT`: vai người hướng dẫn học tập (không phải danh tính thứ hai), dữ liệu của tin nhắn, mục «Nguồn» và «Cách hướng dẫn» |
| Bộ điều phối DeepAgents (tắt mặc định): `student_qa/orchestrator.py` | `SYSTEM_PROMPT` (tra cứu trước, chỉ dùng bằng chứng của tool); các bước của skill ở `deepagents/prompt.md` |
| Lời chào: `chat/api.py::small_talk_answer` | `persona.small_talk_task(kinds)` |
| Câu trả lời của vòng agent: `agent/answer.py` | `WRITE_TASK` |
| Bước quyết định của vòng agent khi bật `AGENT_MAIN_PATH`: `agent/runtime.py::decide` (`system_prompt.build_decision_prompt()`) | `build_decision_system_message()`: giao thức và danh mục tool; chỉ mục skill và «Ngày» ở tầng `volatile` |
| Script của skill mở rộng: `custom_skills/script_runs.py` | `SCRIPT_ANSWER_TASK` |

Các chỗ sau **không** dùng prompt này, và đây là chủ ý:

- **Model hiểu ý định** (`app/core/tasks/intent_prompt.txt`). Prompt này bị khóa bởi `tests/golden/intent_system_prompt.txt`. CLAUDE.md quy định chỉ được đổi khi chủ dự án duyệt một eval trả phí. Model này cũng chỉ trả JSON, không viết gì cho sinh viên đọc.
- **Bước quyết định của vòng agent khi tắt `AGENT_MAIN_PATH`** (`prompt_builder.LEGACY`) và **bộ chọn skill** (`skill_router`). Cả hai chỉ trả JSON. Khi bật cờ, bước quyết định nhận prompt chung với `build_decision_system_message()` làm system message. Thêm khoảng 1.250 token danh tính vào mỗi lần gọi sẽ làm chậm, dễ chạm hạn mức token/phút của nguồn miễn phí (Groq) và dễ làm hỏng JSON.

Muốn đưa danh tính vào model hiểu ý định thì phải sửa golden và chạy eval định tuyến trả phí: hỏi chủ dự án trước.

## Trả lời nhanh lời chào

**Trước khi sửa**, "Xin chào" đi qua các bước sau:

1. Model hiểu ý định: một lần gọi LLM.
2. Bộ chọn skill: thêm một lần gọi LLM nếu có skill mở rộng đang bật.
3. Tra quy chế: BM25 cộng vector, và có thể cả GraphRAG (khoảng 20 giây). GraphRAG chính là cửa sổ terminal bật lên, đã sửa riêng trong `regulations/graphrag_adapter.py`.
4. Vì không tìm được nguồn, kết quả là lỗi 404 "No matching knowledge found".

**Bây giờ:** `persona.small_talk_kinds` nhận ra lời chào bằng luật, rồi `chat_api.small_talk_answer` gọi **một** lần model trả lời (việc `answer`) với system prompt persona. Câu trả lời được stream như câu trả lời quy chế. Không gọi model hiểu ý định, bộ chọn skill hay tra quy chế.

Đến 02/12/2026, lời chào được trả lời từ mẫu cố định, không gọi model (dưới 1 ms). Ngày 03/12/2026 chủ dự án chọn để model viết câu trả lời và stream nó, chấp nhận phải chờ model (vài giây với Ollama). Model lỗi hoặc trả về rỗng thì lượt dừng với `ModelFailed` như mọi lần gọi model khác; không có mẫu dự phòng.

Phần «Nhiệm vụ của lượt này» (`system_message`) là `persona.small_talk_task(kinds)`: dòng `small_talk.task` cộng các ý hợp loại tin nhắn, lấy từ `config/persona.yaml`. Đây là hướng dẫn cho model, không phải câu trả lời:

| Loại | Ví dụ | Hướng dẫn |
|---|---|---|
| `greeting` | xin chào, chào bạn, hello, helle, hi, hey, alo | `small_talk.greeting` |
| `identity` | bạn là ai, bạn tên gì, giới thiệu bản thân đi | `small_talk.identity` (giới thiệu, kỹ năng lấy từ mục «Kỹ năng của bạn») |
| `capabilities` | bạn làm được gì, bạn có tính năng gì, help | như `identity` |
| `thanks` | cảm ơn bạn nhiều nha, thanks, tks | `small_talk.thanks` |
| `bye` | tạm biệt, bye, hẹn gặp lại | `small_talk.bye` |

Một tin nhắn có nhiều loại thì ghép các ý lại. Ví dụ "chào bạn, bạn là ai" chỉ nhận ý giới thiệu, để model không chào hai lần.

Một tin nhắn **chỉ** được coi là lời chào khi thỏa **tất cả** điều kiện sau:

- dài tối đa 80 ký tự, không bắt đầu bằng `/` và không kèm tệp;
- sau khi bỏ dấu, dấu câu và emoji, toàn bộ tin nhắn chỉ gồm các cụm ở bảng trên cộng với từ đệm (ơi, à, nhé, nha, vậy, thế, ok…);
- không có từ nào khác. Câu nào có thêm chữ thì đi đường cũ. Ví dụ "chào bạn, điều kiện tốt nghiệp là gì?" vẫn đi tra quy chế.

Một số chi tiết:

- "ok", "chốt", "hủy", "tiếp tục" không bao giờ là lời chào, nên bản nháp đang chờ không bị ảnh hưởng. Nếu có bản nháp đang chờ, câu trả lời nhắc lại bản nháp đó (giống `remind_pending`).
- "cháo" khi bỏ dấu trùng với "chào", nên được tách riêng trước khi bỏ dấu.
- Câu trả lời lưu vào lịch sử và phiếu `request_id` như mọi câu trả lời khác: gửi lại cùng `request_id` thì nhận lại đúng câu cũ. `generated_by` là `"persona"`. Chủ đề quy chế đang nói giữ nguyên, để "cảm ơn" xong hỏi "còn K67 thì sao?" vẫn nối đúng.
- Chat trong dự án không dùng đường tắt này, vì nhánh dự án trả lời trước.

**Thêm một cách chào:** thêm vào `_PHRASES` trong `app/core/persona/identity.py` (khớp trên chữ đã bỏ dấu, kiểu `rule_text`), rồi thêm một dòng vào `test_small_talk_is_recognised`. Nếu là câu dễ nhầm thì thêm vào `test_anything_else_is_not_small_talk`.

## Chi phí

- **Lời chào:** một lần gọi model trả lời, với system prompt persona (khoảng 1.250 token) và tối đa 800 token đầu ra.
- **Mỗi câu trả lời quy chế, skill mở rộng hay chat dự án:** thêm khoảng 1.250 token đầu vào (đo bằng o200k; prompt khoảng 4.100 ký tự). Với nguồn miễn phí, việc này chỉ ảnh hưởng tới hạn mức token/phút.
- **Chưa chạy eval trả phí** (`scripts/eval_regulations.py --with-model`) để đo xem prompt mới có làm đổi chất lượng câu trả lời quy chế không, kể cả sau lần tối ưu 2026-12-15 (mục dưới). Muốn đo thì chủ dự án duyệt chạy eval đó.

## Tối ưu prompt (2026-12-15)

Giữ nguyên ý của mọi quy tắc (mỗi quy tắc sinh ra từ một ca eval lỗi); chỉ gom nhóm, bỏ chỗ lặp với phần chung và sửa mâu thuẫn:

- Trả lời quy chế: quy tắc chuyển từ tin nhắn user sang system (`ANSWER_RULES`), để tách quy tắc khỏi dữ liệu và để phần cố định được cache. Bỏ "Bạn là chatbot tư vấn sinh viên" (danh tính thứ hai), "chỉ trả lời bằng tiếng Việt" (trái «Cách trả lời»), và hai câu đã có trong phần chung (không nhắc mã nội bộ, dạng link). Ngày hôm nay lấy từ dòng ngày cuối system prompt. Đo bằng `scripts/eval_regulations.py --with-model` trên 82 câu `evals/regulations/real.jsonl` (BM25, không `--graph`; bản cũ chạy bằng `_generate` của HEAD), báo cáo `evals/regulations/real82_prompt_ab_{old,new,new2}_20261215.json`. Lần đầu (`new`) kém bản cũ ở hai ca: ng_control_02 kết thúc bằng lời mời "Bạn muốn mình tra…?" nên bị tính là hỏi lại thừa (0 → 0,25), u004 từ chối bằng chữ "Chưa có căn cứ" mà bộ chấm không nhận. Thêm hai câu (mở đầu bằng "Chưa có thông tin về …" khi thiếu căn cứ, không kết thúc bằng câu hỏi lại hay lời mời tra thêm) rồi đo lại (`new2`):

| | Cũ | Mới (`new2`) |
|---|---|---|
| Recall nguồn @k | 0,7322 | 0,7322 |
| Hỏi lại đúng | 9/9 | 9/9 |
| Hỏi lại thừa | 0 | 0 |
| Từ chối câu không trả lời được | 0,6667 | 1,0 |
| Ý còn thiếu / con số còn thiếu | 11 / 24 | 11 / 22 |
| Ca cần xem tay | 25 | 20 |
| Token đầu ra / thời gian model | 32.437 / 393 s | 37.723 / 487 s |

Câu bị cờ "ngoài ngữ cảnh" tăng 43 → 49; đã xem từng câu tăng thêm: là số Điều/khoản (prompt mới yêu cầu nêu) hoặc con số có trong kho nhưng viết khác ("05" và "5"), không thấy con số bịa. Câu trả lời dài hơn khoảng 16 %.

Kiểm kê cuối (mọi hằng prompt trong `app/`, `skills/`, mọi tệp `prompts/`, `intent_prompt.txt`, `deepagents/prompt.md`, prompt MCP `hoi.yaml`, `PROMPT_INTRO` của bộ nhớ, lời nhắc sửa của trích xuất JSON): những chỗ chưa nêu ở trên đã gọn và không mâu thuẫn, giữ nguyên. Hai lỗi tìm thấy:
- `settings.yaml` trỏ `drift_search.reduce_prompt` tới `prompts/drift_search_reduce_prompt.txt`, tệp không có; GraphRAG khi đó lặng lẽ dùng prompt mặc định tiếng Anh. Sửa thành `prompts/drift_reduce_prompt.txt`. Xóa `prompts/question_gen_system_prompt.txt` (mặc định của `graphrag init`, không gì dùng). `tests/graphrag/test_prompt_files.py` giữ `settings.yaml` (và `repair_index.py`) khớp với `prompts/`.
- Probe đường chính (`scripts/probe_agent_workflow.py`, cờ bật) trượt vì chính probe: nó đặt đồng hồ giả 2099 cho `task_agent.now_local` nhưng prompt quyết định lấy mục «Ngày» từ đồng hồ thật, nên model tìm giờ cho ngày thật và mọi lần tìm đều rỗng. Probe nay đặt cùng ngày cho `system_prompt.build_decision_prompt`; với `PROTOCOL` mới đạt 3/3 (`find_free_slots` → `draft_calendar`, nháp 2099-10-24 19:00).

Còn lại, chưa đổi: «Không dùng khi» của `personal-calendar` ghi "tìm giờ trống rồi xếp lịch → Tác vụ sinh viên (agent_run)", đúng cho model ý định nhưng trên đường chính tool tìm giờ và lập bảng thuộc chính skill Lịch. Dòng này nằm trong golden ý định nên đổi phải qua eval ý định trả phí; probe đã đạt nên chưa làm.
- `PROTOCOL` của vòng agent chia mục: dữ liệu của lượt, cách chọn bước, trường hợp có quy tắc riêng, các trường của JSON (`step`, `note`, `last`, `plan`), lịch. Chữ của từng quy tắc giữ nguyên.
- `WRITE_TASK`, `REVIEW_TASK`, chat dự án, bộ chọn skill (`ROUTER_PROMPT`), skill mở rộng và DeepAgents (`prompt.md` viết lại bằng tiếng Việt) thành danh sách có mô tả dữ liệu đầu vào; bỏ "chỉ tiếng Việt" ở các prompt viết chữ.
- Đọc ảnh (`document_reader/ocr.py::READ_PROMPT`): trước chỉ nói "ảnh lịch" dù mọi ảnh gửi kèm đều qua đây; nay chép mọi loại ảnh, bảng thành bảng Markdown.
- Prompt truy vấn GraphRAG `prompts/local_search_system_prompt.txt` (phương thức duy nhất app gọi): đã viết lại (bằng chứng bổ sung cho model trả lời, chép nguyên con số và đối tượng áp dụng) nhưng **giữ bản cũ** sau đo. `scripts/eval_graph_questions.py --with-model`, 16 câu `graph_questions.jsonl`, index `output/` (báo cáo `evals/regulations/graph16_prompt_ab_{old,new}_20261215.json`): cũ 16/16 câu, 51/53 ý; mới 15/16, 47/53. Câu mới hụt (g01) là hết giờ, chạy lại đạt 3/3; nhưng g02 hụt 2 ý (hoãn thi cuối kỳ, cấp bản sao văn bằng) cả hai lần, nên mới ≈ 50/53 vẫn kém cũ. Lần chạy đầu cả hai bản 0/16 vì model embedding `haiphu95pdp/text-embedding-3-large` bị gỡ khỏi xah.io; chủ dự án đổi về `mainnewnol/text-embedding-3-large` trong `settings.yaml`. `SUMMARY_TASK`: hướng dẫn cập nhật bản tóm tắt cũ chuyển ra sau quy tắc chính.
- `intent_prompt.txt` và `LEGACY` chia mục (dữ liệu, hiểu tin nhắn, advisory hay clarify, skill, action, lịch, bản nháp, dữ kiện học vụ, JSON), giữ ý mọi câu. Thay sau khi chủ dự án duyệt đo trả phí: ý định 22/22 như bản cũ, 94/112 so với 93/112 trên các ca `skill_choice.jsonl` tới model ý định; probe `LEGACY` (cờ tắt) 2/2 như bản cũ. Quy trình cho lần sau: `evals/prompt_candidates/README.md`.
- Prompt GraphRAG khác (chủ dự án chọn sửa cả, 2026-12-15): `global`/`drift`/`basic` viết lại bằng tiếng Việt với quy tắc bám dữ liệu (bỏ "incorporating any relevant general knowledge" ở hai prompt drift), giữ định dạng JSON mà GraphRAG đọc; app chỉ gọi `--method local` nên ba prompt này chỉ chạy khi gọi `graphrag query` tay, chưa đo. Prompt trích xuất: `extract_graph.txt` (bản ghi) và `extract_graph_json.txt` (JSON, `repair_index.py`) dùng chung các mục và phần hợp của hai bên (tên chuẩn đơn vị, cách đọc dòng `> Áp dụng:`, ghi chú biên tập, bảng); `summarize_descriptions`, `hust_community_report` chia mục; `extract_claims` (đang tắt) viết lại cho dữ kiện quy định HUST; xóa `community_report_graph/text.txt` (bản mặc định của `graphrag init`, không dùng). Mã phiên bản ở dòng đầu (`EXTRACTION_RECORDS_V3`, `JSON_GRAPH_HUST_V1`, `COMMUNITY_REPORT_HUST_V1`) giữ nguyên vì code chọn wrapper theo nó. **Hệ quả:** chữ prompt đổi nên cache trích xuất không còn khớp; lần `repair_index.py --execute` sau sẽ trích lại mọi đoạn (tốn phí, `docs/index_repair.md`). Index đang chạy không đổi cho tới lần đó.
- `persona.yaml`: gom ý trùng, nói rõ lệnh duy nhất là `/hoi`, phần giới thiệu dưới khoảng 150 chữ.
- Probe `probe_agent_workflow.py` trên đường chính (cờ bật) không đạt với cả `PROTOCOL` cũ (0/3) lẫn mới (1/3): model gọi tìm giờ trống trước khi đọc lịch rồi hỏi lại. Lỗi có từ trước lần tối ưu này, chưa sửa.

## Chưa làm

- Tên agent là "BK-Copilot" (chủ dự án chốt ngày 30/11/2026), trùng với tên trên giao diện. Giao diện ghi tên trong `web/src`, không đọc từ `config/persona.yaml`: đổi tên thì sửa cả hai chỗ.
- `intent_prompt.txt`, `agent_runtime.decide` và `skill_router` có câu danh tính riêng, ngắn ("Bạn là bộ hiểu ý định … của BK-Copilot"), không dùng prompt chung (xem lý do ở trên).
