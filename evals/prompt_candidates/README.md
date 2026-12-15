# Prompt ứng viên

Chỗ đặt bản sửa của hai prompt bị khóa bằng golden, để đo trước khi thay prompt đang chạy:

| Prompt đang chạy | Golden | Đo ứng viên (tốn phí, chủ dự án duyệt) |
|---|---|---|
| `app/core/tasks/intent_prompt.txt` | `tests/golden/intent_system_prompt.txt` | `scripts/evaluate_intent_quality.py --prompt <tệp>`, so với lần chạy không có `--prompt` |
| `prompt_builder.LEGACY` | `tests/golden/agent_decide_prompt_legacy.txt` | `AGENT_MAIN_PATH=false scripts/probe_agent_workflow.py --live --prompt <tệp>` |

Probe phải chạy với `AGENT_MAIN_PATH=false`: cờ bật thì nó đo đường chính, không đo `LEGACY`. Ứng viên tốt bằng hoặc
hơn thì chép vào prompt đang chạy, sinh lại golden bằng `UPDATE_GOLDEN=1`, ghi kết quả đo vào
`docs/bk_agent_progress.md` và xóa tệp ứng viên.

Lần gần nhất (2026-12-15): bản chia mục của cả hai prompt được thay sau khi đo (ý định 22/22 như bản cũ; 94/112 so
với 93/112 trên các ca của `evals/agent/skill_choice.jsonl` tới model ý định; probe `LEGACY` 2/2 như bản cũ).
