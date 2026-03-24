# Trial Feasibility Report

- Run timestamp (UTC): 2026-03-24T15:25:27.953890+00:00
- Criteria source: `CLAIM_ANALYSIS_CRITERIA.md`
- Model requested: `qwen3:4b`
- Model used: `qwen3:4b`
- Run mode: `full-short`
- Output dir: `E:\FAKE_TRUE_LLM_Label\outputs\runs\20260325_022136_full_short`

## Selected Articles

- id=19096 | MAP: How did Illinois vote in the primary election? | reason: quality=90.0, relevance=100.0, words=516, unique_terms=7 | content_source_used=content

## Skipped Articles

- No skipped reasons were recorded.

## Completion Status by Article

- id=19096 | status=partial | claim_count=22 | parse_warnings=0 | model_warnings=220

## Warning Summary

- id=19096: parse=0, model=220

## 4B Output Stability

- Most unstable fields/patterns:
- other: 116
- attribution_label: 31
- claim_type: 24
- topic_label: 24
- confidence: 24
- topic_sensitivity_score_raw: 1

## Feasibility Summary

- Completed full 4-stage annotation on 0/1 selected articles.
- Multi-stage prompting improves completion versus single-shot prompts, but label/range drift still occurs on 4B.
- Most stable: deterministic computed article-level formula fields after validator correction.
- Most fragile: claim-level labels, missing optional source fields, and strict JSON format compliance.
