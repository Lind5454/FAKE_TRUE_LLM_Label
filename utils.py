import ast
import json
import math
import re
import shutil
import statistics
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


HEADLINE_REQUIRED_FIELDS = [
    "headline_contains_claim",
    "headline_claims",
    "headline_clickbait_score_raw",
    "headline_clickbait_score",
    "headline_sensationalism_score_raw",
    "headline_sensationalism_score",
    "headline_emotional_loading_score_raw",
    "headline_emotional_loading_score",
    "headline_body_alignment_score_raw",
    "headline_body_alignment_score",
]

CLAIM_REQUIRED_FIELDS = [
    "claim_id",
    "claim_text",
    "source_span",
    "claim_type",
    "source_text",
    "source_entity",
    "attribution_label",
    "attribution_score_raw",
    "attribution_score",
    "verifiability_score_raw",
    "verifiability_score",
    "emotional_loading_score_raw",
    "emotional_loading_score",
    "topic_label",
    "evidence_needed",
    "confidence",
]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def parse_markdown_sections(text: str) -> Dict[str, str]:
    sections: Dict[str, List[str]] = {}
    current = "Preamble"
    sections[current] = []
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections.setdefault(current, [])
            continue
        sections[current].append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items()}


def _find_section(sections: Dict[str, str], keyword: str) -> str:
    k = keyword.lower()
    for name, content in sections.items():
        if k in name.lower():
            return content
    return ""


def _extract_code_values_after_anchor(text: str, anchor: str) -> List[str]:
    lines = text.splitlines()
    start_idx = None
    for idx, line in enumerate(lines):
        if anchor.lower() in line.lower():
            start_idx = idx
            break
    if start_idx is None:
        return []
    values: List[str] = []
    for line in lines[start_idx + 1 :]:
        if line.startswith("### ") or line.startswith("## "):
            break
        match = re.search(r"-\s*`([^`]+)`", line.strip())
        if match:
            values.append(match.group(1).strip())
        elif values and line.strip() == "":
            break
    return values


def load_criteria(criteria_path: Path) -> Dict[str, Any]:
    raw_text = criteria_path.read_text(encoding="utf-8")
    sections = parse_markdown_sections(raw_text)

    stage_rules = {
        "general": "\n\n".join(
            [
                _find_section(sections, "Scope of Analysis"),
                _find_section(sections, "Definition of Claim"),
                _find_section(sections, "Atomic Claim Extraction Rule"),
                _find_section(sections, "Confidence Score"),
                _find_section(sections, "Summary of Raw-to-Normalized Mappings"),
                _find_section(sections, "Final Design Principle"),
            ]
        ).strip(),
        "headline": _find_section(sections, "Headline Analysis Criteria"),
        "body_extraction": "\n\n".join(
            [
                _find_section(sections, "Definition of Claim"),
                _find_section(sections, "Atomic Claim Extraction Rule"),
                _find_section(sections, "Body Claim Schema"),
            ]
        ).strip(),
        "claim_scoring": "\n\n".join(
            [
                _find_section(sections, "Body Claim Schema"),
                _find_section(sections, "Claim Type Criteria"),
                _find_section(sections, "Source Attribution Criteria"),
                _find_section(sections, "Verifiability Criteria"),
                _find_section(sections, "Emotional Loading Criteria"),
                _find_section(sections, "Topic Label and Topic Sensitivity Criteria"),
                _find_section(sections, "Confidence Score"),
                _find_section(sections, "Summary of Raw-to-Normalized Mappings"),
            ]
        ).strip(),
        "article_scoring": "\n\n".join(
            [
                _find_section(sections, "Sentiment & Emotion Analysis"),
                _find_section(sections, "Linguistic Feature Analysis"),
                _find_section(sections, "Source Attribution Score (Article-Level)"),
                _find_section(sections, "Claim Density Score (Article-Level)"),
                _find_section(sections, "Article-Level Final Scores"),
                _find_section(sections, "Topic Label and Topic Sensitivity Criteria"),
                _find_section(sections, "Summary of Raw-to-Normalized Mappings"),
            ]
        ).strip(),
    }

    claim_type_section = _find_section(sections, "Claim Type Criteria")
    attribution_section = _find_section(sections, "Source Attribution Criteria")
    topic_section = _find_section(sections, "Topic Label and Topic Sensitivity Criteria")

    claim_types = _extract_code_values_after_anchor(claim_type_section, "Allowed values")
    attribution_labels = _extract_code_values_after_anchor(attribution_section, "Allowed values")
    topic_labels = _extract_code_values_after_anchor(topic_section, "Allowed topic labels")

    if not claim_types:
        claim_types = [
            "statistical",
            "event",
            "causal",
            "quotation_based",
            "character_judgment_with_factual_basis",
            "trend",
            "policy_effect",
            "other",
        ]
    if not attribution_labels:
        attribution_labels = [
            "named_verifiable",
            "named_but_incomplete",
            "anonymous_or_vague",
            "no_attribution",
        ]
    if not topic_labels:
        topic_labels = [
            "immigration",
            "economic_claims",
            "candidate_character",
            "elections",
            "crime",
            "public_health",
            "national_security",
            "identity_conflict",
            "other_high_risk",
            "low_risk_topic",
        ]

    return {
        "source_file": str(criteria_path.name),
        "raw_text": raw_text,
        "sections": sections,
        "stage_rules": stage_rules,
        "allowed_labels": {
            "claim_type": claim_types,
            "attribution_label": attribution_labels,
            "topic_label": topic_labels,
        },
        "raw_ranges": {
            "headline_clickbait_score_raw": (0.0, 5.0),
            "headline_sensationalism_score_raw": (0.0, 5.0),
            "headline_emotional_loading_score_raw": (0.0, 5.0),
            "headline_body_alignment_score_raw": (0.0, 4.0),
            "attribution_score_raw": (0.0, 4.0),
            "verifiability_score_raw": (0.0, 4.0),
            "emotional_loading_score_raw": (0.0, 4.0),
            "topic_sensitivity_score_raw": (0.0, 4.0),
        },
        "required_fields": {
            "headline": HEADLINE_REQUIRED_FIELDS,
            "claim": CLAIM_REQUIRED_FIELDS,
        },
        "formulas": {
            "norm_0_4": "raw/4",
            "norm_0_5": "raw/5",
            "source_attribution_score_raw": "mean(attribution_score_raw)",
            "source_attribution_score": "mean(attribution_score_raw/4)",
            "claims_per_100_words": "(claim_count/word_count)*100",
            "risk_score": "0.25*A + 0.25*(1-B) + 0.20*C + 0.15*D + 0.15*E",
            "verification_priority_score": "0.35*E + 0.25*D + 0.25*(1-B) + 0.15*((A+C)/2)",
        },
    }


