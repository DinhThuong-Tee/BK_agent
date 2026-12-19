# Sửa index có kiểm tra chất lượng

Không chạy lại CLI indexing trực tiếp cho lần sửa này: CLI không cài bộ kiểm tra
đầu ra riêng của BK-Copilot. Dùng `scripts/repair_index.py` trong `T:\Studen_Rag`.

## Lập kế hoạch offline

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/repair_index.py --mode reports
```

Mặc định chỉ đọc index/cache và ghi `reports/index_repair_plan.json`. Không gọi API,
không đổi `output/`, không sửa vector hay cache. Kế hoạch hiện tại phát hiện 24 report
không đạt nội dung tối thiểu: 8 bản rỗng tiêu đề/tóm tắt, 15 bản thiếu findings và
1 bản có finding rỗng. Thêm các community cha bị ảnh hưởng thành 38 report cần làm
lại, có thể giữ 123 report còn lại. Các số này được tính lại mỗi lần chạy.

## Sửa riêng báo cáo (chưa sửa lỗi đồ thị)

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/repair_index.py --mode reports --execute --workers 2
```

Chỉ khi có `--execute` mới gọi API trả phí. Script sao chép bảng sang thư mục mới,
chỉ gọi model cho report lỗi và các community cha. Giữ report hợp lệ khác theo ID
vì đồ thị nguồn không thay đổi trong chế độ này. Sau khi report qua kiểm tra, sao
chép kho vector cũ vào staging và tạo lại riêng bảng vector report, tận dụng cache
embedding nếu nội dung giữ nguyên. Bảng, vector và báo cáo được ghi ở `output_runs/repair-reports-*`;
riêng phản hồi model mới được ghi thêm vào `cache/` (xem mục "Cache" bên dưới).

Chế độ này vẫn còn 8 đoạn thiếu thực thể, 2 loại thực thể ngoài schema và 39 quan hệ
thiếu nhãn của đồ thị cũ. `stage_passed=true` chỉ nói phần report đã đạt;
`ready_to_activate` vẫn false. Không coi sửa report là sửa xong toàn bộ index.
Các report cũ giữ lại có thể vẫn bằng tiếng Anh.

