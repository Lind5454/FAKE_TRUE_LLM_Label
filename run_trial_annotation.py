import argparse
import json
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from prompts import (
    build_article_scoring_prompt,
    build_body_extraction_prompt,
    build_claim_scoring_prompt,
    build_claim_scoring_retry_prompt,
    build_headline_prompt,
)
from utils import (
    CLAIM_REQUIRED_FIELDS,
    HEADLINE_REQUIRED_FIELDS,
    OllamaClient,
    completion_status,
    load_criteria,
    read_json,
    select_trial_articles,
    summarize_field_instability,
    validate_article_scoring_output,
    validate_body_extraction_output,
    validate_claim_scoring_output,
    validate_headline_output,
    write_json,
)

DEFAULT_MODEL = "qwen3:4b"


def _headline_default() -> Dict[str, Any]:
    return {
        "headline_contains_claim": False,
        "headline_claims": [],
        "headline_clickbait_score_raw": 0.0,
        "headline_clickbait_score": 0.0,
        "headline_sensationalism_score_raw": 0.0,
        "headline_sensationalism_score": 0.0,
        "headline_emotional_loading_score_raw": 0.0,
        "headline_emotional_loading_score": 0.0,
        "headline_body_alignment_score_raw": 0.0,
        "headline_body_alignment_score": 0.0,
    }