def parse_raw_json(raw_json_value: Any) -> Optional[Dict[str, Any]]:
    if raw_json_value is None:
        return None
    if isinstance(raw_json_value, dict):
        return raw_json_value
    if not isinstance(raw_json_value, str):
        return None
    try:
        parsed = json.loads(raw_json_value)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        return None
    return None


def _extract_possible_content(raw_obj: Dict[str, Any]) -> Dict[str, str]:
    candidates: Dict[str, str] = {}
    simple_keys = ["content", "description", "summary", "body", "article"]
    for key in simple_keys:
        val = raw_obj.get(key)
        if isinstance(val, str) and val.strip():
            candidates[f"raw_json.{key}"] = val
    fields = raw_obj.get("fields")
    if isinstance(fields, dict):
        for key in ["bodyText", "trailText", "headline"]:
            val = fields.get(key)
            if isinstance(val, str) and val.strip():
                candidates[f"raw_json.fields.{key}"] = val
    return candidates


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\w'-]+\b", text))


def sentence_split(text: str) -> List[str]:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    return [p.strip() for p in parts if p.strip()]


def _noise_penalty(text: str) -> int:
    lower = text.lower()
    patterns = [
        "<script",
        "function(",
        "document.",
        "window.",
        "cookie",
        "javascript",
        "privacy policy",
        "all rights reserved",
        "subscribe now",
        "job opening",
        "apply now",
        "advertisement",
        "click here",
    ]
    penalty = 0
    for p in patterns:
        if p in lower:
            penalty += 8
    return penalty


def score_text_quality(text: str) -> Dict[str, Any]:
    text = (text or "").strip()
    words = word_count(text)
    sentences = len(sentence_split(text))
    alpha = len(re.findall(r"[A-Za-z]", text))
    total = max(len(text), 1)
    alpha_ratio = alpha / total
    score = 0.0

    if words >= 180:
        score += 50
    elif words >= 120:
        score += 40
    elif words >= 80:
        score += 25
    elif words >= 40:
        score += 10
    else:
        score += 2

    if sentences >= 6:
        score += 20
    elif sentences >= 3:
        score += 12
    elif sentences >= 1:
        score += 6

    if alpha_ratio >= 0.55:
        score += 20
    elif alpha_ratio >= 0.45:
        score += 10
    else:
        score -= 10

    if words > 2500:
        score -= 10

    score -= _noise_penalty(text)
    score = max(0.0, min(100.0, score))
    return {
        "score": score,
        "word_count": words,
        "sentence_count": sentences,
        "alpha_ratio": round(alpha_ratio, 4),
    }


ELECTION_TERM_PATTERN = re.compile(
    r"\b("
    r"election|elections|electoral|vote|voting|ballot|campaign|candidate|candidates|"
    r"parliament|senate|house race|midterm|primary|primaries|poll|polls|democracy"
    r")\b",
    re.IGNORECASE,
)


def election_relevance_score(title: str, description: str, body_text: str) -> Dict[str, Any]:
    title_desc = f"{title or ''} {description or ''}"
    title_desc_hits = [h.lower() for h in ELECTION_TERM_PATTERN.findall(title_desc)]
    body_hits = [h.lower() for h in ELECTION_TERM_PATTERN.findall((body_text or "")[:3200])]
    all_hits = title_desc_hits + body_hits
    unique_hits = sorted(set(all_hits))
    score = min(
        100.0,
        len(set(title_desc_hits)) * 20.0
        + min(len(title_desc_hits), 6) * 3.0
        + len(set(body_hits)) * 6.0
        + min(len(body_hits), 20) * 1.2,
    )
    return {
        "score": score,
        "hit_count": len(all_hits),
        "title_desc_hit_count": len(title_desc_hits),
        "body_hit_count": len(body_hits),
        "unique_hits": unique_hits,
    }


