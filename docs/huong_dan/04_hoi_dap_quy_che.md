# 04. Hỏi đáp quy chế (RAG)

[Về mục lục](00_muc_luc.md)

Code ở `app/skill_runtime/student_qa/`.

## 1. Vấn đề

Model không biết quy chế của trường, và nếu hỏi, nó đoán. Đoán sai về điều kiện tốt nghiệp gây thiệt hại thật. Yêu cầu
đặt ra: **mỗi câu trả lời phải dựa trên đoạn văn bản chỉ ra được**.

RAG (Retrieval-Augmented Generation) làm ba việc: chuẩn bị kho → tìm đoạn → viết câu trả lời từ đoạn đó.

## 2. Chuẩn bị kho văn bản

### 2.1. Đường ống

```
trang *.hust.edu.vn
  -> data/corpus_sources/<id>/      meta.json (url, ngày lấy, mã băm), extracted.txt, verify.md
  -> scripts/importers/import_<id>.py
  -> data/corpus_updates/<id>/      Markdown đã biên tập
  -> scripts/rebuild_input.py       kiểm tra, cắt đoạn
  -> input/kb_<chủ đề>__<nguồn>_NN.md
```

Vì sao nhiều bước? Để **truy vết được**: mọi câu trong `input/` lần ngược về đúng tệp gốc đã lưu kèm mã băm. Đó là lý do
cấm sửa tay `input/`.

### 2.2. Các khó khăn khi làm dữ liệu

| Khó khăn | Cách xử lý |
|---|---|
| Lớp chữ trong PDF tiếng Việt bị tách dấu thanh | `repair_vietnamese` và `verify_repairs` trong `importers/_vn_pdf.py` |
| Bảng có ô gộp, mất cột khi trích | dựng bảng Markdown thật, lặp giá trị ô gộp; ô trống ghi `—` kèm chú thích; test báo lỗi ô trống không giải trình |
| Trang trường đóng hoặc đổi địa chỉ | `meta.json` ghi `url_moved`; `config/moved_links.json` thay link khi dựng |
| Hai văn bản chính thức ghi số phòng khác nhau | **không lặng lẽ chọn một**: ghi chú nêu rõ mâu thuẫn |
| Văn bản cũ bị thay thế | đánh dấu `superseded`; giữ nhưng có ghi chú biên tập nếu còn mâu thuẫn |
| Lỗi gõ link trong nguồn | sửa qua bảng ánh xạ, không sửa bản gốc |

Quy tắc "không suy đoán, không làm tròn" chỉ có một ngoại lệ được chủ dự án duyệt và ghi rõ là suy ra.

### 2.3. Cắt đoạn (chunking)

- Cắt theo mục `##` (một Điều là một đơn vị ý nghĩa), tối đa 640 token.
- Đầu mỗi đoạn lặp lại ngữ cảnh:

```
> Văn bản: ...; hiệu lực ...
> Áp dụng: đại học; khóa: ...
> Nguồn: ...
```

Vấn đề được giải: một đoạn đứng riêng vẫn nói được nó thuộc văn bản nào và áp cho ai.

## 3. BM25

Ý tưởng: đoạn nào chứa nhiều từ của câu hỏi thì liên quan, trong đó **từ hiếm đáng giá hơn** (IDF) và đoạn dài bị hạ
bớt để không thắng nhờ dài.

```
điểm += idf * tần_suất * 2.5 / (tần_suất + 1.5 * (0.25 + 0.75 * độ_dài / độ_dài_trung_bình))
```

### Các luật thêm vào, mỗi luật sinh từ một lỗi

| Lỗi quan sát được | Luật |
|---|---|
| Sinh viên nói "bảo lưu", quy chế viết "nghỉ học tạm thời" | `QUERY_ALIASES` đổi cách nói |
| Hỏi đại học lại nhận điều khoản thạc sĩ | đoạn sau đại học còn nửa điểm trừ khi câu hỏi nói tới |
| Câu dài có "bao nhiêu", "thế nào" làm tiêu đề dạng câu hỏi thắng | hạ trọng số từ để hỏi |
| Tin báo chí đứng trên quy trình của trường | nguồn ngoài nhân 0,8 |
| Phụ lục cho khóa cũ đẩy câu trả lời của khóa hiện tại ra khỏi top | loại phụ lục khóa cũ trừ khi hỏi đúng khóa |
| "CPA 1,7" không khớp bảng ghi "1,0-1,99" | cộng điểm cho đoạn có khoảng chứa số đó |
| Gõ không dấu | so trên chữ đã bỏ dấu |

### Một thử nghiệm thất bại đáng học

Để cá nhân hóa theo khóa, họ thử **thưởng điểm** đoạn đúng khóa (×1,25). Kết quả: đoạn gắn khóa thuộc chủ đề khác chui
vào câu hỏi không liên quan, bộ câu mơ hồ tụt từ 57/69 xuống 44/69. Đổi sang **phạt** đoạn chỉ dành cho khóa khác
(×0,6). Bài học: trực giác về điểm số hay sai, phải đo.

## 4. Vector (embedding)

Mỗi đoạn được model `multilingual-e5-small` đổi thành một dãy số; câu có nghĩa gần nhau có vector gần nhau. Chạy bằng
ONNX Runtime trên CPU, không tốn phí.

