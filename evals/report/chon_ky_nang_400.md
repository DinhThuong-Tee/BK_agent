# Chọn kỹ năng: chuỗi định tuyến cũ và agent trên 400 câu mới

- **Bộ câu:** `evals/agent/skill_choice_400.jsonl` (SHA-256 `492c2f3622c9057b3b69d89aacebab92ce666f59181a0e00734b8e2b783d292c`), Claude soạn và gắn nhãn, chốt trước khi đo; không phải câu của sinh viên thật.
- **Mã nguồn:** commit `b1fe549a`, phiên bản cuối còn đủ hai đường; `scripts/eval_agent_main_path.py --part choice`. Model `deepseek-v4.1-flash` cho cả hai.
- **Điều kiện:** dữ liệu tạm, trí nhớ cá nhân để trống, không skill mở rộng, không có thời khóa biểu của kỳ. Mỗi câu chạy một lần, lượt dừng ở quyết định đầu tiên.
- **Dữ liệu từng câu:** `evals/agent/runs/chon_ky_nang_400.json`. Đo ngày 2026-12-27, 0 lỗi.

| | Chuỗi cũ | Agent |
|---|---|---|
| Đúng | 331/400 (82,8%) | 392/400 (98,0%) |
| CI 95% (bootstrap) | 79,0–86,3% | 96,5–99,3% |
| Chỉ bên này đúng | 5 | 66 |
| Lần gọi model | 186 | 406 |

McNemar chính xác: p = 1,2 × 10⁻¹⁴.

| Kỹ năng | Số câu | Chuỗi cũ đúng | Agent đúng |
|---|---|---|---|
| Hỏi đáp quy chế | 150 | 150 | 150 |
| Lịch cá nhân | 62 | 42 | 59 |
| Soạn đơn và email | 62 | 47 | 62 |
| Dự án học tập | 30 | 15 | 29 |
| Quản lý skill | 24 | 20 | 24 |
| Đăng ký lớp | 18 | 18 | 17 |
| Chỉ đường | 16 | 11 | 16 |
| Hồ sơ học tập | 16 | 13 | 13 |
| Kết nối dịch vụ | 8 | 8 | 8 |
| Xác nhận, hủy bản nháp | 8 | 7 | 8 |
| Ngoài phạm vi | 6 | 0 | 6 |

## Chuỗi cũ sai ở đâu

- Luật từ khóa quyết định 223 câu, đúng 208 (93,3%); mô hình ý định quyết định 177 câu, đúng 123 (69,5%).
- Mô hình ý định không có action cho dự án, đơn/email, quản lý skill và chỉ đường: câu nào luật từ khóa bỏ sót thì thành hỏi lại hoặc câu hỏi quy chế.
- 39 câu trả về «hỏi lại» (`clarify`) và được chấm sai. 13 câu trong đó là sửa, xóa hay thêm lịch, nơi hỏi lại có thể là hợp lý vì lịch đang trống.

## Kết quả có phụ thuộc cách chấm không

| Cách chấm | Chuỗi cũ | Agent | p |
|---|---|---|---|
| Như trên | 82,8% | 98,0% | 1,2 × 10⁻¹⁴ |
| Bỏ 6 câu ngoài phạm vi | 84,0% | 98,0% | 4,9 × 10⁻¹³ |
| Hỏi lại ở câu lịch là đúng | 86,0% | 98,3% | 1,4 × 10⁻¹⁰ |
| Mọi lần hỏi lại là đúng | 92,5% | 98,3% | 0,0002 |
| Mọi lần hỏi lại là đúng, bỏ 6 câu ngoài phạm vi | 93,7% | 98,2% | 0,002 |

## Giới hạn

- Câu do một mô hình ngôn ngữ soạn theo phần phạm vi của `SKILL.md`; agent cũng đọc phần này, nên bộ câu có thể dễ với agent hơn câu của sinh viên thật.
- 249/349 câu của bộ cũ là ca hồi quy mà luật từ khóa bắt buộc phải đúng, nên số của chuỗi cũ trên bộ đó (90,6% trên 339 câu) có lợi cho nó. Hai bộ không gộp chung.