def prepare_article_content(article: Dict[str, Any]) -> Dict[str, Any]:
    notes: List[str] = []
    raw_obj = parse_raw_json(article.get("raw_json"))
    title = (article.get("title") or "").strip()
    description = (article.get("description") or "").strip()
    content = (article.get("content") or "").strip()

    raw_title = ""
    raw_description = ""
    if raw_obj:
        for key in ["title", "webTitle", "headline"]:
            v = raw_obj.get(key)
            if isinstance(v, str) and v.strip():
                raw_title = v.strip()
                break
        if not raw_title:
            fields = raw_obj.get("fields")
            if isinstance(fields, dict):
                v = fields.get("headline")
                if isinstance(v, str) and v.strip():
                    raw_title = v.strip()
        for key in ["description", "summary", "trailText"]:
            v = raw_obj.get(key)
            if isinstance(v, str) and v.strip():
                raw_description = v.strip()
                break
        if not raw_description:
            fields = raw_obj.get("fields")
            if isinstance(fields, dict):
                v = fields.get("trailText")
                if isinstance(v, str) and v.strip():
                    raw_description = v.strip()

    if not title and raw_title:
        title = raw_title
        notes.append("title recovered from raw_json")
    if not description and raw_description:
        description = raw_description
        notes.append("description recovered from raw_json")

    candidates: Dict[str, str] = {}
    if content:
        candidates["content"] = content
    if raw_obj:
        candidates.update(_extract_possible_content(raw_obj))

    if not candidates and description:
        candidates["description_fallback"] = description
        notes.append("fallback to description due missing body content")

    scored_candidates: List[Tuple[float, str, str, Dict[str, Any]]] = []
    for source_name, text in candidates.items():
        quality = score_text_quality(text)
        scored_candidates.append((quality["score"], source_name, text, quality))
    scored_candidates.sort(key=lambda x: x[0], reverse=True)

    if not scored_candidates:
        return {
            "title": title,
            "description": description,
            "body_text": "",
            "content_source_used": "none",
            "quality": {"score": 0.0, "word_count": 0, "sentence_count": 0, "alpha_ratio": 0.0},
            "notes": notes + ["no usable content fields found"],
        }

    _, best_source, best_text, best_quality = scored_candidates[0]
    if best_source != "content":
        notes.append(f"used {best_source} instead of content due higher quality")
    if best_source.startswith("raw_json.") and content:
        content_source = "mixed"
    else:
        content_source = best_source

    return {
        "title": title,
        "description": description,
        "body_text": best_text.strip(),
        "content_source_used": content_source,
        "quality": best_quality,
        "notes": notes,
    }


def evaluate_article_for_selection(article: Dict[str, Any]) -> Dict[str, Any]:
    prepared = prepare_article_content(article)
    title = prepared["title"]
    body = prepared["body_text"]
    quality = prepared["quality"]

    reasons: List[str] = []
    if not title.strip():
        reasons.append("empty title")
    if not body.strip():
        reasons.append("empty body after content/raw_json fallback")
    if quality["word_count"] < 80:
        reasons.append("body too short for full claim analysis")
    if quality["score"] < 35:
        reasons.append("body quality too low or noisy")

    rel = election_relevance_score(title, prepared["description"], body)
    if rel["score"] < 20:
        reasons.append("weak election/politics relevance")
    if rel["title_desc_hit_count"] == 0 and rel["body_hit_count"] < 3:
        reasons.append("insufficient election signal in title/body text")

    length_fit = 100.0
    if quality["word_count"] > 1800:
        length_fit = 70.0
        if "live" in title.lower():
            reasons.append("likely liveblog style, may be unstable for 4B trial")
    elif quality["word_count"] < 120:
        length_fit = 55.0

    analyzability = quality["score"] * 0.5 + rel["score"] * 0.4 + length_fit * 0.1
    selected = len(reasons) == 0 and analyzability >= 45.0
    selection_reason = (
        f"quality={quality['score']:.1f}, relevance={rel['score']:.1f}, "
        f"words={quality['word_count']}, unique_terms={len(rel['unique_hits'])}"
    )

    return {
        "article": article,
        "prepared": prepared,
        "relevance": rel,
        "selected_candidate": selected,
        "skip_reasons": reasons,
        "analyzability_score": round(analyzability, 2),
        "selection_reason": selection_reason,
    }


def select_trial_articles(articles: List[Dict[str, Any]], target_count: int = 3) -> Dict[str, Any]:
    evaluations = [evaluate_article_for_selection(a) for a in articles]
    selected_pool = [e for e in evaluations if e["selected_candidate"]]
    selected_pool.sort(key=lambda e: e["analyzability_score"], reverse=True)
    selected = selected_pool[:target_count]

    if len(selected) < 2:
        fallback_pool = [e for e in evaluations if e not in selected]
        fallback_pool.sort(key=lambda e: e["analyzability_score"], reverse=True)
        for item in fallback_pool:
            if len(selected) >= 2:
                break
            selected.append(item)
            item["prepared"]["notes"].append("fallback-selected due insufficient high-quality candidates")

    selected_ids = {e["article"].get("id") for e in selected}
    skip_reason_counts: Dict[str, int] = {}
    skipped_examples: List[Dict[str, Any]] = []
    for e in evaluations:
        aid = e["article"].get("id")
        if aid in selected_ids:
            continue
        reasons = e["skip_reasons"] or ["lower analyzability rank for trial subset"]
        for r in reasons:
            skip_reason_counts[r] = skip_reason_counts.get(r, 0) + 1
        if len(skipped_examples) < 80:
            skipped_examples.append(
                {
                    "id": aid,
                    "title": (e["article"].get("title") or "")[:160],
                    "reasons": reasons,
                    "analyzability_score": e["analyzability_score"],
                }
            )

    return {
        "selected": selected,
        "skip_reason_counts": skip_reason_counts,
        "skipped_examples": skipped_examples,
    }


