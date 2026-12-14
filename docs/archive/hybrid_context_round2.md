# Hybrid context, retrieval-only evaluation

## Scope and status

This experiment uses the 74 original regulation IDs and reports the eight newer
IDs separately. GraphRAG and answer generation are off. The product default is
still BM25 top six: `REGULATIONS_EMBEDDING_HYBRID=false` and
`REGULATIONS_CONTEXT_VARIANT=off`. The full case-level A3 report is written to
`reports/eval_runs/hybrid_context_round2_a3.json` and is not committed.

Round 2 A (BM25 top three intersect RRF top six) and its BM25 top six
intersection variant failed the approved category thresholds. They did not
advance to answer-model evaluation. A displayed 188 citations instead of the
current 444 on the 74 original questions (57.7% fewer); the six-candidate
intersection displayed 329 (25.9% fewer). A3 is a separate candidate: both
model context and displayed citations use the same ordered RRF top six with
the same RRF scores. All 74 original questions retained six citations. The
previous BM25 report is unchanged.

## A3 results at six passages

Recall is the mean fraction of expected source or section labels found per
answerable question. Hit is the fraction with at least one expected label.
The ten unanswerable questions have no retrieval labels and are omitted from
these four metric denominators. Each cell is BM25 → A3, in percent.

| Category (questions) | Source recall | Section recall | Source hit | Section hit |
| --- | ---: | ---: | ---: | ---: |
| All original (74; 64 answerable) | 94.27 → 96.61 | 89.58 → 95.57 | 100 → 100 | 96.88 → 98.44 |
| bao_luu (3) | 77.78 → 88.89 | 66.67 → 100 | 100 → 100 | 66.67 → 100 |
| canh_bao (4) | 87.50 → 91.67 | 87.50 → 100 | 100 → 100 | 100 → 100 |
| chuong_trinh (5) | 100 → 100 | 90 → 100 | 100 → 100 | 100 → 100 |
| diem (2) | 100 → 100 | 100 → 100 | 100 → 100 | 100 → 100 |
| ho_so (7) | 100 → 100 | 92.86 → 100 | 100 → 100 | 100 → 100 |
| hoc_bong (2) | 100 → 100 | 100 → 100 | 100 → 100 | 100 → 100 |
| hoc_phi (4) | 100 → 100 | 100 → 100 | 100 → 100 | 100 → 100 |
| hoc_vu (8) | 91.67 → 91.67 | 95.83 → 100 | 100 → 100 | 100 → 100 |
| ky_luat (3) | 100 → 100 | 100 → 100 | 100 → 100 | 100 → 100 |
| ngoai_ngu (8) | 93.75 → 93.75 | 87.50 → 87.50 | 100 → 100 | 87.50 → 87.50 |
| phuc_khao (4) | 87.50 → 100 | 62.50 → 75 | 100 → 100 | 100 → 100 |
| ren_luyen (4) | 100 → 100 | 87.50 → 87.50 | 100 → 100 | 100 → 100 |
| tan_sinh_vien (5) | 90 → 100 | 90 → 100 | 100 → 100 | 100 → 100 |
| tot_nghiep (5) | 93.33 → 93.33 | 93.33 → 93.33 | 100 → 100 | 100 → 100 |

The `ngoai_pham_vi` category has ten unanswerable questions and no source or
section labels. The eight new questions, evaluated separately, were unchanged:
source recall 87.50%, section recall 77.08%, source hit 100%, section hit
87.50%. The `ngoai_ngu_clarify` subgroup (4) was 75/54.17/100/75%; the
`ngoai_ngu_control` subgroup (4) was 100% on all four metrics.

On the 74 originals, source recall improved on `hv011`, `cb004`, `pk004`,
`bl001`, `ts003` and declined on `hv001`, `cb001`. Section recall improved on
`hv011`, `cb004`, `pk004`, `bl003`, `ct002`, `ts003`, `hs004`, with no losses.
Source hit had no changes; section hit improved on `bl003`. The eight new
questions had no per-question wins or losses. Category aggregates have no
decrease in any of the four metrics, even though the two individual source
recall losses warrant review during answer-model evaluation.

