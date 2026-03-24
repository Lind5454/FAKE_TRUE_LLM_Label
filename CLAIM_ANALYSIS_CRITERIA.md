# Claim Scoring Criteria

## 1. Purpose

This document defines the scoring criteria for structured claim analysis of news and political articles. It is designed for reusable model prompting, annotation consistency, and downstream structured output.

The scoring framework covers:

1. headline analysis
2. body claim extraction
3. claim-level scoring
4. article-level scoring
5. normalized final scores in the range 0–1

This document is intended to act as the scoring specification for implementation and prompting.

---

## 2. Scope of Analysis

Each article must be analyzed in two separate parts:

1. **Headline**
2. **Body**

Headline and body must not be merged into a single undifferentiated claim list.

### 2.1 Headline

The headline must be analyzed separately because it often carries:

- compressed factual assertions
- clickbait framing
- emotional loading
- sensationalism
- exaggeration relative to the body

If the headline contains a verifiable factual assertion, it should be extracted as one or more **headline claims**.

If the headline does not contain a verifiable factual assertion, it should still be scored for style and framing.

### 2.2 Body

The body is the main unit for:

- claim extraction
- source attribution scoring
- verifiability scoring
- emotional loading scoring
- topic labeling
- article-level aggregation

---

## 3. Definition of Claim

A **claim** is any statement that can, in principle, be verified or falsified using external evidence.

A claim may involve:

- facts
- events
- statistics
- trends
- actions
- causal statements
- quoted assertions
- policy effects
- factual allegations
- character-related factual allegations

### 3.1 Valid claims

Examples:

- “Inflation rose to 4.2% in March.”
- “The candidate accepted donations from an overseas group.”
- “Police reported a 20% increase in thefts.”
- “The minister said the policy would reduce taxes.”
- “The law came into effect in January.”

### 3.2 Non-claims

The following usually do **not** count as standalone claims:

- pure opinions
- emotional reactions
- rhetorical questions
- vague value judgments
- purely moral condemnation without factual content

Examples:

- “This is disgraceful.”
- “What are they hiding?”
- “The government is terrible.”
- “This changes everything.”

### 3.3 Borderline rule

If a sentence mixes opinion and fact, extract the factual component only.

Example:

- “This corrupt candidate took illegal foreign money.”
  - factual claim 1: “The candidate took foreign money.”
  - factual claim 2: “The money was illegal.” (only if explicitly asserted)

---

## 4. Atomic Claim Extraction Rule

Claims should be extracted in **atomic form** whenever possible.

### 4.1 Principle

If one sentence contains multiple independently checkable assertions, split them into separate claims.

Example:

- “The minister said unemployment fell to 5%, and economists warned it may rise again next quarter.”
  - Claim 1: “The minister said unemployment fell to 5%.”
  - Claim 2: “Economists warned unemployment may rise again next quarter.”

### 4.2 Do not oversplit

Do not split claims into fragments that lose independent meaning.

Bad:

- “unemployment fell”
- “to 5%”

Good:

- “Unemployment fell to 5%.”

---

## 5. Headline Analysis Criteria

Headline analysis must produce:

- whether the headline contains a claim
- any extracted headline claims
- style/framing scores
- headline-body alignment score

### 5.1 `headline_contains_claim`

Boolean:

- `true` = headline contains at least one verifiable factual assertion
- `false` = headline does not contain a verifiable factual assertion

### 5.2 `headline_claims`

If the headline contains a verifiable factual assertion, extract headline claim(s) using the same claim definition used for body claims.

### 5.3 `headline_clickbait_score_raw`

Measures whether the headline uses baiting, hooks, or curiosity-gap constructions.

#### Raw scale: 0–5

- 0 = no clickbait
- 1 = very mild clickbait flavor
- 2 = somewhat noticeable
- 3 = clearly clickbait-like
- 4 = strongly clickbait
- 5 = extreme clickbait / classic bait headline