def strip_code_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t)
    return t.strip()


def extract_first_json_block(text: str) -> Optional[str]:
    starts = []
    for ch in ["{", "["]:
        idx = text.find(ch)
        if idx >= 0:
            starts.append((idx, ch))
    if not starts:
        return None
    start_idx, open_char = min(starts, key=lambda x: x[0])
    close_char = "}" if open_char == "{" else "]"
    depth = 0
    in_string = False
    escape = False
    for idx in range(start_idx, len(text)):
        ch = text[idx]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
            continue
        if ch == open_char:
            depth += 1
        elif ch == close_char:
            depth -= 1
            if depth == 0:
                return text[start_idx : idx + 1]
    return None


def try_parse_json(text: str) -> Tuple[Optional[Any], Optional[str]]:
    cleaned = strip_code_fences(text)
    for candidate in [cleaned, extract_first_json_block(cleaned)]:
        if not candidate:
            continue
        normalized = re.sub(r",\s*([}\]])", r"\1", candidate)
        try:
            return json.loads(normalized), None
        except Exception as e1:
            try:
                py_obj = ast.literal_eval(normalized)
                return py_obj, None
            except Exception as e2:
                _ = f"json parse failed: {e1}; literal_eval failed: {e2}"
                continue
    return None, "unable to parse model response as JSON"


def clamp(value: Any, low: float, high: float, default: float = 0.0) -> Tuple[float, bool]:
    try:
        num = float(value)
    except Exception:
        return float(default), True
    if math.isnan(num) or math.isinf(num):
        return float(default), True
    if num < low:
        return float(low), True
    if num > high:
        return float(high), True
    return float(num), False


def round4(v: float) -> float:
    return round(float(v), 4)


def mean_or_zero(values: List[float]) -> float:
    if not values:
        return 0.0
    return float(statistics.mean(values))


