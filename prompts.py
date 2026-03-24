import json
from typing import Any, Dict, List


def _trim_text(text: str, limit_chars: int = 14000) -> str:
    if len(text) <= limit_chars:
        return text
    return text[:limit_chars] + "\n[TRUNCATED]"


def _common_guardrails() -> str:
    return (
        "You are a strict annotation engine.\n"
        "Output valid JSON only.\n"
        "No markdown fences, no explanations, no extra text.\n"
        "Do not perform factual truth checking.\n"
        "Confidence is annotation confidence, not truth score.\n"
        "Headline analysis and body claims must stay strictly separated.\n"
        "Do NOT use 0 or empty values as default fallback.\n"
        "If uncertain, still assign the most reasonable value based on the criteria.\n"
        "Every required field must be meaningfully filled.\n"
        "No claim is allowed to have all-zero scores.\n"
    )


def build_headline_prompt(criteria: Dict[str, Any], article_meta: Dict[str, Any], body_text: str) -> str:
    schema = {
        "headline_contains_claim": None,
        "headline_claims": None,
        "headline_clickbait_score_raw": None,
        "headline_clickbait_score": None,
        "headline_sensationalism_score_raw": None,
        "headline_sensationalism_score": None,
        "headline_emotional_loading_score_raw": None,
        "headline_emotional_loading_score": None,
        "headline_body_alignment_score_raw": None,
        "headline_body_alignment_score": None,
    }
    return (
        f"{_common_guardrails()}\n"
        "Task: Stage A headline analysis only. Do not extract body claims.\n"
        "Keep exact field names.\n"
        "Use 0-5 raw scale for clickbait/sensationalism/emotional_loading; 0-4 raw scale for body alignment.\n"
        "Normalized values must be exact raw/5 or raw/4 according to field definition.\n\n"
        "Criteria excerpts (must follow strictly):\n"
        f"{criteria['stage_rules']['general']}\n\n"
        f"{criteria['stage_rules']['headline']}\n\n"
        "ARTICLE:\n"
        f"{json.dumps({'id': article_meta.get('id'), 'title': article_meta.get('title'), 'description': article_meta.get('description')}, ensure_ascii=False)}\n"
        f"BODY_TEXT_FOR_ALIGNMENT:\n{_trim_text(body_text, 6000)}\n\n"
        "Return exactly one JSON object using this schema:\n"
        f"{json.dumps(schema, ensure_ascii=False)}\n\n"
        "A headline contains a claim if it makes any concrete, checkable factual assertion about people, events, outcomes, results, timing, or relationships."
        "Do not mark such headlines as claim-free merely because they are written neutrally."
    )


def build_body_extraction_prompt(criteria: Dict[str, Any], article_meta: Dict[str, Any], body_text: str) -> str:
    schema = {"body_claims": [{"claim_id": "C1", "claim_text": "string", "source_span": "string"}]}
    return (
        f"{_common_guardrails()}\n"
        "Task: Stage B body claim extraction only.\n"
        "Extract atomic verifiable/falsifiable claims from BODY only.\n"
        "Do NOT include headline claims.\n"
        "Split independently checkable assertions, but do not oversplit fragments.\n"
        "If no claims exist, return {\"body_claims\": []}.\n\n"
        "Criteria excerpts (must follow strictly):\n"
        f"{criteria['stage_rules']['general']}\n\n"
        f"{criteria['stage_rules']['body_extraction']}\n\n"
        "ARTICLE:\n"
        f"{json.dumps({'id': article_meta.get('id'), 'title': article_meta.get('title')}, ensure_ascii=False)}\n"
        f"BODY_TEXT:\n{_trim_text(body_text, 14000)}\n\n"
        "Return exactly one JSON object with schema:\n"
        f"{json.dumps(schema, ensure_ascii=False)}"
    )