Examples of clickbait patterns:

- “You won’t believe…”
- “What happened next…”
- “The truth they don’t want you to know”
- “This changes everything”

#### Normalized score

`headline_clickbait_score = headline_clickbait_score_raw / 5`

---

### 5.4 `headline_sensationalism_score_raw`

Measures exaggeration, dramatic intensity, and overstated framing.

#### Raw scale: 0–5

- 0 = neutral
- 1 = slightly dramatic
- 2 = mildly sensational
- 3 = clearly sensational
- 4 = strongly sensational
- 5 = extreme sensational framing

#### Normalized score

`headline_sensationalism_score = headline_sensationalism_score_raw / 5`

---

### 5.5 `headline_emotional_loading_score_raw`

Measures the degree of emotional cueing or inflammatory tone in the headline.

#### Raw scale: 0–5

- 0 = neutral
- 1 = mild emotional cueing
- 2 = moderate emotional loading
- 3 = strong emotional loading
- 4 = highly emotional
- 5 = extremely inflammatory or provocative

#### Normalized score

`headline_emotional_loading_score = headline_emotional_loading_score_raw / 5`

---

### 5.6 `headline_body_alignment_score_raw`

Measures whether the headline accurately reflects the content and evidentiary strength of the body.

#### Raw scale: 0–4

- 0 = fully aligned
- 1 = mostly aligned, slight simplification
- 2 = somewhat exaggerated
- 3 = clearly exaggerated or overstated
- 4 = strongly misleading relative to the body

#### Normalized score

`headline_body_alignment_score = headline_body_alignment_score_raw / 4`

---

## 6. Body Claim Schema

Each body claim should contain:

- `claim_id`
- `claim_text`
- `source_span`
- `claim_type`
- `source_text`
- `source_entity`
- `attribution_label`
- `attribution_score_raw`
- `attribution_score`
- `verifiability_score_raw`
- `verifiability_score`
- `emotional_loading_score_raw`
- `emotional_loading_score`
- `topic_label`
- `evidence_needed`
- `confidence`

---

## 7. Claim Type Criteria

Each claim should be assigned one `claim_type`.

Allowed values:

- `statistical`
- `event`
- `causal`
- `quotation_based`
- `character_judgment_with_factual_basis`
- `trend`
- `policy_effect`
- `other`

### 7.1 `statistical`

Claims involving:

- percentages
- counts
- rates
- rankings
- measured indicators
- quantified values

Example:

- “Inflation reached 6.1%.”

### 7.2 `event`

Claims describing something that happened or was officially reported, passed, signed, announced, released, or observed.

Example:

- “The bill passed parliament on Tuesday.”

### 7.3 `causal`

Claims asserting that one thing caused or will cause another.

Example:

- “The tax cut caused revenue to fall.”

### 7.4 `quotation_based`

Claims attributed to a speaker or source.

Example:

- “The minister said the policy would create jobs.”

### 7.5 `character_judgment_with_factual_basis`

Claims about a person’s integrity, conduct, or behavior that depend on factual allegations.

Example:

- “The candidate accepted undisclosed donations.”

### 7.6 `trend`

Claims about increase, decrease, movement over time, or recurring patterns.

Example:

- “Crime has risen in border towns over the past year.”

### 7.7 `policy_effect`

Claims about what a policy has done, is doing, or will do.

Example:

- “The reform will reduce household energy bills.”

### 7.8 `other`

Use only when no other category clearly fits.

---

## 8. Source Attribution Criteria

Source attribution is scored at the **claim level**.

### 8.1 `source_text`

The exact source-related phrase in the article, if present.

Examples:

- “according to the ministry”
- “the report said”
- “official figures show”
- “John Smith said”

### 8.2 `source_entity`

The named source, if identifiable:

- person
- organization
- report
- agency
- document
- institution

If none exists, set to `null`.

### 8.3 `attribution_label`

Allowed values:

