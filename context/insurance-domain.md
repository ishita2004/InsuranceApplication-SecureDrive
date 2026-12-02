# Insurance Domain Model

## Claim lifecycle

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED
    SUBMITTED --> IN_REVIEW : adjuster picks up
    SUBMITTED --> REJECTED  : adjuster rejects outright (e.g. duplicate)
    IN_REVIEW --> APPROVED  : guards pass (BR-02, BR-04)
    IN_REVIEW --> REJECTED
    APPROVED --> CLOSED     : settlement paid
    REJECTED --> CLOSED
    CLOSED --> [*]
```

| From | Allowed to |
|---|---|
| SUBMITTED | IN_REVIEW, REJECTED |
| IN_REVIEW | APPROVED, REJECTED |
| APPROVED | CLOSED |
| REJECTED | CLOSED |
| CLOSED | — (terminal) |

Every transition is stored in `claim_status_history` with actor, timestamp and reason. REJECTED requires a reason.

## Policy states

```mermaid
stateDiagram-v2
    [*] --> ACTIVE : purchase
    ACTIVE --> EXPIRED : today > end_date (automatic)
    ACTIVE --> CANCELLED : customer/admin cancels
    ACTIVE --> ACTIVE : renew (extends end_date)
    EXPIRED --> ACTIVE : renew
    CANCELLED --> [*] : terminal — cannot renew (BR-03)
```

## Policy
| Field | Notes |
|---|---|
| policy_number | `POL-YYYY-XXXXXXXX` |
| vehicle | registration_number (e.g. `MH12AB1234`), make, model, year, vehicle_type (`CAR`, `TWO_WHEELER`) |
| coverage_type | `COMPREHENSIVE` or `THIRD_PARTY` |
| sum_insured (IDV) | Insured Declared Value = declared vehicle value |
| premium | see formula below |
| start_date / end_date | 12-month term by default |

### Premium formula (policy-service BR-POL-004)
```
base_rate   = 3.0 % (COMPREHENSIVE) | 1.5 % (THIRD_PARTY)
age_factor  = 1.00 (vehicle age ≤ 3y) | 1.15 (4–7y) | 1.30 (> 7y)
type_factor = 1.00 (CAR) | 0.60 (TWO_WHEELER)
premium     = round(sum_insured × base_rate × age_factor × type_factor, 2)
minimum premium ₹1,000
```

## Claim
| Field | Notes |
|---|---|
| claim_number | `CLM-YYYY-XXXXXXXX` |
| incident_date, incident_location, description | description 20–2000 chars |
| claimed_amount | Decimal > 0, ≤ sum_insured |
| fir_number | required when claimed_amount > ₹50,000 |
| category (AI) | `COLLISION, THEFT, FIRE, NATURAL_DISASTER, VANDALISM, GLASS_DAMAGE, THIRD_PARTY_LIABILITY, OTHER` |
| severity (AI) | `LOW` (< ₹25k), `MEDIUM`, `HIGH` (≥ ₹2L, total loss, theft, death or injury requiring hospitalisation) |
| fraud_review_required, fraud_score, fraud_risk_level | from BR-04 and `fraud.assessed` |
| has_fir_document | set by `document.uploaded` (doc_type FIR, status ≠ INVALID) |

## Documents
`doc_type`: `FIR, DRIVING_LICENSE, REGISTRATION_CERTIFICATE, REPAIR_ESTIMATE, PHOTO, MEDICAL_REPORT, OTHER`
Validation status: `VALID, INVALID, NEEDS_REVIEW`.

## Fraud
Score 0–100. `LOW` < 30, `MEDIUM` 30–59, `HIGH` ≥ 60. Signals are coded (see fraud agent.md), e.g. `EARLY_CLAIM`, `HIGH_CLAIM_RATIO`, `LATE_REPORTING`, `FREQUENT_CLAIMANT`, `THEFT_WITHOUT_FIR`, `SUSPICIOUS_LANGUAGE`, `ROUND_AMOUNT`.
