# Trial Feasibility Report

- Run timestamp (UTC): 2026-03-24T14:45:08.340260+00:00
- Criteria source: `CLAIM_ANALYSIS_CRITERIA.md`
- Model requested: `qwen3:4b`
- Model used: `qwen3:4b`
- Run mode: `full-short`
- Output dir: `E:\FAKE_TRUE_LLM_Label\outputs\runs\20260325_014230_full_short`

## Selected Articles

- id=19078 | Illinois Senate race comes down to Juliana Stratton, Don Tracy | reason: quality=90.0, relevance=100.0, words=488, unique_terms=6 | content_source_used=content

## Skipped Articles

- weak election/politics relevance: 860
- insufficient election signal in title/body text: 806
- body too short for full claim analysis: 586
- body quality too low or noisy: 445
- lower analyzability rank for trial subset: 439
- likely liveblog style, may be unstable for 4B trial: 9

## Completion Status by Article

- id=19078 | status=complete | claim_count=15 | parse_warnings=0 | model_warnings=15

## Warning Summary

- id=19078: parse=0, model=15

## 4B Output Stability

- Most unstable fields/patterns:
- other: 12
- claim_type: 2
- topic_sensitivity_score_raw: 1

## Feasibility Summary

- Completed full 4-stage annotation on 1/1 selected articles.
- Multi-stage prompting improves completion versus single-shot prompts, but label/range drift still occurs on 4B.
- Most stable: deterministic computed article-level formula fields after validator correction.
- Most fragile: claim-level labels, missing optional source fields, and strict JSON format compliance.