- `named_verifiable`
- `named_but_incomplete`
- `anonymous_or_vague`
- `no_attribution`

### 8.4 `attribution_score_raw`

Measures how clearly the claim is attributed to a verifiable source.

#### Raw scale: 0–4

- 0 = no source
- 1 = vague source
- 2 = partially identifiable source but not directly verifiable
- 3 = named source but incomplete evidence chain
- 4 = clearly named and verifiable source

#### Detailed interpretation

**0 = no source**

- no attribution
- naked assertion

Example:

- “Fraud doubled in the last month.”

**1 = vague source**

- generic or non-specific attribution

Examples:

- “Experts say…”
- “Reports suggest…”
- “Observers believe…”

**2 = partially identifiable**

- source type is somewhat clear, but not enough for direct verification

Examples:

- “A senior official said…”
- “People familiar with the matter said…”
- “Sources close to the campaign said…”

**3 = named but incomplete**

- named person or institution is provided, but evidence chain remains incomplete

Examples:

- “The finance minister said taxes will fall.”
- “The central bank said inflation is easing.”

**4 = clearly named and verifiable**

- source is named and traceable in a concrete way

Examples:

- named person + institution + report or statement
- named agency + official figures
- named report/document/date

#### Normalized score

`attribution_score = attribution_score_raw / 4`

---

## 9. Verifiability Criteria

### 9.1 `verifiability_score_raw`

Measures how directly and clearly the claim can be checked using external evidence.

#### Raw scale: 0–4

- 0 = too vague / not realistically verifiable
- 1 = weakly verifiable
- 2 = verifiable with substantial context reconstruction
- 3 = clearly verifiable
- 4 = highly explicit and directly fact-checkable

#### Interpretation

**0**

- vague, ambiguous, non-operational

Example:

- “The country is collapsing.”

**1**

- weakly anchored

Example:

- “People are angrier than ever.”

**2**

- can be checked, but only after significant context reconstruction

Example:

- “The economy got worse after the reform.”

**3**

- clearly stated and meaningfully fact-checkable

Example:

- “The law passed in July.”

**4**

- highly explicit and directly fact-checkable

Example:

- “Inflation rose to 4.2% in March according to the national statistics office.”

#### Normalized score

`verifiability_score = verifiability_score_raw / 4`

---

## 10. Emotional Loading Criteria

### 10.1 `emotional_loading_score_raw`

Measures emotional or inflammatory wording at the **claim level**.

#### Raw scale: 0–4

- 0 = neutral
- 1 = mildly loaded
- 2 = moderately loaded
- 3 = strongly loaded
- 4 = highly inflammatory

Examples:

**0**

- “The law was introduced in May.”

**1**

- “The controversial law was introduced in May.”

**2**

- “The deeply unpopular law was introduced in May.”

**3**

- “The disastrous law was imposed in May.”

**4**

- “The regime imposed its outrageous and destructive law in May.”

#### Normalized score

`emotional_loading_score = emotional_loading_score_raw / 4`

---

## 11. Topic Label and Topic Sensitivity Criteria

Topic sensitivity is primarily an **article-level** concept, but a `topic_label` may also be assigned at the claim level.

### 11.1 Allowed topic labels

- `immigration`
- `economic_claims`
- `candidate_character`
- `elections`
- `crime`
- `public_health`
- `national_security`
- `identity_conflict`
- `other_high_risk`
- `low_risk_topic`

### 11.2 `topic_sensitivity_score_raw`

Measures how sensitive the article topic is in relation to misinformation or manipulation risk.

#### Raw scale: 0–4

- 0 = low-risk topic
- 1 = mildly sensitive
- 2 = moderately sensitive
- 3 = highly sensitive
- 4 = extremely sensitive

### 11.3 Interpretation

Use higher scores when the article concerns areas historically associated with:

- political manipulation
- misleading narratives
- public fear
- identity conflict
- coordinated disinformation
- emotionally charged civic controversy

