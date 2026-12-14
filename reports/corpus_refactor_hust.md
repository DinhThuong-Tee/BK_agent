# Prompt B — chuẩn hóa corpus HUST (14/11/2026)

## Kết quả và cấu trúc

- Snapshot trước refactor: nhánh `data/hust-corpus`, commit `0185666`; `input/` **200 file**, **388 section indexed**.
- Sau refactor: `input/` **214 file**, **388 section indexed**. Chênh lệch indexed: **0**; không chuyển section mới sang `superseded` hoặc `review`.
- Chạy rebuild không publish sau lần publish cuối; tên và SHA-256 của **214/214** file trong `data/input_prepared/` khớp `input/`.
- Tên file mới theo `(topic, nguồn)`: `kb_<topic>__<source_id>_<NN>.md`; ghi chú archive dùng `__thamkhao_`. Bảng ánh xạ **200 file cũ → file mới**, không còn section chưa ánh xạ, ở [corpus_file_rename.md](corpus_file_rename.md).
- Ánh xạ cố định 60 file archive → `S001`–`S060` ở `config/source_ids.json`. Mười nguồn cập nhật dùng `source_id` trong frontmatter; QĐ 5445 được tách theo topic, các Điều 27–46 chỉ dành cho thạc sĩ/tiến sĩ được chuyển sang `33_sau_dai_hoc`. QĐ 7737 nằm trong `07_chuong_trinh`.

```text
config/source_ids.json
config/corpus_topics.json                 # thêm 33_sau_dai_hoc
config/corpus_requirements.yaml
data/corpus_sources/<source_id>/
    meta.json
    source.pdf | source.html              # Git ignore
    extracted.txt
    pages/                                # Git ignore khi tạo
data/corpus_updates/<source_id>/
    <source_id>__<topic>.md
scripts/importers/import_<source_id>.py
input/kb_<topic>__<source_id>_<NN>.md     # phẳng, tối đa 640 token
evals/corpus_questions.jsonl
```

Hiện có **12 thư mục nguồn** (7 PDF, 5 HTML đã dùng trước Prompt B), **19 file biên tập trong 10 thư mục nguồn cập nhật**. SHA-256 và số byte trong `meta.json` khớp cả **12/12** bản gốc; `extracted.txt` hiện diện ở cả 12 thư mục. PDF QĐ 3258 chỉ trích được ký tự phân trang, vẫn cần OCR và chưa được index. PDF ngoại ngữ K71 có bản trích nhưng chưa được nhập do số QĐ trên PDF HUST chưa xác minh.

## Eval, câu hỏi và cổng kiểm tra

- `scripts/migrate_regulation_evals.py` chuyển nhãn tên file trong `evals/regulations/*.jsonl` sang `{source_id, section}` theo snapshot. **136/164** nhãn ánh xạ được; **28** nhãn có nhiều section hoặc không trùng heading đã được liệt kê ở [corpus_eval_migration.json](corpus_eval_migration.json) và giữ trong `unmapped_expected_sources` của case, không gán đoán.
- Các script chấm `scripts/eval_regulations.py`, `scripts/eval_regulations_context.py`, `scripts/eval_hybrid_regulations.py` lấy ID từ dòng `Nguồn:` và section của passage. `evals/regulations/corpus_manifest.json` đã ghim lại 214 file, `data/input_samples.json` trỏ tên mới. `tests/test_advisory_retrieval.py`, `tests/test_regulations_pii_boundary.py` và comment trong `app/student_requests.py` đã cập nhật.
- `config/corpus_requirements.yaml` có **190 mục**: 10 P0, 17 P1, 163 P2. Trong đó 5 mục `imported`, 180 `todo`, 5 `not_applicable` chỉ dành cho sau đại học có lý do phạm vi; chưa loại văn bản cũ chỉ vì chưa chắc hiệu lực. Danh sách gồm 105 dòng của danh mục HUST, 34 section cần review, các topic chỉ có `THAM_KHAO`, và các khoảng trống ưu tiên.
- `evals/corpus_questions.jsonl` có **80 câu hỏi** trên 33 topic. Câu chưa có nguồn đủ chắc ghi `expected: []` và `gap` trỏ requirement.
- `scripts/check_corpus_coverage.py` chạy offline, ghi [corpus_gate.json](corpus_gate.json). Hiện **không đạt chỉ vì 27 mục P0/P1 còn `todo`**. Kiểm tra nguồn imported, top-5 LinearRAG, ranh giới đoạn, nối dòng PDF, `Áp dụng:` và mức 640 token đều đạt. Đây là khoảng trống dành cho Prompt C, không phải lỗi chạy script.

Output gate thật:

```text
passed: false
requirements: {todo: 180, imported: 5, not_applicable: 5}
priorities: {P0: 10, P1: 17, P2: 163}
questions: 80
files: 214
priority_requirements: 27
```

## Kiểm thử

- `.\.venv\Scripts\python.exe -X utf8 -m unittest tests.test_corpus tests.test_corpus_coverage_gate tests.test_corpus_source_ids tests.test_advisory_retrieval tests.test_retrieval_chunking tests.test_regulations_pii_boundary tests.test_eval_hybrid_regulations -q`:

  ```text
  Ran 28 tests in 2.074s
  OK
  ```

- Toàn bộ **61 module** không import `pytest`, chạy bằng `-m unittest`: **342 tests in 92.397s — OK**.
- Đã thử đúng lệnh `-m unittest discover -s tests -q`. Lượt thử đầu có **368 tests**, **29 import errors** vì môi trường không có `pytest`, cùng một lỗi ranh giới passage của LinearRAG; lỗi passage đã sửa và nằm trong 342 test đạt sau đó. Các module cần `pytest` chưa chạy được trong môi trường được chỉ định.
- Không chạy lệnh index, embedding hoặc eval gọi model; không thay đổi `output/`, `output_runs/` hay `cache/`.
