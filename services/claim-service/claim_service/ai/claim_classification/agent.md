# Claim Classification Agent

| Item | Value |
|---|---|
| Owner | fraud-ai-engineer |
| Service | claim-service (`claim_service.ai.claim_classification`) |
| Trigger | `POST /api/v1/claims` (synchronously, before persisting) |
| Mode | `AI_PROVIDER=rules` (default) or `anthropic` |
| Spec | BR-CLM-006, skill.md §13 |

## Purpose
Give adjusters an immediate category and severity for triage and route large/complex claims to senior adjusters.

## Input (`ClassificationInput`)
| Field | Type |
|---|---|
| description | str (untrusted customer text) |
| claimed_amount | Decimal |
| incident_location | str? |

## Output (`ClassificationResult`)
| Field | Notes |
|---|---|
| category | `COLLISION, THEFT, FIRE, NATURAL_DISASTER, VANDALISM, GLASS_DAMAGE, THIRD_PARTY_LIABILITY, OTHER` |
| severity | `LOW, MEDIUM, HIGH` |
| confidence | 0–1 |
| evidence | input field names used (grounding check) |
| rationale | ≤ 300 chars |
| source | `rules` or `llm` |
| latency_ms, cost_usd | telemetry for eval harness |

## Algorithm
1. **Rules engine** (always runs): weighted regex lexicon per category; highest score wins, ties broken by priority
   THEFT > FIRE > NATURAL_DISASTER > THIRD_PARTY_LIABILITY > VANDALISM > GLASS_DAMAGE > COLLISION; zero score ⇒ OTHER.
   Severity: HIGH if amount ≥ ₹2,00,000, theft, or severe-impact language (total loss, hospitalised, fatal…);
   LOW if amount < ₹25,000; else MEDIUM.
2. **LLM path** (optional): prompt in `prompt.md`, structured output `LLMClassification`.
3. **Guards**: refusal, API error, schema failure, or evidence outside `{description, claimed_amount, incident_location}`
   ⇒ use rules result and log `ai.fallback`. Amount ≥ ₹2,00,000 always forces HIGH (deterministic floor).

## Safety
- Description wrapped in `<claim_description>` tags, closing tag stripped from input to prevent tag-escape injection.
- Output never changes claim status (BR-10).

## Evaluation
Dataset `evaluation-dataset.json` (incl. injection, ambiguity, boundary cases). Harness:
`tests/ai-evals/test_claim_classification_eval.py`, Promptfoo `tests/ai-evals/promptfoo/claim-classification.yaml`,
DeepEval `tests/ai-evals/deepeval_suite/test_llm_quality_deepeval.py`.
Gates: accuracy ≥ 0.85 (category & severity), macro precision ≥ 0.80, 0 regressions, 0 hallucinations, rules p95 < 50 ms.
