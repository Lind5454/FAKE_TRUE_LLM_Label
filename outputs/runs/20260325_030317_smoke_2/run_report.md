# Trial Feasibility Report

- Run timestamp (UTC): 2026-03-24T16:03:29.418204+00:00
- Criteria source: `CLAIM_ANALYSIS_CRITERIA.md`
- Model requested: `qwen3:8b`
- Model used: `qwen3:8b`
- Run mode: `smoke`
- Output dir: `E:\FAKE_TRUE_LLM_Label\outputs\runs\20260325_030317_smoke_2`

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

- id=19078 | status=complete | claim_count=None | parse_warnings=0 | model_warnings=1

## Warning Summary

- id=19078: parse=0, model=1

## 4B Output Stability

- Most unstable fields/patterns:
- other: 1

## Feasibility Summary

- Smoke mode completed headline analysis on 1/1 selected articles.
- Stage B/C/D are intentionally skipped in smoke mode for fast iteration.