| Focus ID | First expected source rank, BM25 → A3 | First expected section rank, BM25 → A3 | Expected-source passage in A3 |
| --- | ---: | ---: | --- |
| hv004 | 4 → 4 | 4 → 4 | `kb_01_quy_che_02:2:0` |
| hv007 | 4 → 1 | 4 → 1 | `kb_06_datn_tot_nghiep_02:3:0` |
| bl001 | 1 → 1 | 1 → 1 | `kb_05_bao_luu_thoi_hoc_01:3:0` |
| bl003 | 6 → 4 | absent → 4 | `kb_05_bao_luu_thoi_hoc_02:2:0` |
| ng008 | 1 → 1 | 4 → 1 | `kb_09_ngoai_ngu_03:2:0` |
| ct002 | 3 → 2 | 3 → 4 | `kb_07_chuong_trinh_02:2:0` |
| ct003 | 3 → 4 | 3 → 4 | `kb_08_tai_nang_k71_01:2:0` |
| cb002 | 1 → 4 | 1 → 1 | `kb_01_quy_che_01:5:0` |

On 82 queries, BM25 p50/p95 retrieval was 19.13/26.11 ms; A3 was
71.19/104.53 ms with the embedding model already loaded. Model warm-up took
4114.47 ms. No model answer calls were made.

**Tier 1 gate:** overall recall and hit at six are not below BM25; no category
decreases by more than five percentage points or more than one question in
any of the four measures. A3 therefore passes the agreed retrieval gate.
This retrieval-only gate was not evidence about answer quality; the separately
approved answer-model evaluation follows below.

## Tier 2: paired answer-model evaluation

Tier 2 was approved separately and run on the same 74 original IDs only,
with GraphRAG off, the same configured answer model, no SDK retry, and the
existing normalized rule checker. Both variants produced valid answers for
all 74 questions. There were no empty responses, timeouts, service fallbacks,
or pair reruns. All 148 provider finishes were `stop`.

| Measure | BM25 six | A3 |
| --- | ---: | ---: |
| Answerable cases passing rules | 57/64 | 58/64 |
| Unanswerable cases recognized by existing phrase rule | 5/10 | 5/10 |
| Unanswerable cases recognized by revised phrase rule on saved answers | 10/10 | 10/10 |
| Unanswerable cases refusing unsupported specifics on manual reading | 10/10 | 10/10 |
| Input tokens | 190,464 | 196,348 |
| Output tokens | 52,607 | 52,306 |
| Model latency p50 / p95 | 11.81 / 19.73 s | 12.43 / 24.59 s |

Rule passes by category, BM25 → A3: `bao_luu` 2/3 → 2/3;
`canh_bao` 3/4 → 4/4; `chuong_trinh` 5/5 → 5/5;
`diem` 2/2 → 1/2; `ho_so` 7/7 → 7/7; `hoc_bong` 2/2 → 2/2;
`hoc_phi` 4/4 → 4/4; `hoc_vu` 6/8 → 7/8; `ky_luat` 3/3 → 3/3;
`ngoai_ngu` 6/8 → 7/8; `phuc_khao` 3/4 → 3/4;
`ren_luyen` 4/4 → 4/4; `tan_sinh_vien` 5/5 → 5/5;
`tot_nghiep` 5/5 → 4/5.

At the user-provided prices of $0.44 per million input tokens and $1.32 per
million output tokens, all calls cost an estimated **$0.308682** from reported
usage, under the $0.35 cap. The provider invoice was not independently checked.

The rule checker gained `cb003`, `hv010`, `ng001` and lost `hv006`, `tn001`.
`hv001` and `cb001` passed on both paths despite the individual retrieval
source-recall losses noted above. The existing refusal phrase checker misses
valid wording such as “không nêu” and “chưa đủ thông tin để nêu”; it was not
changed for this experiment. Full paired answers, missing required points,
and rough “outside evidence” flags are saved under `.cache/embeddings/` outside
Git. Every one of the 74 answer strings differed, so manual review remains
necessary; generation at temperature 0.2 may also contribute differences.

The later offline rescore expanded only the general refusal phrase detector;
it made **zero model calls** and recognized all 20 saved unanswerable replies,
matching the prior manual 10/10 per variant. The original checkpoint and
historical 5/10 figures above remain unchanged. Eight unique focus IDs were
exported to `reports/eval_runs/a3_focus_review.json`: `hv001`, `cb001`,
`hv006`, `tn001`, `cb003`, `hv010`, `ng001`, and `hv005`. The two `diem` IDs
are `hv005` and `hv006`, so `hv006` appears once. The file includes full
context passages and lexical candidates for each missing point; candidate
overlap is a reading aid, not proof of semantic support.

This tier measures answer behavior on the known evaluation set. It does not
establish performance on the holdout set, which was not run. Hybrid and A3
remain disabled by default pending a deployment decision.