class OllamaClient:
    def __init__(self, host: str = "http://127.0.0.1:11434"):
        self.host = host.rstrip("/")

    def check_ollama_installed(self) -> bool:
        return shutil.which("ollama") is not None

    def list_local_models(self) -> List[str]:
        proc = subprocess.run(
            ["ollama", "list"],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            return []
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        if not lines:
            return []
        models: List[str] = []
        for ln in lines[1:]:
            name = ln.split()[0].strip()
            if name:
                models.append(name)
        return models

    def ensure_model(self, preferred_model: str) -> Tuple[str, List[str]]:
        warnings: List[str] = []
        local_models = self.list_local_models()
        if preferred_model in local_models:
            return preferred_model, warnings

        pull_proc = subprocess.run(
            ["ollama", "pull", preferred_model],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if pull_proc.returncode == 0:
            return preferred_model, warnings

        warnings.append(
            f"failed to pull {preferred_model}: {pull_proc.stderr.strip() or pull_proc.stdout.strip()}"
        )
        local_models = self.list_local_models()
        qwen_like = [m for m in local_models if "qwen" in m.lower()]
        near_4b = [m for m in qwen_like if "4b" in m.lower()]
        if near_4b:
            warnings.append(f"fallback to existing local model {near_4b[0]}")
            return near_4b[0], warnings
        if qwen_like:
            warnings.append(f"fallback to existing local qwen model {qwen_like[0]}")
            return qwen_like[0], warnings

        raise RuntimeError(
            f"Cannot load model {preferred_model}. Pull failed and no local qwen fallback exists."
        )

    def _chat(self, model: str, prompt: str, timeout: int = 600) -> Dict[str, Any]:
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "format": "json",
            "think": False,
            "options": {"temperature": 0.1, "top_p": 0.9, "think": False},
        }
        req = urllib.request.Request(
            url=f"{self.host}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed["_raw_response_text"] = raw
        return parsed

    def generate_json(
        self,
        model: str,
        prompt: str,
        stage_name: str,
        max_attempts: int = 3,
        retry_sleep_seconds: float = 1.0,
    ) -> Dict[str, Any]:
        warnings: List[str] = []
        raw_responses: List[str] = []
        last_error = ""
        current_prompt = prompt
        for attempt in range(1, max_attempts + 1):
            try:
                response_payload = self._chat(model=model, prompt=current_prompt)
                raw_chat_response = str(response_payload.get("_raw_response_text", "") or "").strip()
                if raw_chat_response:
                    raw_responses.append(f"[raw.chat_response]\n{raw_chat_response}")
                message = response_payload.get("message", {})
                if not isinstance(message, dict):
                    message = {}
                content_text = str(message.get("content", "") or "").strip()
                thinking_text = str(message.get("thinking", "") or "").strip()

                raw_responses.append(f"[message.content]\n{content_text}")
                if content_text and thinking_text:
                    raw_responses.append(f"[debug.message.thinking]\n{thinking_text}")
                    warnings.append(
                        f"{stage_name}: both content and thinking present; prioritized content and kept thinking debug"
                    )

                selected_err = None
                if content_text:
                    parsed, err = try_parse_json(content_text)
                    if parsed is not None:
                        return {
                            "ok": True,
                            "data": parsed,
                            "warnings": warnings,
                            "raw_responses": raw_responses,
                        }
                    selected_err = err

                if thinking_text:
                    if not (content_text and thinking_text):
                        raw_responses.append(f"[message.thinking]\n{thinking_text}")
                    parsed, err = try_parse_json(thinking_text)
                    if parsed is not None:
                        if not content_text:
                            warnings.append(f"{stage_name}: parsed JSON from message.thinking because content is empty")
                        else:
                            warnings.append(
                                f"{stage_name}: content had invalid JSON; parsed JSON from message.thinking as fallback"
                            )
                        return {
                            "ok": True,
                            "data": parsed,
                            "warnings": warnings,
                            "raw_responses": raw_responses,
                        }
                    selected_err = err or selected_err

                last_error = selected_err or "unknown parse error"
                warnings.append(f"{stage_name}: parse error attempt {attempt}: {last_error}")
                current_prompt = (
                    "Convert the following text into valid JSON only. Do not add explanations.\n"
                    f"TEXT:\n{content_text or thinking_text}"
                )
            except urllib.error.URLError as e:
                last_error = f"URL error: {e}"
                warnings.append(f"{stage_name}: {last_error}")
            except Exception as e:
                last_error = f"generation error: {e}"
                warnings.append(f"{stage_name}: {last_error}")
            time.sleep(retry_sleep_seconds)
        return {
            "ok": False,
            "data": None,
            "warnings": warnings + [f"{stage_name}: failed after {max_attempts} attempts ({last_error})"],
            "raw_responses": raw_responses,
        }


def validate_headline_output(headline_obj: Any) -> Tuple[Dict[str, Any], List[str]]:
    warnings: List[str] = []
    obj = headline_obj if isinstance(headline_obj, dict) else {}
    if "headline_analysis" in obj and isinstance(obj["headline_analysis"], dict):
        obj = obj["headline_analysis"]

    cleaned: Dict[str, Any] = {}
    contains_claim = obj.get("headline_contains_claim")
    cleaned["headline_contains_claim"] = bool(contains_claim)

    claims = obj.get("headline_claims")
    if not isinstance(claims, list):
        claims = []
        warnings.append("headline_claims missing or invalid; defaulted to []")
    cleaned["headline_claims"] = [str(c).strip() for c in claims if str(c).strip()]

    raw_fields = {
        "headline_clickbait_score_raw": (0.0, 5.0, 5.0, "headline_clickbait_score"),
        "headline_sensationalism_score_raw": (0.0, 5.0, 5.0, "headline_sensationalism_score"),
        "headline_emotional_loading_score_raw": (0.0, 5.0, 5.0, "headline_emotional_loading_score"),
        "headline_body_alignment_score_raw": (0.0, 4.0, 4.0, "headline_body_alignment_score"),
    }
    for raw_key, (lo, hi, norm_div, norm_key) in raw_fields.items():
        raw_val, adjusted = clamp(obj.get(raw_key), lo, hi, default=0.0)
        if adjusted:
            warnings.append(f"{raw_key} missing/out of range; corrected to {raw_val}")
        cleaned[raw_key] = round4(raw_val)
        cleaned[norm_key] = round4(raw_val / norm_div)

    for f in HEADLINE_REQUIRED_FIELDS:
        if f not in cleaned:
            warnings.append(f"headline field missing after validation: {f}")
            cleaned[f] = None
    return cleaned, warnings


def normalize_claim_id(claim_id: Any, index: int) -> str:
    cid = str(claim_id).strip() if claim_id is not None else ""
    if not cid:
        return f"C{index}"
    if re.match(r"^[A-Za-z0-9_-]+$", cid):
        return cid
    return f"C{index}"


def validate_body_extraction_output(extraction_obj: Any) -> Tuple[List[Dict[str, Any]], List[str]]:
    warnings: List[str] = []
    if isinstance(extraction_obj, dict):
        claims = extraction_obj.get("body_claims")
        if claims is None:
            claims = extraction_obj.get("claims")
    else:
        claims = extraction_obj
    if not isinstance(claims, list):
        return [], ["body extraction output missing body_claims list"]

    cleaned: List[Dict[str, Any]] = []
    seen_ids = set()
    seen_texts = set()
    for idx, raw_claim in enumerate(claims, start=1):
        if not isinstance(raw_claim, dict):
            warnings.append(f"claim entry {idx} is not an object; skipped")
            continue
        claim_text = str(raw_claim.get("claim_text", "")).strip()
        if not claim_text:
            warnings.append(f"claim entry {idx} missing claim_text; skipped")
            continue
        fingerprint = claim_text.lower()
        if fingerprint in seen_texts:
            warnings.append(f"duplicate extracted claim_text removed: {claim_text[:80]}")
            continue
        seen_texts.add(fingerprint)

        claim_id = normalize_claim_id(raw_claim.get("claim_id"), idx)
        while claim_id in seen_ids:
            claim_id = f"C{len(seen_ids) + 1}"
        seen_ids.add(claim_id)
        source_span = str(raw_claim.get("source_span", "")).strip() or claim_text

        cleaned.append(
            {
                "claim_id": claim_id,
                "claim_text": claim_text,
                "source_span": source_span,
            }
        )
    return cleaned, warnings


def _coerce_allowed_label(
    value: Any,
    allowed: List[str],
    field_name: str,
    warnings: List[str],
    coerce_to_null: bool,
) -> Any:
    if value is None:
        warnings.append(f"{field_name} missing")
        return None
    text = str(value).strip()
    if text in allowed:
        return text
    warnings.append(f"{field_name} invalid label: {text}")
    if coerce_to_null:
        return None
    return text


def validate_claim_scoring_output(
    scored_obj: Any,
    extracted_claims: List[Dict[str, Any]],
    allowed_labels: Dict[str, List[str]],
    coerce_invalid_labels_to_null: bool = False,
) -> Tuple[List[Dict[str, Any]], List[str], int, Dict[str, List[Dict[str, Any]]]]:
    warnings: List[str] = []
    invalid_label_count = 0
    issue_report: Dict[str, List[Dict[str, Any]]] = {
        "missing_fields": [],
        "invalid_labels": [],
        "out_of_range_scores": [],
    }

    if isinstance(scored_obj, dict):
        scored_claims = scored_obj.get("body_claims")
        if scored_claims is None:
            scored_claims = scored_obj.get("claims")
    else:
        scored_claims = scored_obj
    if not isinstance(scored_claims, list):
        scored_claims = []
        warnings.append("claim scoring output missing body_claims list")
        issue_report["missing_fields"].append(
            {"claim_id": None, "field": "body_claims", "reason": "missing_or_invalid_list"}
        )

    scored_by_id: Dict[str, Dict[str, Any]] = {}
    scored_by_text: Dict[str, Dict[str, Any]] = {}
    scored_sequence: List[Dict[str, Any]] = []
    for item in scored_claims:
        if not isinstance(item, dict):
            continue
        scored_sequence.append(item)
        cid = str(item.get("claim_id", "")).strip()
        ctext = str(item.get("claim_text", "")).strip().lower()
        if cid:
            scored_by_id[cid] = item
        if ctext:
            scored_by_text[ctext] = item

    cleaned_claims: List[Dict[str, Any]] = []
    for idx, ext in enumerate(extracted_claims):
        cid = ext["claim_id"]
        ctext = ext["claim_text"]
        src_span = ext["source_span"]
        raw = scored_by_id.get(cid) or scored_by_text.get(ctext.lower()) or {}
        if not raw and idx < len(scored_sequence):
            raw = scored_sequence[idx]
            warnings.append(f"claim {cid}: matched by sequence fallback due id/text mismatch")
        claim: Dict[str, Any] = {
            "claim_id": cid,
            "claim_text": ctext,
            "source_span": src_span,
        }

        raw_claim_type = raw.get("claim_type")
        claim_type = _coerce_allowed_label(
            raw_claim_type,
            allowed_labels["claim_type"],
            "claim_type",
            warnings,
            coerce_invalid_labels_to_null,
        )
        if raw_claim_type is None:
            issue_report["missing_fields"].append({"claim_id": cid, "field": "claim_type"})
        elif raw_claim_type not in allowed_labels["claim_type"]:
            issue_report["invalid_labels"].append(
                {"claim_id": cid, "field": "claim_type", "value": str(raw_claim_type)}
            )
        if claim_type is None or claim_type not in allowed_labels["claim_type"]:
            invalid_label_count += 1
            if raw.get("claim_type") is not None:
                claim["_debug_invalid_claim_type"] = raw.get("claim_type")
        claim["claim_type"] = claim_type

        claim["source_text"] = raw.get("source_text")
        if "source_text" not in raw:
            issue_report["missing_fields"].append({"claim_id": cid, "field": "source_text"})
        source_entity = raw.get("source_entity")
        if "source_entity" not in raw:
            issue_report["missing_fields"].append({"claim_id": cid, "field": "source_entity"})
        if source_entity is not None:
            source_entity = str(source_entity).strip()
            if source_entity == "" or source_entity.lower() in {"null", "none", "n/a", "na"}:
                source_entity = None
        claim["source_entity"] = source_entity

        raw_attribution_label = raw.get("attribution_label")
        attribution_label = _coerce_allowed_label(
            raw_attribution_label,
            allowed_labels["attribution_label"],
            "attribution_label",
            warnings,
            coerce_invalid_labels_to_null,
        )
        if raw_attribution_label is None:
            issue_report["missing_fields"].append({"claim_id": cid, "field": "attribution_label"})
        elif raw_attribution_label not in allowed_labels["attribution_label"]:
            issue_report["invalid_labels"].append(
                {"claim_id": cid, "field": "attribution_label", "value": str(raw_attribution_label)}
            )
        if attribution_label is None or attribution_label not in allowed_labels["attribution_label"]:
            invalid_label_count += 1
            if raw.get("attribution_label") is not None:
                claim["_debug_invalid_attribution_label"] = raw.get("attribution_label")
        claim["attribution_label"] = attribution_label

        raw_attr_raw = raw.get("attribution_score_raw")
        if raw_attr_raw is None:
            issue_report["missing_fields"].append({"claim_id": cid, "field": "attribution_score_raw"})
            warnings.append(f"claim {cid}: attribution_score_raw missing (set to null)")
            claim["attribution_score_raw"] = None
            claim["attribution_score"] = None
        else:
            attr_raw, adj = clamp(raw_attr_raw, 0.0, 4.0, default=0.0)
            if adj:
                issue_report["out_of_range_scores"].append(
                    {"claim_id": cid, "field": "attribution_score_raw", "value": raw_attr_raw}
                )
                warnings.append(f"claim {cid}: attribution_score_raw corrected to {attr_raw}")
            claim["attribution_score_raw"] = round4(attr_raw)
            claim["attribution_score"] = round4(attr_raw / 4.0)

        raw_ver_raw = raw.get("verifiability_score_raw")
        if raw_ver_raw is None:
            issue_report["missing_fields"].append({"claim_id": cid, "field": "verifiability_score_raw"})
            warnings.append(f"claim {cid}: verifiability_score_raw missing (set to null)")
            claim["verifiability_score_raw"] = None
            claim["verifiability_score"] = None
        else:
            ver_raw, adj = clamp(raw_ver_raw, 0.0, 4.0, default=0.0)
            if adj:
                issue_report["out_of_range_scores"].append(
                    {"claim_id": cid, "field": "verifiability_score_raw", "value": raw_ver_raw}
                )
                warnings.append(f"claim {cid}: verifiability_score_raw corrected to {ver_raw}")
            claim["verifiability_score_raw"] = round4(ver_raw)
            claim["verifiability_score"] = round4(ver_raw / 4.0)

        raw_emo_raw = raw.get("emotional_loading_score_raw")
        if raw_emo_raw is None:
            issue_report["missing_fields"].append({"claim_id": cid, "field": "emotional_loading_score_raw"})
            warnings.append(f"claim {cid}: emotional_loading_score_raw missing (set to null)")
            claim["emotional_loading_score_raw"] = None
            claim["emotional_loading_score"] = None
        else:
            emo_raw, adj = clamp(raw_emo_raw, 0.0, 4.0, default=0.0)
            if adj:
                issue_report["out_of_range_scores"].append(
                    {"claim_id": cid, "field": "emotional_loading_score_raw", "value": raw_emo_raw}
                )
                warnings.append(f"claim {cid}: emotional_loading_score_raw corrected to {emo_raw}")
            claim["emotional_loading_score_raw"] = round4(emo_raw)
            claim["emotional_loading_score"] = round4(emo_raw / 4.0)

        raw_topic_label = raw.get("topic_label")
        topic_label = _coerce_allowed_label(
            raw_topic_label,
            allowed_labels["topic_label"],
            "topic_label",
            warnings,
            coerce_invalid_labels_to_null,
        )
        if raw_topic_label is None:
            issue_report["missing_fields"].append({"claim_id": cid, "field": "topic_label"})
        elif raw_topic_label not in allowed_labels["topic_label"]:
            issue_report["invalid_labels"].append(
                {"claim_id": cid, "field": "topic_label", "value": str(raw_topic_label)}
            )
        if topic_label is None or topic_label not in allowed_labels["topic_label"]:
            invalid_label_count += 1
            if raw.get("topic_label") is not None:
                claim["_debug_invalid_topic_label"] = raw.get("topic_label")
        claim["topic_label"] = topic_label

        evidence_needed = raw.get("evidence_needed")
        if evidence_needed is None:
            warnings.append(f"claim {cid}: evidence_needed missing")
            issue_report["missing_fields"].append({"claim_id": cid, "field": "evidence_needed"})
        claim["evidence_needed"] = evidence_needed

        raw_confidence = raw.get("confidence")
        if raw_confidence is None:
            issue_report["missing_fields"].append({"claim_id": cid, "field": "confidence"})
            warnings.append(f"claim {cid}: confidence missing (set to null)")
            claim["confidence"] = None
        else:
            confidence, adj = clamp(raw_confidence, 0.0, 1.0, default=0.5)
            if adj:
                issue_report["out_of_range_scores"].append(
                    {"claim_id": cid, "field": "confidence", "value": raw_confidence}
                )
                warnings.append(f"claim {cid}: confidence corrected to {confidence}")
            claim["confidence"] = round4(confidence)

        for f in CLAIM_REQUIRED_FIELDS:
            if f not in claim:
                claim[f] = None
                warnings.append(f"claim {cid}: missing required field {f}")
                issue_report["missing_fields"].append({"claim_id": cid, "field": f})
        cleaned_claims.append(claim)

    return cleaned_claims, warnings, invalid_label_count, issue_report


def claims_per_100_words(claim_count: int, total_words: int) -> float:
    if total_words <= 0:
        return 0.0
    return (claim_count / total_words) * 100.0


def map_claim_density_score(cpw: float) -> float:
    if cpw <= 0.5:
        return 0.10
    if cpw <= 1.0:
        return 0.25
    if cpw <= 1.5:
        return 0.40
    if cpw <= 2.0:
        return 0.60
    if cpw <= 3.0:
        return 0.80
    return 1.00


def sentences_containing_claims(body_text: str, claims: List[Dict[str, Any]]) -> int:
    sentences = sentence_split(body_text)
    if not sentences or not claims:
        return 0
    snippets: List[str] = []
    for c in claims:
        text = str(c.get("source_span") or c.get("claim_text") or "").strip().lower()
        if not text:
            continue
        snippet_words = text.split()[:8]
        if snippet_words:
            snippets.append(" ".join(snippet_words))
    matched_indices = set()
    for idx, sent in enumerate(sentences):
        sent_lower = sent.lower()
        if any(snip and snip in sent_lower for snip in snippets):
            matched_indices.add(idx)
    if not matched_indices and claims:
        return min(len(claims), len(sentences))
    return len(matched_indices)


def validate_article_scoring_output(
    article_obj: Any,
    body_text: str,
    body_claims: List[Dict[str, Any]],
) -> Tuple[Dict[str, Any], List[str]]:
    warnings: List[str] = []
    obj = article_obj if isinstance(article_obj, dict) else {}
    if "article_level_analysis" in obj and isinstance(obj["article_level_analysis"], dict):
        obj = obj["article_level_analysis"]

    score_fields_0_5 = [
        "emotional_intensity_raw",
        "inflammatory_language_raw",
        "fear_outrage_raw",
        "loaded_modifiers_raw",
        "sensationalism_raw",
        "hedging_misuse_raw",
        "clickbait_patterns_raw",
        "oversimplification_raw",
    ]

    values_0_5: Dict[str, float] = {}
    for k in score_fields_0_5:
        v, adj = clamp(obj.get(k), 0.0, 5.0, default=0.0)
        if adj:
            warnings.append(f"{k} missing/out of range; corrected to {v}")
        values_0_5[k] = round4(v)

    topic_raw, adj = clamp(obj.get("topic_sensitivity_score_raw"), 0.0, 4.0, default=0.0)
    if adj:
        warnings.append(f"topic_sensitivity_score_raw missing/out of range; corrected to {topic_raw}")
    topic_raw = round4(topic_raw)

    sentiment_raw = round4(
        mean_or_zero(
            [
                values_0_5["emotional_intensity_raw"],
                values_0_5["inflammatory_language_raw"],
                values_0_5["fear_outrage_raw"],
                values_0_5["loaded_modifiers_raw"],
            ]
        )
    )
    sentiment_norm = round4(sentiment_raw / 5.0)

    linguistic_raw = round4(
        mean_or_zero(
            [
                values_0_5["sensationalism_raw"],
                values_0_5["hedging_misuse_raw"],
                values_0_5["clickbait_patterns_raw"],
                values_0_5["oversimplification_raw"],
            ]
        )
    )
    linguistic_norm = round4(linguistic_raw / 5.0)
    topic_norm = round4(topic_raw / 4.0)

    words = word_count(body_text)
    sentences = len(sentence_split(body_text))
    claim_count = len(body_claims)
    claim_sentences = sentences_containing_claims(body_text, body_claims)
    cpw = claims_per_100_words(claim_count, words)
    ratio = (claim_sentences / sentences) if sentences > 0 else 0.0
    density = map_claim_density_score(cpw)

    attribution_raw_values: List[float] = []
    for c in body_claims:
        v = c.get("attribution_score_raw")
        if v is None:
            continue
        try:
            attribution_raw_values.append(float(v))
        except Exception:
            continue
    source_attr_raw = round4(mean_or_zero(attribution_raw_values))
    source_attr_norm = round4(mean_or_zero([v / 4.0 for v in attribution_raw_values])) if attribution_raw_values else 0.0

    a = sentiment_norm
    b = source_attr_norm
    c = linguistic_norm
    d = topic_norm
    e = density
    risk_score = round4(0.25 * a + 0.25 * (1.0 - b) + 0.20 * c + 0.15 * d + 0.15 * e)
    verification_priority = round4(0.35 * e + 0.25 * d + 0.25 * (1.0 - b) + 0.15 * ((a + c) / 2.0))

    cleaned = {
        "word_count": words,
        "sentence_count": sentences,
        "sentences_containing_claims": claim_sentences,
        "claim_count": claim_count,
        "claims_per_100_words": round4(cpw),
        "claim_sentence_ratio": round4(ratio),
        "claim_density_score": round4(density),
        "sentiment_emotion_components_raw": {
            "emotional_intensity_raw": values_0_5["emotional_intensity_raw"],
            "inflammatory_language_raw": values_0_5["inflammatory_language_raw"],
            "fear_outrage_raw": values_0_5["fear_outrage_raw"],
            "loaded_modifiers_raw": values_0_5["loaded_modifiers_raw"],
        },
        "sentiment_emotion_score_raw": sentiment_raw,
        "sentiment_emotion_score": sentiment_norm,
        "linguistic_feature_components_raw": {
            "sensationalism_raw": values_0_5["sensationalism_raw"],
            "hedging_misuse_raw": values_0_5["hedging_misuse_raw"],
            "clickbait_patterns_raw": values_0_5["clickbait_patterns_raw"],
            "oversimplification_raw": values_0_5["oversimplification_raw"],
        },
        "linguistic_feature_score_raw": linguistic_raw,
        "linguistic_feature_score": linguistic_norm,
        "topic_sensitivity_score_raw": topic_raw,
        "topic_sensitivity_score": topic_norm,
        "source_attribution_score_raw": source_attr_raw,
        "source_attribution_score": source_attr_norm,
        "risk_score": risk_score,
        "verification_priority_score": verification_priority,
        "topic_primary_label": obj.get("topic_primary_label"),
    }
    return cleaned, warnings


def completion_status(
    headline_ok: bool,
    extraction_ok: bool,
    claim_scoring_ok: bool,
    article_scoring_ok: bool,
) -> str:
    if headline_ok and extraction_ok and claim_scoring_ok and article_scoring_ok:
        return "complete"
    if any([headline_ok, extraction_ok, claim_scoring_ok, article_scoring_ok]):
        return "partial"
    return "failed"


def summarize_field_instability(annotations: List[Dict[str, Any]]) -> Dict[str, Any]:
    warning_counter: Dict[str, int] = {}
    for article in annotations:
        for msg in article.get("execution_meta", {}).get("model_warnings", []):
            msg_l = msg.lower()
            key = "other"
            for field in [
                "claim_type",
                "attribution_label",
                "topic_label",
                "confidence",
                "headline_clickbait_score_raw",
                "headline_sensationalism_score_raw",
                "headline_emotional_loading_score_raw",
                "headline_body_alignment_score_raw",
                "topic_sensitivity_score_raw",
                "source_attribution_score",
                "risk_score",
                "verification_priority_score",
            ]:
                if field.lower() in msg_l:
                    key = field
                    break
            warning_counter[key] = warning_counter.get(key, 0) + 1
    unstable = sorted(warning_counter.items(), key=lambda x: x[1], reverse=True)
    return {"warning_counter": warning_counter, "unstable": unstable}
