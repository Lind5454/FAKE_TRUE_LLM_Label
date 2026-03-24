# Qwen 4B + Ollama Election News Silver Annotation Trial

## Project Goal
This project provides a local, minimal viable implementation that performs **strict silver annotation** on `election_news_export.json` using `CLAIM_ANALYSIS_CRITERIA.md` as the **only annotation standard**.

The pipeline keeps all required tasks and separation rules:
- headline analysis
- body claim extraction
- claim-level scoring
- article-level scoring

No fact-checking is performed. This is structured annotation for later human review.

## Dependencies
- Python 3.9+ (tested with Python 3.12)
- Ollama installed and runnable from command line
- No third-party Python package is required
- Default model: `qwen3:4b`

## Ensure Ollama Is Available
1. Check Ollama:
   - `ollama --version`
2. Pull model manually (optional but recommended before first run):
   - `ollama pull qwen3:4b`
   - `ollama pull qwen3:8b`
3. The script will:
   - check local models via `ollama list`
   - stop with an explicit error if `--model` is not present locally
   - print guidance to run `ollama pull <model_name>`

## Local API Smoke Test
You can test local Ollama `/api/chat` directly:

```powershell
$body = @{
  model = "qwen3:4b"
  messages = @(@{ role = "user"; content = "Return JSON only: {`"ok`": true}" })
  stream = $false
  format = "json"
  think = $false
} | ConvertTo-Json -Depth 5

Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/chat" -Method Post -ContentType "application/json" -Body $body
```

## Run Trial Annotation
From project root:

```powershell
python run_trial_annotation.py --mode smoke
```

Specify model explicitly:

```powershell
python run_trial_annotation.py --mode smoke --model qwen3:4b
python run_trial_annotation.py --mode full-short --model qwen3:8b
```

If the specified model is not found in local `ollama list`, the run stops with a clear error and tells you to run:

```powershell
ollama pull <model_name>
```

Available modes:
- `--mode smoke` (default): select **1** article and run **Stage A headline analysis only**.
- `--mode full-short`: run full Stage A/B/C/D on **1 article by default** (can use `--max-articles 2`).
- `--mode full`: keep current full trial, select **3** articles and run **Stage A/B/C/D**.

Full trial command:

```powershell
python run_trial_annotation.py --mode full
```

Short full command:

```powershell
python run_trial_annotation.py --mode full-short
```

Short full with 2 articles:

```powershell
python run_trial_annotation.py --mode full-short --max-articles 2
```

## Output Directory Layout
Each run writes to a unique folder:

```text
outputs/
  runs/
    <timestamp>_<mode>/
      run_meta.json
      selected_articles.json
      run_report.md
      run_annotations.json
      article_<id>.json
      raw_stage_responses/
        article_<id>/
          stage_a_headline.json
          stage_b_claims.json
          stage_c_*.json
          stage_d_article_level.json
```

- Latest run pointer: `outputs/runs/latest.txt`
- Per-article final complete output: `article_<id>.json`

## Output Files
- All outputs are written under per-run folders in `outputs/runs/<timestamp>_<mode>/`
- Use `outputs/runs/latest.txt` to quickly locate the newest run

## Why Multi-Stage Prompting Is Required
For 4B models, single-shot execution often causes:
- missing fields
- headline/body mixing
- invalid label sets
- raw/normalized inconsistencies
- formula leakage

The pipeline uses staged prompts (A/B/C/D) to improve completeness while keeping the full original task unchanged.

## Why This Is Full Silver Annotation (Not Task Reduction)
- The criteria file is loaded and injected into each stage.
- All four required analysis layers are executed.
- Required raw + normalized fields are retained and validated.
- Headline and body outputs are strictly separated.
- Deterministic formulas (claim density, source attribution aggregate, risk score, verification priority score) are enforced after model output.
- Invalid labels/ranges trigger warnings and retry/coercion behavior; failures are recorded, not hidden.

## Current Limitations
- 4B output quality still varies on noisy text.
- Some label fields may need retry or null coercion after validation.
- Sentence/claim alignment uses heuristic matching (not full NLP parsing).
- If model download is blocked, run will produce partial/failure outputs with explicit errors.
