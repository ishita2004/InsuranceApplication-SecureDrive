# Fraud Detection Agent

| Item | Value |
|---|---|
| Owner | fraud-ai-engineer |
| Service | fraud-service (`fraud_service.ai.fraud_detection`) |
| Trigger | `claim.submitted` event; `POST /api/v1/fraud/analyze` (manual re-run) |
| Mode | rules (default) · rules + Claude review (`AI_PROVIDER=anthropic`) |
| Spec | fraud-service `business-rules.md` signal catalogue, BR-04 |

## Input (`FraudInput`)
`claimed_amount, sum_insured, policy_start_date, incident_date, reported_date, description, category, fir_number?, prior_claims_count`

## Output (`FraudResult`)
`score 0–100`, `risk_level LOW/MEDIUM/HIGH`, `signals[{code, weight, detail}]`, `narrative?`, `evidence[]`, `source`,
`latency_ms`, `cost_usd`.

## Algorithm
1. Rules compute signals from timing (policy age at incident, reporting delay), amounts (ratio to sum insured, round
   figures), history (prior claims), FIR presence for thefts, and regex text checks (settlement pressure, injection).
2. Score = Σ weights (cap 100); LOW < 30 ≤ MEDIUM < 60 ≤ HIGH.
3. Optional LLM review adds only `SUSPICIOUS_LANGUAGE`, `PROMPT_INJECTION`, `INCONSISTENT_STORY` and a narrative.
   Unknown codes / ungrounded evidence / refusal / error ⇒ rules result (`ai.fallback` log).
4. The LLM never lowers a score — signals are only ever added.

## Why rules own the score
Explainability for adjusters and regulators: every point of the score maps to a coded, documented signal.

## Evaluation
`evaluation-dataset.json` · `tests/ai-evals/test_fraud_detection_eval.py` · Promptfoo
`tests/ai-evals/promptfoo/fraud-detection.yaml` · DeepEval `tests/ai-evals/deepeval_suite/`.
Gates: risk-level accuracy ≥ 0.85, HIGH precision ≥ 0.80, HIGH recall ≥ 0.85, signal-code recall ≥ 0.85,
0 hallucinated codes, 0 regressions.
