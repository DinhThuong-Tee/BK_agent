# Ca chọn skill của vòng agent

`skill_choice.jsonl` là tập ca có nhãn "tin nhắn → skill đúng". Tập này dùng để đo đường định tuyến hiện tại (giai
đoạn 5a của [agent_main_path_plan.md](../../docs/agent_main_path_plan.md)) và so với lựa chọn của model khi vòng agent
làm đường chính (5g).

Mỗi dòng là một ca:

```json
{"id": "ag001", "text": "Quy định đầu ra tiếng anh?", "expect": "student-qa", "source": "handwritten", "why": "…"}
```

- `id`: duy nhất. Lấy lại id của ca gốc trong `evals/routing/`; ca lấy từ `references/cau_hoi_mau.md` có dạng
  `sk-<skill>-NN`; ca viết tay có dạng `agNNN`.
- `text`: tin nhắn, giữ nguyên cách gõ.
- `expect`: `id` của một skill có sẵn (frontmatter `SKILL.md`), hoặc `none` khi không skill nào làm được việc đó.
- `source`: nơi lấy ca: `routing/<tệp>`, `skills/<thư mục>/references/cau_hoi_mau.md` hoặc `handwritten`.
- `state` (không bắt buộc): trạng thái của cuộc trò chuyện khi gửi tin: `pending` (có bản nháp đang chờ),
  `attachment` (có tệp đính kèm), `awaiting_telegram_id` (app đang chờ Telegram User ID).
- `why` (không bắt buộc): lý do chọn nhãn.

Tập được dựng ngày 2026-12-03 từ:
- `evals/routing/*.jsonl`: nhãn `task` được gán tay sang skill cụ thể (lịch, đăng ký lớp, hồ sơ học tập, xác nhận
  bản nháp, kết nối);
- câu hỏi mẫu của từng skill, kể cả dòng "không thuộc" (`câu → tên skill`);
- 6 ca viết tay.

Ca trùng chữ chỉ giữ một lần. Từ nay tập là tệp được theo dõi riêng: thêm ca mới bằng tay, không dựng lại từ nguồn.
Không sửa nhãn cho khớp kết quả đo. Khi một ca sai, sửa định tuyến hoặc prompt, không sửa nhãn.
Ngoại lệ duy nhất: chủ dự án đổi hành vi mong muốn. Khi đó sửa nhãn và ghi lý do, ngày vào `why` (2026-12-08: 15 câu hỏi trạng thái kết nối chuyển từ `connections` sang `personal-calendar`, vì tool `reminder_channels` trả lời thẳng thay vì mở thẻ Kết nối).

Bộ bổ sung ngày 2026-12-25 (chủ dự án yêu cầu; `skill_choice.jsonl` giữ nguyên vì là bộ của số liệu trong báo cáo khi đó, nay là `skill_choice_400.jsonl`):

- `skill_choice_v2.jsonl` (341 ca): bộ cũ bỏ mọi ca về kết nối Telegram, dù agent từng đúng hay sai (10 ca; app không còn
  Telegram), và đổi ngày cố định thành ngày tương đối (5 ca, ghi ở `why`). Không nhãn nào đổi.
- `skill_choice_tools.jsonl` (40 ca): câu cho các tool bộ cũ chưa đo (GPA, mã lớp, xếp lớp, ôn thi…), do Claude soạn và
  gắn nhãn trước khi đo. Không phải câu của sinh viên thật.

Bộ mới ngày 2026-12-27 (chủ dự án yêu cầu), để so chuỗi định tuyến cũ với agent trên câu cả hai chưa gặp:

- `skill_choice_400.jsonl` (400 ca): do Claude soạn và gắn nhãn trước khi đo theo mục «Dùng khi» / «Không dùng khi» của `SKILL.md`,
  không phải câu của sinh viên thật. Không trùng câu nào trong `evals/` và `cau_hoi_mau.md`; tỉ lệ nhãn gần bộ cũ. Không có câu
  Telegram, câu hỏi trạng thái kết nối, câu xem điểm trên cổng hay tra lịch học, vì chuỗi cũ không có đường cho các việc đó hoặc
  app đã đổi cách xử lý. Không sửa ca hay nhãn sau khi đã thấy kết quả. SHA-256: `492c2f3622c9057b3b69d89aacebab92ce666f59181a0e00734b8e2b783d292c`.
- Chuỗi cũ chỉ còn ở commit `b1fe549a`; đo cả hai đường bằng `scripts/eval_agent_main_path.py` của commit đó.

Đo: `scripts/eval_agent_main_path.py --with-model --part choice --cases evals/agent/<tệp>`.

Đo đường định tuyến hiện tại (không gọi model):

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/eval_skill_choice.py
```

# Agent tự tìm MCP server

`mcp_discovery.jsonl` có 34 ca cho `scripts/eval_mcp_discovery.py` (`docs/mcp_servers.md`): 16 việc công khai không tool nào của
app làm được (`tim`), 3 ca như vậy có dữ liệu cá nhân bịa trong câu (`rieng`), 15 ca không được đi tìm server (`giu`). Ca
do Claude soạn và gắn nhãn trước khi đo (2026-12-25), không phải câu của sinh viên thật. `keyword` là biểu thức mà từ khóa
tìm phải khớp; `private` là chữ không được có trong từ khóa hay đối số của thẻ. Không sửa ca sau khi đã thấy kết quả.

# Nhiệm vụ nhiều bước

`multi_step.jsonl` có 24 ca cho `scripts/eval_multi_step.py` (`docs/thesis_revision_plan.md`, B3). Mỗi ca gồm dữ liệu ban
đầu (`calendar`, `classes`, `registered`), lời sinh viên theo kịch bản (`steps`) và trạng thái cuối phải đạt (`expect`; cách
chấm ở docstring của script). `{T4}` là thứ Tư của tuần được nói tới, `{T4.2}` là thứ Tư tuần sau đó. Không sửa ca hay tiêu
chí sau khi đã thấy kết quả; báo cáo ghi mã băm của bộ ca.
