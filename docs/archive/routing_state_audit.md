# BK-Copilot: khảo sát định tuyến và trạng thái trước khi sửa

Ảnh chụp này mô tả mã tại thời điểm bắt đầu bước cải thiện; đây không phải đặc tả hành vi sau khi sửa. Baseline: `python -m pytest -q` đạt 310 passed, 73 subtests passed. Tác vụ trước để lại các thay đổi lịch chưa commit và chúng được giữ lại.

## Thứ tự định tuyến hiện tại

| Thứ tự | Điều kiện và nhánh | Khi cùng khớp |
|---|---|---|
| 1 | `project_id`: bind phiên và trả lời bằng project advisor | Chạy trước `/skill`, tác vụ và RAG chung. |
| 2 | Phiên đã thuộc dự án nhưng không gửi `project_id` | Trả HTTP 409, không đi tiếp. |
| 3 | Câu bắt đầu `/skill` | Chạy skill thủ công trước manager, biểu mẫu và TaskAgent. |
| 4 | `builtin_skills.management_skill` khớp | Mở manager trước biểu mẫu và TaskAgent, kể cả khi có nháp. |
| 5 | `student_requests.requested_template` khớp | Trả biểu mẫu trước TaskAgent, kể cả khi có nháp. |
| 6 | `TaskAgent.handle`: kiểm tra phiên, receipt, hiểu intent và thực hiện tác vụ hoặc trả `None` cho advisory | Trong TaskAgent, các lệnh chính xác ở `task_intents.extract` được xét trước model. |
| 7 | `select_skills` chọn skill tự động | Chỉ chạy nếu TaskAgent trả `None`. |
| 8 | Orchestrator quy định tùy cấu hình, rồi service RAG | `QuestionRouter.plan` chỉ chọn chế độ truy xuất sau khi vào service, không chọn nhánh hội thoại. |

Nguồn: `app/chat_api.py:23-135`, `app/chat_tasks.py:36-138`, `app/task_intents.py:385-424`, `app/routing.py:30-56`. `agent_runtime` được import động khi intent là `agent_run` hoặc tiếp tục run gián đoạn; không coi đó là mã chết. Nhánh orchestrator là tùy chọn theo cấu hình.

## Máy trạng thái thực tế

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> THIEU: tạo pending, còn thiếu trường
    IDLE --> CHO_XAC_NHAN: tạo pending và xem trước
    THIEU --> THIEU: bổ sung vẫn thiếu
    THIEU --> CHO_XAC_NHAN: đủ dữ kiện
    CHO_XAC_NHAN --> DANG_THUC_HIEN: confirm đặt confirmed=true rồi resume
    CHO_XAC_NHAN --> IDLE: cancel
    CHO_XAC_NHAN --> THIEU: intent mới/sửa thay pending
    DANG_THUC_HIEN --> IDLE: tác vụ thành công xóa pending
    DANG_THUC_HIEN --> THIEU: lỗi/waiting giữ pending
    THIEU --> IDLE: cancel
```

Các nhãn trên là suy ra từ `pending`, `awaiting_confirmation`, `confirmed` và kết quả; hiện không có enum trạng thái chung. `confirm` khi không có `pending.awaiting_confirmation` bị từ chối. `cancel` xóa pending. `calendar_list` tạm thay rồi phục hồi pending; `task_memory.switch` khôi phục nháp lưu trữ và xóa `confirmed`, nhưng không xóa `awaiting_confirmation`. Nháp không có thời hạn. Request đang xử lý được biểu diễn bằng receipt có response null, không phân biệt riêng đang chạy và bị gián đoạn.

## Bất biến và giả định cần kiểm chứng

1. Xác nhận hoặc hủy không được thực hiện thay đổi khi không có nháp hợp lệ.
2. Một phiên chỉ có một nháp xác nhận hiện hành; xác nhận phải gắn đúng ID và phiên bản nháp được hiển thị.
3. Nháp phải hết hạn và nháp cũ hoặc đã hủy không được xác nhận.
4. Câu hỏi chen ngang không được xóa hoặc xác nhận nháp và phải báo còn nháp chờ.
5. Sửa chỉ thay trường được nêu và phải chờ xác nhận lại.
6. Claim request phải nguyên tử; request trùng hoàn tất được phát lại, đang chạy không được chạy lần hai, lỗi phải có trạng thái xác định.
7. Request đồng thời không ghi đè hoặc nhân đôi dữ liệu của cùng phiên.
8. Truy cập dữ liệu phải giới hạn theo phiên và dự án; UUID đơn thuần không xác thực danh tính người gọi.
9. Nháp đã lưu phải được khôi phục đúng và không tự xác nhận sau khởi động lại.

**Giả định cần làm rõ trong triển khai:** bản nháp có thời hạn 15 phút kể từ lần xem trước mới nhất; dữ liệu cũ không có thời điểm tạo không thể được tự coi là còn hiệu lực. Những yêu cầu trùng có tác dụng ngoài nhưng kết quả không rõ phải được đối soát, không tự chạy lại mù quáng. Tách dữ liệu theo UUID không ngăn một người biết UUID của phiên khác truy cập API local; bảo đảm đó cần xác thực/chủ sở hữu, không thể suy ra chỉ từ khóa session.
