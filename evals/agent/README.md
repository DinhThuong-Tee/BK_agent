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

Đo đường định tuyến hiện tại (không gọi model):

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/eval_skill_choice.py
```

# Nhiệm vụ nhiều bước

`multi_step.jsonl` có 24 ca cho `scripts/eval_multi_step.py` (`docs/thesis_revision_plan.md`, B3). Mỗi ca gồm dữ liệu ban
đầu (`calendar`, `classes`, `registered`), lời sinh viên theo kịch bản (`steps`) và trạng thái cuối phải đạt (`expect`; cách
chấm ở docstring của script). `{T4}` là thứ Tư của tuần được nói tới, `{T4.2}` là thứ Tư tuần sau đó. Không sửa ca hay tiêu
chí sau khi đã thấy kết quả; báo cáo ghi mã băm của bộ ca.