def build_claim_scoring_prompt(
    criteria: Dict[str, Any],
    article_meta: Dict[str, Any],
    body_text: str,
    extracted_claims: List[Dict[str, Any]],
) -> str:
    schema = {
        "body_claims": [
            {
                "claim_id": "REQUIRED from input",
                "claim_text": "REQUIRED from input",
                "source_span": "REQUIRED from input",
                "claim_type": None,
                "source_text": None,
                "source_entity": None,
                "attribution_label": None,
                "attribution_score_raw": None,
                "attribution_score": None,
                "verifiability_score_raw": None,
                "verifiability_score": None,
                "emotional_loading_score_raw": None,
                "emotional_loading_score": None,
                "topic_label": None,
                "evidence_needed": None,
                "confidence": None,
            }
        ]
    }
    return (
        f"{_common_guardrails()}\n"
        "Task: Stage C claim-level scoring. Score only the provided body claims.\n"
        "Do not add new claims and do not delete provided claim IDs.\n"
        "Keep claim_id/claim_text/source_span aligned with input.\n"
        "Use raw 0-4 scales for attribution, verifiability, emotional_loading.\n"
        "Normalized values must be exact raw/4.\n"
        "confidence must be a float in [0,1] and is not truthfulness.\n"
        "You MUST assign valid values for EVERY field for EVERY claim.\n"
        "Each claim must be evaluated independently.\n"
        "Do NOT leave any claim with all-zero scores.\n"
        "Do NOT copy placeholder or schema values.\n"
        "Raw scores must be integers only.\n"
        "Allowed raw values are exactly: 0, 1, 2, 3, 4.\n"
        "Do not output decimals for any *_score_raw field.\n"
        f"Allowed claim_type labels: {criteria['allowed_labels']['claim_type']}\n"
        f"Allowed attribution_label labels: {criteria['allowed_labels']['attribution_label']}\n"
        f"Allowed topic_label labels: {criteria['allowed_labels']['topic_label']}\n\n"
        "Criteria excerpts (must follow strictly):\n"
        f"{criteria['stage_rules']['general']}\n\n"
        f"{criteria['stage_rules']['claim_scoring']}\n\n"
        "ARTICLE:\n"
        f"{json.dumps({'id': article_meta.get('id'), 'title': article_meta.get('title')}, ensure_ascii=False)}\n"
        f"BODY_TEXT:\n{_trim_text(body_text, 14000)}\n\n"
        f"INPUT_BODY_CLAIMS:\n{json.dumps(extracted_claims, ensure_ascii=False)}\n\n"
        "Return exactly one JSON object with schema:\n"
        f"{json.dumps(schema, ensure_ascii=False)}"
    )


def build_claim_scoring_retry_prompt(
    criteria: Dict[str, Any],
    previous_output: Any,
    extracted_claims: List[Dict[str, Any]],
    invalid_reasons: List[str],
) -> str:
    return (
        f"{_common_guardrails()}\n"
        "Retry task: repair invalid claim-level labels/fields.\n"
        "Use ONLY allowed labels and keep all required fields.\n"
        f"Allowed claim_type labels: {criteria['allowed_labels']['claim_type']}\n"
        f"Allowed attribution_label labels: {criteria['allowed_labels']['attribution_label']}\n"
        f"Allowed topic_label labels: {criteria['allowed_labels']['topic_label']}\n"
        "Do not drop claims.\n"
        f"Required claim IDs: {[c['claim_id'] for c in extracted_claims]}\n"
        f"Validation issues:\n{json.dumps(invalid_reasons, ensure_ascii=False)}\n"
        f"Previous output to fix:\n{json.dumps(previous_output, ensure_ascii=False)}\n"
        "Return valid JSON object: {'body_claims': [...]} only."
    )


def build_article_scoring_prompt(
    criteria: Dict[str, Any],
    article_meta: Dict[str, Any],
    body_text: str,
    headline_analysis: Dict[str, Any],
    body_claims: List[Dict[str, Any]],
) -> str:
    schema = {
        "emotional_intensity_raw": None,
        "inflammatory_language_raw": None,
        "fear_outrage_raw": None,
        "loaded_modifiers_raw": None,
        "sensationalism_raw": None,
        "hedging_misuse_raw": None,
        "clickbait_patterns_raw": None,
        "oversimplification_raw": None,
        "topic_sensitivity_score_raw": None,
        "topic_primary_label": None,
    }
    return (
        f"{_common_guardrails()}\n"
        "Task: Stage D article-level raw scoring inputs.\n"
        "You must score the listed raw sub-dimensions using criteria scales.\n"
        "Do not recompute deterministic formulas in this stage.\n"
        "Use 0-5 for sentiment/linguistic sub-dimensions, and 0-4 for topic_sensitivity_score_raw.\n\n"
        f"topic_primary_label must be one of allowed topic_label values: {criteria['allowed_labels']['topic_label']}\n\n"
        "Criteria excerpts (must follow strictly):\n"
        f"{criteria['stage_rules']['general']}\n\n"
        f"{criteria['stage_rules']['article_scoring']}\n\n"
        "ARTICLE:\n"
        f"{json.dumps({'id': article_meta.get('id'), 'title': article_meta.get('title'), 'description': article_meta.get('description')}, ensure_ascii=False)}\n"
        f"HEADLINE_ANALYSIS:\n{json.dumps(headline_analysis, ensure_ascii=False)}\n"
        f"BODY_CLAIMS_SUMMARY:\n{json.dumps([{'claim_id': c.get('claim_id'), 'claim_text': c.get('claim_text')} for c in body_claims], ensure_ascii=False)}\n"
        f"BODY_TEXT:\n{_trim_text(body_text, 12000)}\n\n"
        "Return exactly one JSON object with schema:\n"
        f"{json.dumps(schema, ensure_ascii=False)}"
    )
