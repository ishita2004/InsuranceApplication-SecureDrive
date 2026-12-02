# claim-service — API Specification

Base URL `http://claim-service:8003/api/v1` · Bearer JWT · shared error envelope.

## POST /claims — CUSTOMER
| Field | Type | Constraints |
|---|---|---|
| policy_id | string | UUID of an owned policy |
| incident_date | date | within policy period, not in the future |
| incident_location | string | 3–200 |
| description | string | 20–2000 |
| claimed_amount | decimal | > 0, ≤ policy sum insured, 2 dp |
| fir_number | string? | `^[A-Za-z0-9/-]{3,30}$`; required when claimed_amount > ₹50,000 |

Responses: 201 `ClaimOut` (status SUBMITTED, AI classification filled) ·
404 `POLICY_NOT_FOUND` · 422 `POLICY_NOT_ACTIVE`, `AMOUNT_EXCEEDS_SUM_INSURED`, `INCIDENT_OUTSIDE_POLICY_PERIOD`,
`INCIDENT_IN_FUTURE`, `FIR_REQUIRED`, `VALIDATION_ERROR` · 503 `UPSTREAM_UNAVAILABLE` (policy-service down).
Emits `claim.submitted`.

## GET /claims?status=SUBMITTED — any role
Customer: own claims. Staff: all. Newest first. 200 `ClaimOut[]`.

## GET /claims/{claim_id} — owner, ADJUSTER, ADMIN
200 `ClaimOut` · 404 `CLAIM_NOT_FOUND`.

## GET /claims/{claim_id}/history — owner, ADJUSTER, ADMIN
200 `[{"from_status": null, "to_status": "SUBMITTED", "actor_id": "…", "actor_role": "CUSTOMER", "reason": null, "created_at": "…"}]` (chronological).

## POST /claims/{claim_id}/transition — ADJUSTER, ADMIN
Body `{ "to_status": "IN_REVIEW|APPROVED|REJECTED|CLOSED", "reason": "string? ≤ 500" }`
200 `ClaimOut` · 403 · 404 · 409 `INVALID_STATUS_TRANSITION` · 422 `REASON_REQUIRED`, `FIR_DOCUMENT_REQUIRED`,
`FRAUD_ASSESSMENT_PENDING`, `FRAUD_RISK_HIGH`. Emits `claim.status_changed`.

## `ClaimOut`
```json
{"id": "uuid", "claim_number": "CLM-2026-AB12CD34", "customer_id": "uuid", "policy_id": "uuid",
 "policy_number": "POL-2026-…", "incident_date": "2026-11-20", "incident_location": "Pune",
 "description": "…", "claimed_amount": "75000.00", "fir_number": "FIR/123/2026", "status": "SUBMITTED",
 "classification": {"category": "COLLISION", "severity": "MEDIUM", "confidence": 0.8, "source": "rules"},
 "fraud": {"review_required": false, "score": null, "risk_level": null, "signals": []},
 "has_fir_document": false, "created_at": "…", "updated_at": "…"}
```
`fraud` is `null` for CUSTOMER callers (BR-CLM-017).

## POST /assistant/ask — ADJUSTER, ADMIN
Adjuster copilot (RAG). Read-only: changes no claim and emits no event (BR-CLM-024).

Body `{ "question": "string 5–1000", "claim_id": "uuid?", "product": "CAR|TWO_WHEELER?" }`

200 `AssistantAnswer` · 403 · 404 `CLAIM_NOT_FOUND` · 422 `VALIDATION_ERROR` · 503 `KNOWLEDGE_INDEX_UNAVAILABLE`.

```json
{"answer": "From the approved guidance: A First Information Report (FIR) is mandatory … [1]",
 "supported": true, "source": "rules", "claim_id": null,
 "citations": [{"number": 1, "chunk_id": "uuid", "source_id": "fir-requirements",
                "title": "FIR Requirements for Motor Claims", "section": "When an FIR is mandatory",
                "version": "2026.1", "effective_date": "2026-04-01", "excerpt": "…", "score": 0.26}]}
```
`supported: false` ⇒ `citations: []` and a fixed "not enough support" answer (BR-CLM-021). `[n]` markers in `answer`
match `citations[].number`.

## Consumed events
| Event | Effect |
|---|---|
| `fraud.assessed` | store score, risk level, signals; HIGH ⇒ `review_required = true` |
| `document.uploaded` | `doc_type = FIR` and `validation_status ≠ INVALID` ⇒ `has_fir_document = true` |
