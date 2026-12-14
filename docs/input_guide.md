# Bộ dữ liệu tư vấn HUST v4

Archive bất biến: `data/input_archive/original_20261022/`.
Nguồn đã đối chiếu: `data/corpus_updates/<source_id>/`; PDF gốc: `data/corpus_sources/<source_id>/`.
Mỗi file `input/kb_<topic>__<source_id>_<NN>.md` thuộc một nguồn và có tối đa 640 token.
Ghi chú archive nằm trong `kb_<topic>__thamkhao_<NN>.md`.
Dòng `Nguồn:` dùng ID bền vững của văn bản; archive giữ `S001`–`S060`.
`DA_DOI_CHIEU` là bản cập nhật đọc từ nguồn; `THAM_KHAO` là ghi chú gốc chưa đối chiếu toàn văn.

## Quy trình

Sửa `data/corpus_updates/`, chạy `python scripts/rebuild_input.py` (bản nháp: `data/input_prepared/`, manifest và danh mục nguồn nháp ở `data/input_prepared/_draft/`), kiểm tra manifest, rồi chạy `--publish`.
