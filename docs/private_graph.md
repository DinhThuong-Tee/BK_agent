# Đồ thị dữ kiện cá nhân

Đồ thị này lưu **một hồ sơ trên một máy**. `session_id` chỉ cô lập hội thoại và bản nháp; nó không chia `private_graph.sqlite3` theo người dùng. Không mở API local cho nhiều người dùng nếu chưa thêm `owner_id` và kiểm soát truy cập ở mọi bảng/truy vấn.

## Schema và bất biến

| Bảng | Khóa và ràng buộc | Chỉ mục |
|---|---|---|
| `nodes` | `id` là khóa chính. Tiền tố ID xác định loại nút. | khóa chính, `idx_nodes_kind` |
| `edges` | `(src, relation, dst)` là khóa chính. DB tạo mới và DB đã migration có khóa ngoại tới `nodes(id)` với `ON DELETE CASCADE`; cạnh có `source`, `recorded_at` và `effective_status`. | khóa chính, `idx_edges_relation_src`, `idx_edges_relation_dst` |
| `node_history` | `version_id` là khóa chính; lưu phiên bản bị thay thế hoặc xóa. Không có khóa ngoại để lịch sử còn tồn tại sau khi xóa nút. | `idx_node_history_node` |

Tiền tố nút: `course`, `code`, `credits`, `prerequisite`, `prereqgroup`, `semester`, `enrollment`, `class`, `event`, `time`, `periods`, `reminder`, `room`. Các loại cạnh gồm `ĐỊNH_DANH`, `CÓ_TÍN_CHỈ`, `TIÊN_QUYẾT_CỦA`, `NHÓM_TIÊN_QUYẾT_CỦA`, `LỰA_CHỌN_TRONG`, `CÓ_LỊCH`, `DIỄN_RA_VÀO`, `DIỄN_RA_TẠI`, `CÓ_NHẮC_HẸN`, `TRÙNG_LỊCH_VỚI`, `CẢNH_BÁO_DEADLINE`, `SẮP_ĐẾN_HẠN`.

`app.core.codes.normalize_code` là nơi duy nhất chuẩn hóa mã: viết hoa và bỏ khoảng trắng/gạch nối. Vì vậy `mi-1110`, `MI 1110` và `MI1110` cùng khóa `course:MI1110`. `class` và `enrollment` luôn gồm học kỳ trong ID. Quy ước này giả định gạch nối chỉ là cách trình bày mã; cần đổi quy ước nếu cổng trường dùng gạch nối để phân biệt hai mã thật.

Mỗi nút có `source`. Dữ liệu JSON ghi `__recorded_at` (UTC), `__effective_status`, `__field_sources` và `__field_origins`. Ảnh/tệp được gắn origin `file-or-image` và source vẫn là `user-confirmed` sau khi người dùng chốt; điểm đọc từ ctt-sis không mang origin này dù cuộc trò chuyện còn giữ một tệp. Chỉ kết quả thực sự từ adapter cổng trường mới mang source `portal-confirmed`. Lịch sử lưu bản cũ khi thay thế; dữ liệu legacy không có thời điểm gốc được ghi `null`, không tự dựng thời điểm giả.

Khi dữ kiện mới khác dữ kiện cũ, luồng chat hỏi người dùng chọn giữ hay **chốt thay thế**. Thay thế lưu phiên bản cũ vào `node_history`. `remove_course` và `remove_class` yêu cầu `confirm_multiple=True` khi thao tác sẽ xóa nhiều nút; class khác học kỳ được giữ nguyên.

`academic_check` trả `status=met|not_met|insufficient_data`, danh sách `missing`, `failures`, và `certainty`. Tiên quyết dạng danh sách là VÀ; `prerequisite_groups` là VÀ giữa các nhóm HOẶC. Môn tương đương chỉ tính khi được khai rõ. Không tự xét tiên quyết bắc cầu. Điểm chữ A–F: F là không đạt, mức tối thiểu được so theo A > B > C > D > F. Điểm số 0–10 chỉ được so khi có `minimum_score` rõ ràng; không tự suy ngưỡng đạt. Nếu cần quy tắc học lại/cải thiện, phải nhập quy chế chính thức trước khi dùng để kết luận. Tín chỉ và điểm số được so bằng `Decimal`, một mã học phần chỉ tính một lần trong yêu cầu.

Kiểm tra lịch dùng khoảng nửa mở `[bắt đầu, kết thúc)`, xét học kỳ và `week_start`/`week_end` nếu có. Deadline là một thời điểm; trùng đúng thời điểm tạo cảnh báo, không chặn lịch khác. Khoảng kiểm tra tối đa một năm. Dữ liệu giờ thiếu/sai trả `insufficient_data`, không báo “trống”.

## Kiểm tra và migration

Lệnh sau **chỉ báo cáo**, không thay đổi DB:

```powershell
python scripts/migrate_private_graph.py data/private_graph.sqlite3
```

Để thử trên bản sao, sao chép DB sang thư mục tạm rồi chạy `--apply` trên **bản sao**. Lệnh `--apply` luôn tạo thêm file `.backup-<UTC>` bên cạnh DB đích trước khi đổi schema và gộp ID. Migration từ chối gộp khi hai bản ghi có giá trị mâu thuẫn, ID sai hoặc cạnh mồ côi. Kiểm tra `PRAGMA foreign_key_check` sau migration. Không tự migration DB đang chạy.

```powershell
python scripts/migrate_private_graph.py path\to\copy.sqlite3 --apply
python -m pytest -q tests/study_profile/test_private_graph.py tests/study_profile/test_private_graph_quality_eval.py
```
