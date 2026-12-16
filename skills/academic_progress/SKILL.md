---
id: academic-progress
name: Tiến độ học tập
description: |
  Đọc GPA, CPA, tín chỉ tích lũy, điểm rèn luyện và cảnh báo từng kỳ trên cổng QLĐT, điểm từng môn gồm cả các lần học lại và chương trình đào tạo trên ctt-sis, trong cửa sổ Chrome bạn đã đăng nhập; chưa đọc được cổng thì tính CPA từ các môn đã lưu trong hồ sơ học tập theo quy chế hiện hành, có trích dẫn. Chỉ lưu điểm vào hồ sơ khi bạn yêu cầu và «chốt».
  Dùng khi:
  - xem GPA, CPA, tín chỉ tích lũy, cảnh báo học tập của chính sinh viên trên cổng QLĐT, hoặc tính từ dữ kiện đã lưu
  - xem điểm từng môn (điểm quá trình, điểm thi, điểm chữ, các lần học lại) trên ctt-sis, hoặc lưu điểm đó vào hồ sơ
  - xem chương trình đào tạo của chính sinh viên trên ctt-sis: môn theo loại học phần, tín chỉ từng nhóm, môn chưa đạt
  Không dùng khi:
  - hỏi quy định hay một con số do sinh viên tự đưa (“CPA 3,2 là loại gì”) → Hỏi đáp sinh viên
  - lưu điểm → Hồ sơ học tập cá nhân
---

# Tiến độ học tập

Đọc GPA, CPA, tín chỉ tích lũy, điểm rèn luyện và cảnh báo từng kỳ trên cổng QLĐT, điểm từng môn gồm cả các lần học lại và chương trình đào tạo trên ctt-sis, trong cửa sổ Chrome bạn đã đăng nhập; chưa đọc được cổng thì tính CPA từ các môn đã lưu trong hồ sơ học tập theo quy chế hiện hành, có trích dẫn. Chỉ lưu điểm vào hồ sơ khi bạn yêu cầu và «chốt».

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill: dòng đầu là câu tóm tắt, rồi tới «Dùng khi» và «Không dùng khi». Skill này chạy bằng tool của vòng agent, mô hình hiểu ý định không chọn nó, nên đoạn này chưa vào prompt hiểu ý định.
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Chạy bằng tool của vòng agent (`AGENT_MAIN_PATH`), không qua mô hình hiểu ý định.
2. Tiến độ (`mcp__academic_progress__get_gpa`): đọc bảng điểm cá nhân tổng hợp trên QLĐT trong cửa sổ của app và trả tóm tắt tiến độ từng kỳ.
3. Điểm từng môn (`mcp__academic_progress__get_marks`): đọc trang «Điểm học phần» trên ctt-sis (`StudentCourseMarks.aspx`, tab riêng, đăng nhập riêng)
   và hiện mỗi lần học một dòng: học kỳ, mã, tên, tín chỉ, lớp, điểm quá trình, điểm thi, điểm chữ; môn học lại ghi
   «lần k/n» và lần điểm cao nhất. Dòng không đúng dạng (học kỳ 5 chữ số, mã học phần) được đếm, không đoán. Chỉ đọc.
4. Lưu điểm vào hồ sơ (tool `draft_save_marks`, `portal_marks.save_intent`): chỉ khi sinh viên yêu cầu, dùng lần đọc
   của `mcp__academic_progress__get_marks` trong 30 phút gần nhất, mỗi môn lấy lần có điểm chữ cao nhất
   (cùng điểm thì lần sau), lập bản nháp `index_document` của hồ sơ học tập (tên, tín chỉ, điểm chữ). Chỉ ghi sau khi
   sinh viên «chốt»; điểm khác điểm đã lưu thì cần «chốt thay thế». Môn chưa có điểm chữ A+–F (đang học, «R»…)
   không được lưu.
5. Chương trình đào tạo (`mcp__academic_progress__get_program`): đọc trang «Chương trình đào tạo» trên ctt-sis (`StudentProgram.aspx`, tab
   riêng, cùng đăng nhập với trang điểm) và hiện bảng từng loại học phần (số môn, số môn đã đạt, tín chỉ và tín chỉ đạt
   đúng như trang ghi), rồi các môn bắt buộc chưa có điểm đạt (D trở lên) xếp theo kỳ học. Không đọc được ô «Bắt buộc»
   thì không gọi môn nào là bắt buộc mà liệt kê mọi môn chưa đạt và nói rõ; nhóm có ít dòng hơn số trang ghi thì báo.
   Môn học bằng mã khác («Mã HP học») được nêu. Chỉ đọc, không lưu gì.

## Action và tool

- Tool chỉ đọc chỉ có ở MCP (vòng agent gọi qua `mcp/client`): `mcp__academic_progress__get_gpa`, `get_marks`, `get_program`
- Tool lập nháp của vòng agent: `draft_save_marks` (bản nháp `index_document` của hồ sơ học tập, qua «chốt» của
  TaskAgent; cần `get_marks` trước)
- Tool chỉ đọc của vòng agent: `mcp__academic_progress__estimate_progress`, chỉ tính từ điểm đã lưu, không mở cổng QLĐT; chỉ có khi bật `AGENT_MAIN_PATH` (docs/agent_main_path_plan.md)
- Dùng code của skill: `study-profile`, `academic-registration`

## Tool MCP

Code đọc dùng lại được của skill này là tool MCP của server `academic_progress` (`mcp_servers/academic_progress/`, `http://127.0.0.1:8000/mcp/academic_progress`). Agent cần việc nào thì gọi tool đó, không chạy thẳng script:

- `mcp__academic_progress__estimate_progress`: Tính CPA, tín chỉ đã tính và tín chỉ tích lũy từ điểm sinh viên đã lưu trong hồ sơ (không phải số liệu chính thức của Trường; không mở cổng QLĐT).
- `mcp__academic_progress__get_gpa`: Lấy bảng điểm tổng hợp từng học kỳ của chính sinh viên trên cổng QLĐT (GPA, CPA, tín chỉ, mức cảnh báo).
- `mcp__academic_progress__get_marks`: Lấy điểm từng môn của chính sinh viên trên ctt-sis (điểm quá trình, điểm thi, điểm chữ, cả các lần học lại).
- `mcp__academic_progress__get_program`: Lấy chương trình đào tạo của chính sinh viên trên ctt-sis: môn theo loại học phần, học kỳ khuyến nghị, tín chỉ, điểm chữ khi đã học, tín chỉ từng nhóm.

## Code (`app/skill_runtime/academic_progress/`)

Server MCP mới `mcp_servers` (`http://127.0.0.1:8001/mcp`, `docs/mcp_server_plan.md` bước 4c) có cùng bốn tool này:
`mcp__mcp_servers__estimate_progress` (chạy trong tiến trình server, đọc hồ sơ trên máy), `mcp__mcp_servers__get_gpa`,
`mcp__mcp_servers__get_marks`, `mcp__mcp_servers__get_program` (chuyển về app, đọc cổng trong cửa sổ Chrome của app, cần
app đang chạy). Vòng agent của app vẫn gọi tên cũ cho tới bước 4h. Phần tính CPA từ điểm đã lưu nằm ở
`mcp_servers/services/academic_progress/progress.py`; `portal_summary.py` giữ phần đọc bảng điểm tổng hợp trên QLĐT.

Việc của từng tệp ghi ở docstring đầu tệp.

- `agent_tools.py`
- `portal.py`
- `portal_marks.py`
- `portal_program.py`
- `portal_summary.py`
- `skill.py`