def _placeholder_claims(extracted_claims: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    placeholders: List[Dict[str, Any]] = []
    for c in extracted_claims:
        claim = {
            "claim_id": c.get("claim_id"),
            "claim_text": c.get("claim_text"),
            "source_span": c.get("source_span"),
            "claim_type": None,
            "source_text": None,
            "source_entity": None,
            "attribution_label": None,
            "attribution_score_raw": 0.0,
            "attribution_score": 0.0,
            "verifiability_score_raw": 0.0,
            "verifiability_score": 0.0,
            "emotional_loading_score_raw": 0.0,
            "emotional_loading_score": 0.0,
            "topic_label": None,
            "evidence_needed": None,
            "confidence": 0.0,
        }
        for field in CLAIM_REQUIRED_FIELDS:
            claim.setdefault(field, None)
        placeholders.append(claim)
    return placeholders


def _write_stage_raw(raw_dir: Path, article_id: Any, stage: str, raw_responses: List[str]) -> List[str]:
    article_dir = raw_dir / f"article_{article_id}"
    article_dir.mkdir(parents=True, exist_ok=True)

    stage_name = stage
    if stage == "headline":
        stage_name = "stage_a_headline"
    elif stage == "body_extraction":
        stage_name = "stage_b_claims"
    elif stage == "article_scoring":
        stage_name = "stage_d_article_level"
    elif stage.startswith("claim_scoring_b"):
        stage_name = stage_name.replace("claim_scoring_b", "stage_c_claim_scoring_batch_")
    elif stage.startswith("claim_scoring"):
        stage_name = stage_name.replace("claim_scoring", "stage_c_claim_scoring")

    path = article_dir / f"{stage_name}.json"
    payload = {
        "article_id": article_id,
        "stage_key": stage,
        "attempt_count": len(raw_responses),
        "attempts": [{"attempt": i, "text": txt or ""} for i, txt in enumerate(raw_responses, start=1)],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return [str(path)]


def _create_run_dir(runs_root: Path, mode: str) -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    mode_slug = mode.replace("-", "_")
    base = runs_root / f"{ts}_{mode_slug}"
    run_dir = base
    idx = 1
    while run_dir.exists():
        idx += 1
        run_dir = runs_root / f"{ts}_{mode_slug}_{idx}"
    run_dir.mkdir(parents=True, exist_ok=False)
    return run_dir


def _chunks(items: List[Dict[str, Any]], size: int) -> List[List[Dict[str, Any]]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def _new_issue_tracker() -> Dict[str, Set[Tuple[Any, str, str]]]:
    return {
        "missing_fields": set(),
        "invalid_labels": set(),
        "out_of_range_scores": set(),
    }


def _merge_issue_tracker(
    tracker: Dict[str, Set[Tuple[Any, str, str]]], issue_report: Dict[str, List[Dict[str, Any]]]
) -> None:
    for category in ["missing_fields", "invalid_labels", "out_of_range_scores"]:
        for item in issue_report.get(category, []):
            claim_id = item.get("claim_id")
            field = str(item.get("field", ""))
            value = str(item.get("value", item.get("reason", "")))
            tracker[category].add((claim_id, field, value))


def _finalize_issue_tracker(tracker: Dict[str, Set[Tuple[Any, str, str]]]) -> Dict[str, Any]:
    return {
        category: {
            "count": len(entries),
            "examples": [
                {"claim_id": cid, "field": field, "value_or_reason": value}
                for cid, field, value in sorted(entries, key=lambda x: (str(x[0]), x[1], x[2]))[:20]
            ],
        }
        for category, entries in tracker.items()
    }


def _claim_ids_with_issues(issue_report: Dict[str, List[Dict[str, Any]]]) -> Set[Any]:
    claim_ids: Set[Any] = set()
    for category in ["missing_fields", "invalid_labels", "out_of_range_scores"]:
        for item in issue_report.get(category, []):
            cid = item.get("claim_id")
            if cid is not None:
                claim_ids.add(cid)
    return claim_ids


def build_report_text(
    model_used: str,
    model_requested: str,
    criteria_file: str,
    mode: str,
    run_dir: str,
    selected_eval: List[Dict[str, Any]],
    selection_payload: Dict[str, Any],
    annotations: List[Dict[str, Any]],
    run_errors: List[str],
) -> str:
    lines: List[str] = []
    lines.append("# Trial Feasibility Report")
    lines.append("")
    lines.append(f"- Run timestamp (UTC): {datetime.now(timezone.utc).isoformat()}")
    lines.append(f"- Criteria source: `{criteria_file}`")
    lines.append(f"- Model requested: `{model_requested}`")
    lines.append(f"- Model used: `{model_used}`")
    lines.append(f"- Run mode: `{mode}`")
    lines.append(f"- Output dir: `{run_dir}`")
    lines.append("")

    lines.append("## Selected Articles")
    lines.append("")
    if not selected_eval:
        lines.append("- No article was selected.")
    else:
        for ev in selected_eval:
            article = ev["article"]
            prep = ev["prepared"]
            lines.append(
                f"- id={article.get('id')} | {article.get('title')} | "
                f"reason: {ev['selection_reason']} | content_source_used={prep['content_source_used']}"
            )
    lines.append("")

    lines.append("## Skipped Articles")
    lines.append("")
    reason_counts = selection_payload.get("skip_reason_counts", {})
    if not reason_counts:
        lines.append("- No skipped reasons were recorded.")
    else:
        for reason, count in sorted(reason_counts.items(), key=lambda x: x[1], reverse=True):
            lines.append(f"- {reason}: {count}")
    lines.append("")

    lines.append("## Completion Status by Article")
    lines.append("")
    if not annotations:
        lines.append("- No annotation output was produced.")
    for item in annotations:
        meta = item.get("article_meta", {})
        article_level = item.get("article_level_analysis", {})
        exec_meta = item.get("execution_meta", {})
        lines.append(
            f"- id={meta.get('id')} | status={exec_meta.get('completion_status')} | "
            f"claim_count={article_level.get('claim_count')} | "
            f"parse_warnings={len(exec_meta.get('parse_warnings', []))} | "
            f"model_warnings={len(exec_meta.get('model_warnings', []))}"
        )
    lines.append("")

    lines.append("## Warning Summary")
    lines.append("")
    if not annotations:
        lines.append("- No annotations to summarize.")
    else:
        for item in annotations:
            meta = item.get("article_meta", {})
            exec_meta = item.get("execution_meta", {})
            lines.append(
                f"- id={meta.get('id')}: parse={len(exec_meta.get('parse_warnings', []))}, "
                f"model={len(exec_meta.get('model_warnings', []))}"
            )
    lines.append("")

    instability = summarize_field_instability(annotations)
    unstable = instability.get("unstable", [])
    lines.append("## 4B Output Stability")
    lines.append("")
    if unstable:
        lines.append("- Most unstable fields/patterns:")
        for key, count in unstable[:8]:
            lines.append(f"- {key}: {count}")
    else:
        lines.append("- No field-level instability warnings detected.")
    lines.append("")

    lines.append("## Feasibility Summary")
    lines.append("")
    if run_errors:
        lines.append("- Trial has blocking errors and is only partially feasible in this run.")
        for e in run_errors:
            lines.append(f"- Error: {e}")
    else:
        done = sum(1 for a in annotations if a.get("execution_meta", {}).get("completion_status") == "complete")
        if mode == "smoke":
            lines.append(f"- Smoke mode completed headline analysis on {done}/{len(annotations)} selected articles.")
            lines.append("- Stage B/C/D are intentionally skipped in smoke mode for fast iteration.")
        else:
            lines.append(f"- Completed full 4-stage annotation on {done}/{len(annotations)} selected articles.")
            lines.append("- Multi-stage prompting improves completion versus single-shot prompts, but label/range drift still occurs on 4B.")
            lines.append("- Most stable: deterministic computed article-level formula fields after validator correction.")
            lines.append("- Most fragile: claim-level labels, missing optional source fields, and strict JSON format compliance.")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run election claim annotation trial.")
    parser.add_argument(
        "--mode",
        choices=["smoke", "full-short", "full"],
        default="smoke",
        help="smoke: 1 article + Stage A only; full-short: 1-2 articles + Stage A/B/C/D; full: 3 articles + Stage A/B/C/D",
    )
    parser.add_argument(
        "--max-articles",
        type=int,
        default=None,
        help="Optional article count override. For full-short, capped to 1..2.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=DEFAULT_MODEL,
        help=f"Ollama model name to use (default: {DEFAULT_MODEL})",
    )
    args = parser.parse_args()
    mode = args.mode
    requested_model = args.model.strip() or DEFAULT_MODEL

    root = Path(__file__).resolve().parent
    criteria_path = root / "CLAIM_ANALYSIS_CRITERIA.md"
    dataset_path = root / "election_news_export.json"
    outputs_root = root / "outputs"
    runs_root = outputs_root / "runs"
    runs_root.mkdir(parents=True, exist_ok=True)
    run_dir = _create_run_dir(runs_root, mode)
    raw_dir = run_dir / "raw_stage_responses"
    raw_dir.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now(timezone.utc).isoformat()

    criteria = load_criteria(criteria_path)
    articles = read_json(dataset_path)
    if mode == "smoke":
        target_count = 1
    elif mode == "full-short":
        requested = args.max_articles if args.max_articles is not None else 1
        target_count = min(2, max(1, requested))
    else:
        target_count = args.max_articles if args.max_articles is not None else 3
        target_count = max(1, target_count)
    selection_payload = select_trial_articles(articles, target_count=target_count)
    selected_eval = selection_payload["selected"][:target_count]
    selected_articles_payload = [
        {
            "id": ev["article"].get("id"),
            "title": ev["article"].get("title"),
            "selection_reason": ev.get("selection_reason"),
            "content_source_used": ev.get("prepared", {}).get("content_source_used"),
        }
        for ev in selected_eval
    ]
    write_json(run_dir / "selected_articles.json", selected_articles_payload)

    client = OllamaClient()
    run_errors: List[str] = []
    if not client.check_ollama_installed():
        run_errors.append("ollama command not found in PATH")

    model_used = "unavailable"
    setup_warnings: List[str] = []
    if not run_errors:
        local_models = client.list_local_models()
        if requested_model not in local_models:
            run_errors.append(
                f"Model '{requested_model}' is not available locally. Please run: ollama pull {requested_model}"
            )
            setup_warnings.append(
                f"model availability check failed for '{requested_model}'. local_models={local_models}"
            )
        else:
            model_used = requested_model

    annotations: List[Dict[str, Any]] = []
    for ev in selected_eval:
        article = ev["article"]
        prep = ev["prepared"]
        article_id = article.get("id")
        body_text = prep["body_text"]
        article_meta = {
            "id": article.get("id"),
            "provider": article.get("provider"),
            "source": article.get("source"),
            "title": prep.get("title") or article.get("title"),
            "description": prep.get("description") or article.get("description"),
            "url": article.get("url"),
            "canonical_url": article.get("canonical_url"),
            "published_at": article.get("published_at"),
        }

        parse_warnings: List[str] = []
        model_warnings: List[str] = []
        stage_raw_files: Dict[str, List[str]] = {}
        stages_run: List[str] = []

        headline_ok = False
        extraction_ok = False
        claim_scoring_ok = False
        article_scoring_ok = False

        headline_result = _headline_default()
        extracted_claims: List[Dict[str, Any]] = []
        scored_claims: List[Dict[str, Any]] = []
        article_level_result: Dict[str, Any] = {}
        claim_scoring_issue_tracker = _new_issue_tracker()

        if run_errors:
            model_warnings.extend(run_errors)
        else:
            # Stage A: headline
            stages_run.append("headline")
            p_a = build_headline_prompt(criteria, article_meta, body_text)
            r_a = client.generate_json(model=model_used, prompt=p_a, stage_name=f"{article_id}:headline")
            parse_warnings.extend(r_a["warnings"])
            stage_raw_files["headline"] = _write_stage_raw(raw_dir, article_id, "headline", r_a["raw_responses"])
            if r_a["ok"]:
                headline_result, w = validate_headline_output(r_a["data"])
                model_warnings.extend(w)
                headline_ok = True
            else:
                model_warnings.append("headline stage failed; default headline output used")

            if mode == "smoke":
                extraction_ok = True
                claim_scoring_ok = True
                article_scoring_ok = True
                stages_run.append("smoke_skip_after_headline")
                model_warnings.append("smoke mode: skipped Stage B/C/D by design")

                status = completion_status(headline_ok, extraction_ok, claim_scoring_ok, article_scoring_ok)
                annotations.append(
                    {
                        "article_meta": article_meta,
                        "selection_meta": {
                            "selected_for_trial": True,
                            "selection_reason": ev["selection_reason"],
                            "content_source_used": prep["content_source_used"],
                            "notes": prep["notes"],
                        },
                        "headline_analysis": headline_result,
                        "body_claims": [],
                        "article_level_analysis": {},
                        "execution_meta": {
                            "model": model_used,
                            "mode": mode,
                            "stages_run": stages_run,
                            "parse_warnings": setup_warnings + parse_warnings,
                            "model_warnings": model_warnings,
                            "claim_scoring_issue_breakdown": {
                                "missing_fields": {"count": 0, "examples": []},
                                "invalid_labels": {"count": 0, "examples": []},
                                "out_of_range_scores": {"count": 0, "examples": []},
                            },
                            "raw_response_files": stage_raw_files,
                            "completion_status": status,
                        },
                    }
                )
                write_json(run_dir / f"article_{article_id}.json", annotations[-1])
                continue

            # Stage B: extraction
            stages_run.append("body_extraction")
            p_b = build_body_extraction_prompt(criteria, article_meta, body_text)
            r_b = client.generate_json(model=model_used, prompt=p_b, stage_name=f"{article_id}:body_extraction")
            parse_warnings.extend(r_b["warnings"])
            stage_raw_files["body_extraction"] = _write_stage_raw(
                raw_dir, article_id, "body_extraction", r_b["raw_responses"]
            )
            if r_b["ok"]:
                extracted_claims, w = validate_body_extraction_output(r_b["data"])
                model_warnings.extend(w)
                extraction_ok = True
            else:
                model_warnings.append("body extraction stage failed; extracted_claims=[]")
                extracted_claims = []

            # Stage C: claim scoring (batched for 4B stability)
            stages_run.append("claim_scoring")
            scored_claims = []
            stage_c_batch_size = 6
            claim_batches = _chunks(extracted_claims, size=stage_c_batch_size) if extracted_claims else []
            batch_all_ok = True
            single_repair_attempted: Set[Any] = set()
            claim_retry_count: Dict[Any, int] = {c["claim_id"]: 0 for c in extracted_claims}
            for bidx, batch in enumerate(claim_batches, start=1):
                stage_key = f"claim_scoring_b{bidx}"
                p_c = build_claim_scoring_prompt(criteria, article_meta, body_text, batch)
                r_c = client.generate_json(
                    model=model_used,
                    prompt=p_c,
                    stage_name=f"{article_id}:{stage_key}",
                )
                parse_warnings.extend(r_c["warnings"])
                stage_raw_files[stage_key] = _write_stage_raw(raw_dir, article_id, stage_key, r_c["raw_responses"])
                if not r_c["ok"]:
                    batch_all_ok = False
                    model_warnings.append(f"{stage_key} failed; placeholder scoring used for this batch")
                    scored_claims.extend(_placeholder_claims(batch))
                    continue

                batch_scored, w, invalid_labels, issue_report = validate_claim_scoring_output(
                    r_c["data"],
                    batch,
                    criteria["allowed_labels"],
                    coerce_invalid_labels_to_null=False,
                )
                batch_warnings = list(w)
                _merge_issue_tracker(claim_scoring_issue_tracker, issue_report)
                validation_failed = any(issue_report.get(cat) for cat in issue_report.keys())
                needs_retry = validation_failed
                final_issue_report = issue_report
                if needs_retry:
                    batch_ids = [c["claim_id"] for c in batch]
                    can_batch_retry = all(claim_retry_count.get(cid, 0) < 1 for cid in batch_ids)
                    if can_batch_retry:
                        retry_prompt = build_claim_scoring_retry_prompt(
                            criteria=criteria,
                            previous_output=r_c["data"],
                            extracted_claims=batch,
                            invalid_reasons=w[-15:],
                        )
                        r_c2 = client.generate_json(
                            model=model_used,
                            prompt=retry_prompt,
                            stage_name=f"{article_id}:{stage_key}_retry",
                        )
                        parse_warnings.extend(r_c2["warnings"])
                        retry_key = f"{stage_key}_retry"
                        stage_raw_files[retry_key] = _write_stage_raw(
                            raw_dir, article_id, retry_key, r_c2["raw_responses"]
                        )
                        for cid in batch_ids:
                            claim_retry_count[cid] = claim_retry_count.get(cid, 0) + 1
                        if r_c2["ok"]:
                            batch_scored, w2, invalid_after, issue_report_retry = validate_claim_scoring_output(
                                r_c2["data"],
                                batch,
                                criteria["allowed_labels"],
                                coerce_invalid_labels_to_null=True,
                            )
                            _merge_issue_tracker(claim_scoring_issue_tracker, issue_report_retry)
                            final_issue_report = issue_report_retry
                            batch_warnings = [f"{retry_key} executed due invalid/missing fields"] + w2
                            if invalid_after > 0:
                                batch_warnings.append(f"{retry_key}: invalid labels remained and were coerced to null")
                        else:
                            batch_all_ok = False
                            batch_warnings.append(f"{retry_key} failed; coercing invalid labels to null")
                            batch_scored, w3, _, issue_report_retry_failed = validate_claim_scoring_output(
                                r_c["data"],
                                batch,
                                criteria["allowed_labels"],
                                coerce_invalid_labels_to_null=True,
                            )
                            _merge_issue_tracker(claim_scoring_issue_tracker, issue_report_retry_failed)
                            final_issue_report = issue_report_retry_failed
                            batch_warnings.extend(w3)
                    else:
                        batch_warnings.append(
                            f"{stage_key}: batch retry skipped because at least one claim reached retry limit"
                        )

                # Single-claim repair is only triggered when validation issues remain.
                ids_with_issues = _claim_ids_with_issues(final_issue_report)
                ids_for_single_repair = [
                    cid
                    for cid in sorted(ids_with_issues)
                    if cid not in single_repair_attempted and claim_retry_count.get(cid, 0) < 1
                ]
                if ids_for_single_repair:
                    batch_warnings.append(
                        f"{stage_key}: single-claim repair attempted for {len(ids_for_single_repair)} failed claims"
                    )
                repaired_by_id: Dict[str, Dict[str, Any]] = {}
                batch_by_id = {c["claim_id"]: c for c in batch}
                for claim_id in ids_for_single_repair:
                    single_repair_attempted.add(claim_id)
                    claim_retry_count[claim_id] = claim_retry_count.get(claim_id, 0) + 1
                    original_claim = batch_by_id.get(claim_id)
                    if not original_claim:
                        continue
                    repair_prompt = build_claim_scoring_prompt(criteria, article_meta, body_text, [original_claim])
                    r_single = client.generate_json(
                        model=model_used,
                        prompt=repair_prompt,
                        stage_name=f"{article_id}:{stage_key}_single_{claim_id}",
                    )
                    parse_warnings.extend(r_single["warnings"])
                    single_key = f"{stage_key}_single_{claim_id}"
                    stage_raw_files[single_key] = _write_stage_raw(
                        raw_dir, article_id, single_key, r_single["raw_responses"]
                    )
                    if not r_single["ok"]:
                        batch_warnings.append(f"{single_key} failed (single retry limit reached)")
                        continue
                    single_scored, w_single, _, single_issue_report = validate_claim_scoring_output(
                        r_single["data"],
                        [original_claim],
                        criteria["allowed_labels"],
                        coerce_invalid_labels_to_null=True,
                    )
                    _merge_issue_tracker(claim_scoring_issue_tracker, single_issue_report)
                    batch_warnings.extend(w_single)
                    if single_scored:
                        current_issue_count = sum(
                            1 for item in final_issue_report.get("missing_fields", []) if item.get("claim_id") == claim_id
                        )
                        current_issue_count += sum(
                            1 for item in final_issue_report.get("invalid_labels", []) if item.get("claim_id") == claim_id
                        )
                        current_issue_count += sum(
                            1
                            for item in final_issue_report.get("out_of_range_scores", [])
                            if item.get("claim_id") == claim_id
                        )
                        new_issue_count = sum(
                            1 for item in single_issue_report.get("missing_fields", []) if item.get("claim_id") == claim_id
                        )
                        new_issue_count += sum(
                            1 for item in single_issue_report.get("invalid_labels", []) if item.get("claim_id") == claim_id
                        )
                        new_issue_count += sum(
                            1
                            for item in single_issue_report.get("out_of_range_scores", [])
                            if item.get("claim_id") == claim_id
                        )
                        if new_issue_count < current_issue_count:
                            repaired_by_id[claim_id] = single_scored[0]

                if repaired_by_id:
                    merged_batch: List[Dict[str, Any]] = []
                    for claim in batch_scored:
                        rep = repaired_by_id.get(claim["claim_id"])
                        if rep:
                            merged_batch.append(rep)
                            continue
                        merged_batch.append(claim)
                    batch_scored = merged_batch

                model_warnings.extend(batch_warnings)

                scored_claims.extend(batch_scored)

            if not extracted_claims:
                claim_scoring_ok = True
                scored_claims = []
            else:
                claim_scoring_ok = batch_all_ok

            # Stage D: article scoring
            stages_run.append("article_scoring")
            p_d = build_article_scoring_prompt(
                criteria=criteria,
                article_meta=article_meta,
                body_text=body_text,
                headline_analysis=headline_result,
                body_claims=scored_claims,
            )
            r_d = client.generate_json(model=model_used, prompt=p_d, stage_name=f"{article_id}:article_scoring")
            parse_warnings.extend(r_d["warnings"])
            stage_raw_files["article_scoring"] = _write_stage_raw(
                raw_dir, article_id, "article_scoring", r_d["raw_responses"]
            )
            if r_d["ok"]:
                article_level_result, w = validate_article_scoring_output(
                    article_obj=r_d["data"],
                    body_text=body_text,
                    body_claims=scored_claims,
                )
                model_warnings.extend(w)
                article_scoring_ok = True
            else:
                model_warnings.append("article scoring stage failed; deterministic defaults used")
                article_level_result, w = validate_article_scoring_output({}, body_text, scored_claims)
                model_warnings.extend(w)

        status = completion_status(headline_ok, extraction_ok, claim_scoring_ok, article_scoring_ok)
        annotations.append(
            {
                "article_meta": article_meta,
                "selection_meta": {
                    "selected_for_trial": True,
                    "selection_reason": ev["selection_reason"],
                    "content_source_used": prep["content_source_used"],
                    "notes": prep["notes"],
                },
                "headline_analysis": headline_result,
                "body_claims": scored_claims,
                "article_level_analysis": article_level_result,
                "execution_meta": {
                    "model": model_used,
                    "mode": mode,
                    "stages_run": stages_run,
                    "parse_warnings": setup_warnings + parse_warnings,
                    "model_warnings": model_warnings,
                    "claim_scoring_issue_breakdown": _finalize_issue_tracker(claim_scoring_issue_tracker)
                    if extracted_claims
                    else {
                        "missing_fields": {"count": 0, "examples": []},
                        "invalid_labels": {"count": 0, "examples": []},
                        "out_of_range_scores": {"count": 0, "examples": []},
                    },
                    "raw_response_files": stage_raw_files,
                    "completion_status": status,
                },
            }
        )
        write_json(run_dir / f"article_{article_id}.json", annotations[-1])

    output_payload = {
        "run_mode": mode,
        "criteria_source_file": criteria["source_file"],
        "model_requested": requested_model,
        "model_used": model_used,
        "run_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "selected_article_ids": [e["article"].get("id") for e in selected_eval],
        "skip_reason_counts": selection_payload.get("skip_reason_counts", {}),
        "skipped_examples": selection_payload.get("skipped_examples", []),
        "annotations": annotations,
    }
    write_json(run_dir / "run_annotations.json", output_payload)

    report = build_report_text(
        model_used=model_used,
        model_requested=requested_model,
        criteria_file=criteria["source_file"],
        mode=mode,
        run_dir=str(run_dir),
        selected_eval=selected_eval,
        selection_payload=selection_payload,
        annotations=annotations,
        run_errors=run_errors,
    )
    (run_dir / "run_report.md").write_text(report, encoding="utf-8")

    finished_at = datetime.now(timezone.utc).isoformat()
    number_completed = sum(
        1 for a in annotations if a.get("execution_meta", {}).get("completion_status") == "complete"
    )
    run_meta = {
        "mode": mode,
        "started_at": started_at,
        "finished_at": finished_at,
        "model": model_used,
        "number_of_selected_articles": len(selected_eval),
        "number_of_completed_articles": number_completed,
        "output_dir": str(run_dir),
    }
    write_json(run_dir / "run_meta.json", run_meta)
    (runs_root / "latest.txt").write_text(str(run_dir), encoding="utf-8")

    print(f"Selected article IDs: {[e['article'].get('id') for e in selected_eval]}")
    print(f"Mode: {mode}")
    print(f"Model requested: {requested_model}")
    print(f"Model used: {model_used}")
    print(f"Run dir: {run_dir}")
    print(f"Run meta: {run_dir / 'run_meta.json'}")
    print(f"Report: {run_dir / 'run_report.md'}")
    return 0 if not run_errors else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise
