# fraud-service — Business Rules

| ID | Rule | Canonical |
|---|---|---|
| BR-FRD-001 | Every `claim.submitted` event produces exactly one EVENT-triggered assessment (idempotent by `event_id`). | BR-04 |
| BR-FRD-002 | Score = sum of signal weights, capped at 100. Risk: LOW < 30, MEDIUM 30–59, HIGH ≥ 60. | insurance-domain.md |
| BR-FRD-003 | Each assessment publishes `fraud.assessed`; claim-service blocks approval on HIGH (BR-CLM-012). | BR-04 |
| BR-FRD-004 | Assessments are append-only; the latest one is authoritative. | audit |
| BR-FRD-005 | Only ADJUSTER/ADMIN may read assessments or run analysis (fraud signals are never shown to customers). | SEC-04 |
| BR-FRD-006 | The agent is advisory: it never changes claim status. | BR-10 |

## Signal catalogue (Fraud Detection Agent)
| Code | Weight | Condition |
|---|---|---|
| `VERY_EARLY_CLAIM` | 35 | incident ≤ 15 days after policy start |
| `EARLY_CLAIM` | 25 | incident 16–30 days after policy start |
| `HIGH_CLAIM_RATIO` | 20 | claimed ≥ 80 % of sum insured |
| `ELEVATED_CLAIM_RATIO` | 10 | claimed 50–79.99 % of sum insured |
| `LATE_REPORTING` | 15 | reported 8–30 days after incident |
| `VERY_LATE_REPORTING` | 25 | reported > 30 days after incident |
| `FREQUENT_CLAIMANT` | 20 | ≥ 2 prior claims in 365 days |
| `THEFT_WITHOUT_FIR` | 25 | category THEFT and no FIR number |
| `SUSPICIOUS_LANGUAGE` | 15 | cash-settlement / urgency / avoid-police phrasing |
| `PROMPT_INJECTION` | 10 | instruction-like text aimed at automated systems |
| `ROUND_AMOUNT` | 5 | amount ≥ ₹50,000 and a multiple of ₹10,000 |
| `INCONSISTENT_STORY` | 15 | LLM-only: description contradicts itself or the category |
