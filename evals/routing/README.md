# Case định tuyến từ khóa

Mỗi dòng của một file `*.jsonl` là một case:

```json
{"id": "v2-001", "text": "…", "expect": "form:", "why": "…"}
```

- `id`: mã duy nhất trên mọi file, kiểm tra bởi `tests/routing/test_routing_keywords.py`.
- `text`: tin nhắn của sinh viên, giữ nguyên cách gõ (có dấu hoặc không, viết tắt).
- `expect`: một trong `advisory`, `task`, `projects`, `skills`, `connections`, `wayfinding` (nhờ chỉ đường, skill Chỉ đường), `timetable` (lịch học đã lưu theo ngày/tuần hoặc xuất `.ics`, skill Tra cứu thời khóa biểu), `form:<id mẫu>`, hoặc `form:`.
  - Danh sách id mẫu nằm trong `config/student_request_templates.yaml`.
  - `form:` là yêu cầu soạn đơn/email không khớp mẫu nào; thẻ sẽ hiện danh sách để chọn.
- `why`: tuỳ chọn, ghi lý do chọn nhãn.

Các file:

| File | Vai trò | Test có bắt buộc định tuyến đúng không |
|---|---|---|
| `keyword_cases.jsonl` | Case hồi quy, gồm cả nhóm `fm*` của mẫu đơn/email | Có |
| `keyword_holdout.jsonl`, `keyword_holdout2.jsonl` | Từng là holdout; nay là case hồi quy | Có |
| `timetable_holdout.jsonl` | Từng là holdout (agent chỉ thấy định nghĩa nhãn viết, 2026-12-09; lần đo đầu 42/48, không ca nào bị nhận nhầm, sót 5 câu lịch học và 1 câu chỉ đường); nay là case hồi quy | Có |
| `holdout_v2.jsonl` | Holdout do người viết tay. Mã bắt đầu bằng `v2-`. Được phép để rỗng | Không: chỉ kiểm tra mã và các trường |

Đo một tập (không gọi model; mã thoát 1 nghĩa là có case sai):

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/eval_routing_keywords.py --cases evals/routing/holdout_v2.jsonl
```

Không sửa nhãn trong `holdout_v2.jsonl` để số liệu đẹp hơn. Khi một case sai, sửa luật định tuyến rồi thêm câu đó vào `keyword_cases.jsonl`.