## Dựng lại index đầy đủ có kiểm tra (đề xuất để sửa toàn bộ)

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/repair_index.py --mode full
.\.venv\Scripts\python.exe -X utf8 scripts/repair_index.py --mode full --execute --workers 2
```

Lệnh đầu chỉ lập kế hoạch. Lệnh sau dựng trong `output_runs/repair-full-*`:

1. Đọc toàn bộ `input/*.md` (1428 file ở bản đang dùng, 2026-11) và yêu cầu model trả JSON có schema. Kiểm tra đầy đủ name/type/
   description, đầu mút, nhãn và trọng số quan hệ rồi mới serialize thành bản ghi
   GraphRAG. Không tự thêm trọng số hoặc thực thể bị thiếu. JSON sai được thử sửa
   tối đa một lần với prompt khác; phản hồi bị cắt token không thử sửa định dạng.
   Cache JSON mới dùng namespace `extract_graph_json_v1`; cache bản ghi cũ vẫn giữ
   nguyên nhưng không dùng như JSON. Lần chuyển giao thức đầu tiên có thể cần gọi
   lại toàn bộ bước trích xuất, sau đó cache JSON hợp lệ được dùng lại.
2. Tắt lượt gleaning bổ sung trong cấu hình của lần chạy này để mỗi phản hồi ban
   đầu tự chứa đầy đủ đầu mút quan hệ và tránh ghi trùng bản ghi. Không sửa giới hạn
   gleaning của cấu hình toàn cục. Đây không phải bảo đảm recall ngữ nghĩa tối đa.
3. Tổng hợp mô tả cục bộ bằng cách giữ các mô tả nguồn khác nhau, không dùng LLM
   viết lại. Nhờ vậy nhãn cạnh, ngoại lệ và phạm vi nguồn không bị mất do bước tóm tắt.
   Mô tả có thể dài hơn giới hạn tóm tắt cũ.
4. Dựng lại community và report tiếng Việt theo prompt học vụ mới. Không ghép node
   cuối cùng của vài tài liệu vào đồ thị cũ: mô tả đã gộp nhiều nguồn không thể tách
   lại chính xác chỉ bằng danh sách document_id.
5. Nếu một đoạn trích xuất hết lượt sửa, adapter ngừng gọi model cho các đoạn chưa
   bắt đầu; các request đã gửi có thể vẫn hoàn tất. Kiểm tra đồ thị trước khi gọi
   model tạo report. Chặn tiếp trước embedding nếu report rỗng/trùng ID. Chỉ tạo
   embedding khi qua kiểm tra; kiểm tra lại đủ vector đúng số chiều (`vector_store.vector_size` trong `settings.yaml`), ID khớp, không
   NaN/Inf hay vector 0. Model trả JSON đúng schema vẫn chưa bảo đảm đúng ngữ nghĩa.

### Chi phí

Lượt full chỉ không tính phí lại cho những đoạn có phản hồi trong `cache/` với **cùng cache key**:
cùng nội dung đoạn, prompt, model và giao thức (`extract_graph_json_v1`). Mọi đoạn có nội dung
đổi đều bị gọi lại và tính phí, kéo theo mô tả, community report và embedding bị ảnh hưởng.
Vì vậy chi phí phụ thuộc số đoạn đổi so với lượt trước, không phải số file "sửa tay": một lần
`rebuild_input.py --publish` đổi dòng ngữ cảnh (`> Văn bản:`, `> Áp dụng:`) của một nguồn sẽ làm
đổi mọi đoạn của nguồn đó; đổi prompt hoặc model làm mất cache cho toàn bộ. Lần đầu chuyển sang
giao thức JSON phải gọi lại toàn bộ bước trích xuất. Chế độ plan chưa ước lượng số request hay
chi phí; trước khi chạy, so `data/input_published_manifest.json` với manifest của lượt index trước
để biết bao nhiêu file `input/` đã đổi. Khởi chạy bằng `--workers 1` nếu nhà cung cấp hạn chế tải.

## Kiểm tra và sử dụng kết quả

Nếu cần embedding riêng dữ liệu đã tạo trong một lượt staging:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/embed_existing_index.py --output output_runs/repair-full-YYYYMMDD-HHMMSS-NNNNNN --execute
```

Bỏ `--execute` để xem kế hoạch không gọi embedding API. Lệnh chỉ embedding các bảng
đã tồn tại; không chạy trích xuất hay tạo báo cáo cộng đồng. Nếu chưa có bảng
`community_reports`, chỉ tạo vector thực thể và đoạn văn bản. Kết quả nằm trong
`embedding_report.json`; kiểm tra ID, số chiều theo `settings.yaml`, giá trị hữu hạn và vector khác 0.
Thành công embedding không thay thế cổng kiểm tra đồ thị và không kích hoạt index.

Khi quan hệ tham chiếu tới thực thể chưa khai báo, adapter có thể gọi bổ sung tối đa
một lần cho đoạn đó. Chỉ thêm đúng các đầu mút thiếu, với loại hợp lệ và trích dẫn
nguyên văn nguồn chứa tên; giữ nguyên thực thể và quan hệ ban đầu rồi kiểm tra lại
toàn bộ. Đây là kiểm tra bằng chứng văn bản, chưa bảo đảm mô tả luôn đúng ngữ nghĩa.
Nếu không đủ bằng chứng, vẫn dừng và báo lỗi thay vì tự đặt loại/mô tả.

`config/index_endpoint_repairs.json` lưu các bổ sung đã đối chiếu thủ công, khóa bằng
SHA-256 của phản hồi JSON gốc. Adapter áp dụng chúng trước khi gọi bổ sung qua API,
vẫn kiểm tra trích dẫn trong đoạn nguồn và toàn bộ schema. Bổ sung hiện có là địa điểm
“Số 5 Tạ Quang Bửu” trong `kb_17_don_vi_lien_he_02.md` (nguồn tham khảo S033).
Index đang dùng (`output/`) không bị chỉnh sửa và các mục cache cũ không bị sửa hay xóa. Lần chạy
tiếp sẽ áp dụng bổ sung khi đọc lại đúng phản hồi cache; các đoạn chưa xử lý vẫn có thể phát sinh phí API.

### Cache

`--execute` dùng chung `cache/` của cấu hình (không chuyển vào thư mục staging) để tận dụng phản
hồi cũ: mọi phản hồi model mới (trích xuất, report, embedding) được **ghi thêm** vào `cache/`.
Xóa thư mục `output_runs/repair-*` không xóa các mục cache này, nên `cache/` lớn dần qua các lượt.
Chỉ chế độ plan (không có `--execute`) là hoàn toàn không ghi vào `cache/`.

Trong thư mục kết quả có `repair_plan.json`, `attempts.jsonl`, `logs/` và
`quality_report.json`. Kết quả nêu riêng `stage_passed`, `passed`, `ready_to_activate`,
`embedding_started`, `source_unchanged`. Nếu lỗi, dừng và giữ thư mục để chẩn đoán;
không tự ép thành thành công hoặc xóa cache cũ.

**Script không tự chuyển app sang index mới.** `output/` và kho vector đang dùng được
giữ nguyên. Cần xem báo cáo và kiểm tra truy xuất trước khi yêu cầu chuyển sang bản
mới. Kiểm tra cấu trúc không thay thế đánh giá câu hỏi có nguồn chuẩn.

Kiểm thử offline:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -p test_full_index_quality.py
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -p test_indexing_quality.py
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -p test_json_graph_extraction.py
```
