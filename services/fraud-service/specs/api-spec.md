# fraud-service — API Specification

Base URL `http://fraud-service:8005/api/v1` · Bearer JWT (ADJUSTER / ADMIN only) · shared error envelope.

## POST /fraud/analyze — ADJUSTER, ADMIN
Re-runs the Fraud Detection Agent on the claim facts received via `claim.submitted`.

Request `{ "claim_id": "uuid" }`
| Status | Body |
|---|---|
| 201 | `AssessmentOut` (new assessment, `trigger = MANUAL`) |
| 403 | `FORBIDDEN` (customers) |
| 404 | `CLAIM_FACTS_NOT_FOUND` — no `claim.submitted` received for this claim |

Emits `fraud.assessed`.

## GET /fraud/assessments/{claim_id} — ADJUSTER, ADMIN
200 latest `AssessmentOut` · 404 `ASSESSMENT_NOT_FOUND`.

## GET /fraud/assessments/{claim_id}/history — ADJUSTER, ADMIN
200 `AssessmentOut[]` oldest first.

## `AssessmentOut`
```json
{"id": "uuid", "claim_id": "uuid", "score": 65, "risk_level": "HIGH",
 "signals": [{"code": "EARLY_CLAIM", "weight": 35, "detail": "Incident 5 days after policy start"}],
 "narrative": "…", "source": "rules", "trigger": "EVENT", "created_at": "…"}
```

## Consumed events
`claim.submitted` → store claim facts, assess (`trigger = EVENT`), publish `fraud.assessed`
`{assessment_id, claim_id, customer_id, score, risk_level, signals: [codes]}`.
