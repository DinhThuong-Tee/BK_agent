# Guardrails

Luật kiểm tra điều đi vào và đi ra khỏi một lượt chat (`app/core/guardrails.py`). Không gọi model, không tốn phí; lỗi khi
quét thì chữ giữ nguyên, không làm hỏng lượt. Ý tưởng lấy từ Hermes Agent (`tools/threat_patterns.py`) và OpenClaw (nội
dung không tin cậy không được thành chỉ dẫn). Tắt hẳn bằng `GUARDRAILS=false` trong `.env`.

| Chỗ kiểm | Hàm | Chặn gì | Làm gì |
|---|---|---|---|
| Tin nhắn của sinh viên | `request` (`chat_api.guarded_request`) | xin cách làm vũ khí, ma túy, mã độc, chất độc, chiếm tài khoản | từ chối trước mọi route và mọi lần gọi model |
| Tin nhắn có dấu hiệu tự hại | `request` | «không muốn sống nữa»… | trả lời hỗ trợ (115, người thân, tư vấn của Trường), không phải lời từ chối |
| Kết quả tool đọc | `untrusted` (`agent/tools.execute_read`) | dòng ra lệnh cho model (mẫu của `memory/threats.py`) | thay dòng đó bằng dòng đánh dấu; ký tự ẩn chỉ bị bỏ |
| Tệp đính kèm, trích đoạn tài liệu dự án | `untrusted` (`TaskAgent._handle`, `chat_api.chat`, `project_advisor.answer`) | như kết quả tool đọc | như trên; tệp đã lưu không đổi |
| Câu trả lời | `answer` (`chat_api.screened`, `chat_store.record_exchange`) | khóa API, token, khóa riêng; lặp lại system prompt; hướng dẫn gây hại theo bước | che, hoặc thay cả câu trả lời |
| Chữ đang stream | `partial` | như câu trả lời | như trên, không ghi sự kiện |

- Luật so trên chữ đã gập dấu, nên phải loại các từ trùng nhau: «từ từ»/«tự tử», «bơm»/«bom», «sung»/«súng»
  (`_LOOKALIKES`, `_PUMP`, `_UNSURE`). Viết báo cáo, phòng chống hay là nạn nhân thì không bị chặn (`_ABOUT`,
  `_PREVENTION`). Thêm từ mới thì thêm cả ca bình thường vào `tests/chat/test_guardrails.py`.
- `PROMPT_MARKERS` phải có trong `prompt_builder.py` (test kiểm). Đổi tiêu đề prompt thì đổi cả ở đây.
- Mỗi lần chặn ghi loại, không bao giờ ghi nội dung; 50 lần gần nhất ở trong RAM, hiện ở Cá nhân hóa → Bộ nhớ.

**Giới hạn:** đây là luật theo mẫu, không hiểu nghĩa; cách nói vòng vẫn lọt và còn dựa vào «Giới hạn và an toàn» của prompt
cùng bộ lọc của nhà cung cấp model. User skill: tên và mô tả qua `custom_skills/screening.py` (luôn bật, không theo `GUARDRAILS`; [local_skills.md](local_skills.md)), còn `SKILL.md` và tài liệu qua `guardrails.untrusted` trước khi vào prompt. Việc ghi ra ngoài vẫn an toàn
vì luôn cần sinh viên duyệt; trong lượt có tệp đính kèm, điều agent muốn ghi nhớ cũng chờ duyệt.