#### Normalized score

`topic_sensitivity_score = topic_sensitivity_score_raw / 4`

---

## 12. Sentiment & Emotion Analysis (Article-Level)

This is an **article-level** score.

### 12.1 Components

Evaluate:

- emotional intensity
- inflammatory or hostile language
- fear or outrage framing
- loaded adjectives and adverbs

### 12.2 Internal raw sub-dimensions

Each sub-dimension should be internally scored on a **0–5** scale.

#### A. Emotional intensity

- 0 = fully neutral
- 1 = slight emotional tone
- 2 = noticeable emotional tone
- 3 = clearly emotional
- 4 = strongly emotional
- 5 = extremely emotional throughout

#### B. Inflammatory / hostile language

- 0 = none
- 1 = rare
- 2 = occasional
- 3 = clearly present
- 4 = frequent hostile wording
- 5 = persistent inflammatory language

#### C. Fear / outrage framing

- 0 = none
- 1 = slight use
- 2 = occasional crisis framing
- 3 = clear fear/outrage framing
- 4 = strong repeated crisis framing
- 5 = overwhelming fear/outrage narrative

#### D. Loaded adjectives / adverbs

- 0 = none or negligible
- 1 = very limited
- 2 = some
- 3 = clear and repeated
- 4 = frequent
- 5 = pervasive and strongly biasing

### 12.3 Raw aggregation

Compute:

`sentiment_emotion_score_raw = mean([emotional_intensity_raw, inflammatory_language_raw, fear_outrage_raw, loaded_modifiers_raw])`

### 12.4 Normalized score

`sentiment_emotion_score = sentiment_emotion_score_raw / 5`

---

## 13. Linguistic Feature Analysis (Article-Level)

This is an **article-level** score.

### 13.1 Components

Evaluate:

- sensationalism
- hedging used to avoid accountability
- clickbait patterns
- oversimplification / readability risk

### 13.2 Internal raw sub-dimensions

Each sub-dimension should be internally scored on a **0–5** scale.

#### A. Sensationalism

- 0 = neutral and restrained
- 1 = slightly dramatic
- 2 = mildly sensational
- 3 = clearly sensational
- 4 = strongly sensational
- 5 = extreme sensationalism

#### B. Hedging misuse

This is not about penalizing all uncertainty language. It measures whether hedging appears to be used to imply serious claims while evading responsibility.

- 0 = no misuse
- 1 = very limited misuse
- 2 = some weak hedging patterns
- 3 = clear repeated misuse
- 4 = strong misuse in key assertions
- 5 = pervasive reliance on evasive hedging

Examples:

- “may have”
- “it seems”
- “reportedly”
- “some say”

#### C. Clickbait patterns in article language

- 0 = none
- 1 = very mild
- 2 = noticeable in places
- 3 = clearly present
- 4 = strong repeated use
- 5 = pervasive clickbait framing

#### D. Oversimplification / readability risk

Measures whether complex issues are reduced into false binaries, exaggerated simplicity, or one-cause explanations.

- 0 = nuanced and appropriately qualified
- 1 = slightly simplified
- 2 = somewhat simplified
- 3 = clearly oversimplified
- 4 = strongly oversimplified
- 5 = extreme reductionism / false binary framing

### 13.3 Raw aggregation

Compute:

`linguistic_feature_score_raw = mean([sensationalism_raw, hedging_misuse_raw, clickbait_patterns_raw, oversimplification_raw])`

### 13.4 Normalized score

`linguistic_feature_score = linguistic_feature_score_raw / 5`

---

## 14. Source Attribution Score (Article-Level)

This is an **article-level** aggregate of body-claim attribution quality.

### 14.1 Raw formula

`source_attribution_score_raw = mean(attribution_score_raw for all body claims)`

### 14.2 Normalized score

`source_attribution_score = mean(attribution_score_raw / 4 for all body claims)`