| Vấn đề đã gặp | Cách sửa |
|---|---|
| Dựng lại kho vector mất vài phút, mọi câu hỏi phải chờ | dựng ở luồng nền, trong lúc đó dùng BM25 |
| Câu đầu tiên mất thêm khoảng 4 giây mở model | hàm `warm` nạp sẵn lúc khởi động |
| Model hỏng mà vẫn báo nạp thành công | nạp thật trong `warm`; lỗi thì nghỉ 600 giây rồi mới thử lại |
| "xyzzy qwerty" vẫn có kết quả vì vector luôn tìm được đoạn "gần nhất" | BM25 rỗng thì trả rỗng, không gọi model |
| Luật hạ điểm của BM25 không áp cho vector | áp cả hai phía |

## 5. RRF: gộp hai bảng xếp hạng

Điểm BM25 (ví dụ 12,3) và độ tương đồng cosine (0,83) khác thang, cộng thẳng là vô nghĩa. RRF chỉ nhìn thứ hạng:

```
điểm_gộp(đoạn) = tổng 1 / (60 + hạng của đoạn trong từng bảng)
```

Đoạn đứng cao ở cả hai bảng sẽ thắng.

**Đã thử mô hình lớn hơn** (e5-large, bge-m3, 2026-12-22): vector đơn thuần tốt hơn rõ (hit@6 cùng 0,64 so với 0,55
của e5-small trên 182 câu), nhưng **sau khi gộp với BM25 không mô hình nào hơn có ý nghĩa thống kê**. Kết luận: giữ
model nhỏ. Đừng nâng cấp một thành phần chỉ vì nó tốt hơn khi đứng riêng.

## 6. GraphRAG

Lúc đánh chỉ mục, một LLM đọc tài liệu, trích **thực thể** và **quan hệ**, gom thành "cộng đồng" và viết báo cáo tóm
tắt. Lúc hỏi, nó dùng đồ thị để nối thông tin từ nhiều nơi.

- Chạy truy vấn bằng tiến trình con (`graphrag_adapter.py`), giới hạn số truy vấn đồng thời, môi trường rút gọn.
- `QuestionRouter` quyết định bằng **từ khóa** ("so sánh", "vì sao", "liên quan"…) để không tốn thêm một lời gọi LLM.
- Bản tổng hợp của GraphRAG **không bao giờ là căn cứ duy nhất**.

### Sự cố đáng nhớ

Ngày 2026-12-19, đánh giá cho thấy 26/26 truy vấn GraphRAG đều lỗi, mỗi lần tốn khoảng 35 giây, mà **câu trả lời vẫn
ra bình thường** nhờ BM25 nên không ai thấy. Lỗi đã nằm trong log từ 12-04.

- Nguyên nhân: nhà cung cấp ngừng bán đúng model **embedding** đã dùng để đánh chỉ mục. Model chat dự phòng không cứu
  được, vì vector của câu hỏi phải cùng model với vector trong kho.
- Xử lý: tắt GraphRAG (`GRAPHRAG_ENABLED=false`), dựng lại kho vector bằng `text-embedding-3-small` trên bản sao, kiểm
  tra, chép vào cạnh kho cũ (giữ nguyên để quay lại), bật lại ngày 12-20.

Ba bài học: (1) suy giảm êm che mất lỗi, cần cảnh báo; (2) chọn model embedding là chọn lâu dài; (3) đừng ghi đè dữ liệu
tốn tiền, dựng bản mới bên cạnh.

## 7. Viết câu trả lời và trích dẫn

`StudentAdvisoryService.answer` ([service.py](../../app/skill_runtime/student_qa/service.py)):

1. Câu nối tiếp thì ghép chủ đề trước; khôi phục dấu nếu gõ không dấu.
2. Tìm đoạn. Câu mơ hồ ("Nghỉ học được không?") thì tìm cho từng cách hiểu và trả lời cả hai.
3. Không có đoạn: không gọi model, trả 404 hoặc "chưa tìm thấy căn cứ".
4. Gọi model với các đoạn.
5. Kèm `citations` và danh sách `links` được phép bấm.

| Vấn đề tìm thấy | Đã sửa thế nào |
|---|---|
| Tin "ok", emoji làm BM25 rỗng nhưng vẫn gọi GraphRAG và trả lời **không có nguồn** (mức Nghiêm trọng) | phải có ít nhất một đoạn BM25; rỗng thì không gọi GraphRAG |
| Model đọc nhiều đoạn hơn số đoạn được dẫn | dựng context và citation từ cùng một danh sách |
| Model viết quy định của K68–K69 như quy định chung | `scope.py` đọc dòng "Áp dụng", thêm ghi chú đoạn nào chỉ cho nhóm nào |
| Model đưa link lạ | link không có trong nguồn chỉ hiện là chữ |
| Câu độc lập bị coi là câu nối tiếp | loại các mẫu "Thế nào là…", "Còn bao nhiêu…" |
| Bộ che thông tin biến "học bổng Trần Đại Nghĩa" thành "[tên đã che]" | giữ tên có trong kho văn bản |

**Còn hở:** code chưa kiểm được model có trích đúng Điều khoản không. Một "Điều 99" bịa vẫn lọt. Thiết kế sửa (đánh số
`[n]` cho đoạn rồi hậu kiểm) đã viết trong [framework_reuse.md](../framework_reuse.md) mục 3.1, chờ duyệt vì phải đổi
prompt và chạy eval trả phí.
