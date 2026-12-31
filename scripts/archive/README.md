# Archived one-off scripts

These scripts already did their job (adding eval questions, verifying regulation tables, relabelling evals,
renaming corpus files, probing models, old browser checks). Nothing in `app/`, `tests/` or the other scripts uses them.
They are kept as a record of how the data was produced.

They were moved here on 2026-11-16; their `ROOT` now uses `parents[2]`. Run one as a module from the repo root, e.g.
`.venv\Scripts\python.exe -X utf8 -m scripts.archive.report_corpus_rename`.
Several of them rewrite tracked eval or corpus files, so read a script before running it again.

Chuyển vào đây ngày 2026-12-31: `build_corpus_questions`, `build_corpus_requirements`, `discover_hust_catalog`,
`audit_current_index`, `verify_regulations_bm25_snapshot`, `eval_regulations_a3_pair`, `migrate_regulation_evals`,
`eval_retrieval_dev`. `eval_regulations_a3_pair --with-model` gọi model trả phí.