If there are no body claims, implementation should define a consistent fallback behavior. Recommended:

- set `source_attribution_score = 0`

---

## 15. Claim Density Score (Article-Level)

Claim density reflects how many verifiable claims the article contains relative to its length.

### 15.1 Required metrics

- `word_count`
- `sentence_count`
- `claim_count`
- `claims_per_100_words`
- `claim_sentence_ratio`

### 15.2 Formulas

`claims_per_100_words = (claim_count / word_count) * 100`

`claim_sentence_ratio = sentences_containing_claims / sentence_count`

### 15.3 `claim_density_score`

Map `claims_per_100_words` to a normalized score:

- 0–0.5 => 0.10
- 0.5–1.0 => 0.25
- 1.0–1.5 => 0.40
- 1.5–2.0 => 0.60
- 2.0–3.0 => 0.80
- > 3.0 => 1.00
  >

This score measures **verification load**, not truthfulness.

---

## 16. Article-Level Final Scores

Each article must output the following normalized scores in the range **0 to 1**:

- `sentiment_emotion_score`
- `source_attribution_score`
- `linguistic_feature_score`
- `topic_sensitivity_score`
- `claim_density_score`
- `risk_score`
- `verification_priority_score`

### 16.1 `risk_score`

Higher means higher risk of manipulation, distortion, or low-evidence framing.

Formula:

`risk_score = 0.25*A + 0.25*(1-B) + 0.20*C + 0.15*D + 0.15*E`

Where:

- `A = sentiment_emotion_score`
- `B = source_attribution_score`
- `C = linguistic_feature_score`
- `D = topic_sensitivity_score`
- `E = claim_density_score`

### 16.2 `verification_priority_score`

Higher means the article should be prioritized for verification or closer inspection.

Formula:

`verification_priority_score = 0.35*E + 0.25*D + 0.25*(1-B) + 0.15*((A+C)/2)`

Where:

- `E = claim_density_score`
- `D = topic_sensitivity_score`
- `B = source_attribution_score`
- `A = sentiment_emotion_score`
- `C = linguistic_feature_score`

---

## 17. Confidence Score

Each claim should include a `confidence` value between 0 and 1.

This represents model confidence that:

- the extracted unit is a genuine claim
- the claim boundary is correct
- the assigned structured labels are reasonable

This is **not** a truth score and **not** a factual accuracy score.

---

## 18. Output Principle

For implementation, it is recommended to keep both:

- raw scores
- normalized scores

### 18.1 Recommended practice

Use:

- raw claim-level scores internally as `0–4`
- raw article/headline style scores internally as `0–5` or `0–4`
- normalized final output as `0–1`

### 18.2 Why this is recommended

This preserves information during intermediate processing while keeping the final output consistent and easy to compare.

### 18.3 Recommended output convention

Examples:

- `attribution_score_raw = 3`
- `attribution_score = 0.75`
- `headline_clickbait_score_raw = 4`
- `headline_clickbait_score = 0.80`

---

## 19. Summary of Raw-to-Normalized Mappings

### 19.1 0–4 raw scales

Use:

`normalized_score = raw_score / 4`

Applies to:

- `attribution_score`
- `verifiability_score`
- `emotional_loading_score`
- `headline_body_alignment_score`
- `topic_sensitivity_score`

### 19.2 0–5 raw scales

Use:

`normalized_score = raw_score / 5`

Applies to:

- `headline_clickbait_score`
- `headline_sensationalism_score`
- `headline_emotional_loading_score`
- internal sentiment/emotion sub-dimensions
- internal linguistic feature sub-dimensions

### 19.3 Directly defined normalized scales

Use directly:

- `claim_density_score`

---

## 20. Final Design Principle

The scoring system should follow this rule:

- use finer-grained raw scores internally
- normalize all final output scores to `0–1`
- keep headline and body separate
- keep claim-level and article-level scoring separate
- make all scoring definitions explicit and reusable
