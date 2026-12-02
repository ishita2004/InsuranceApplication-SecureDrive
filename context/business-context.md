# Business Context

## Who we are
A digital-first motor insurer in India selling private car and two-wheeler policies online. All amounts are in Indian Rupees (₹, `INR`).

## Problem
Claim handling today is manual: customers phone a call centre, email scans, and wait weeks. Fraud (inflated repair bills,
staged accidents, claims on freshly bought policies) costs ~10 % of claim payouts.

## Goals
1. Self-service purchase and claim filing.
2. Transparent claim tracking with notifications at every step.
3. Faster adjuster decisions supported by AI classification, fraud scoring and document validation.
4. Regulatory hygiene: FIR (First Information Report) mandatory for large claims, auditable status history.

## Canonical business rules (authoritative — services must implement exactly these)

| ID | Rule |
|---|---|
| BR-01 | A claim can only be submitted against a policy in state **ACTIVE** that belongs to the claimant. |
| BR-02 | Claims with `claimed_amount` **strictly above ₹50,000** require an `fir_number` at submission, and cannot be **APPROVED** until an FIR document has been uploaded and not rejected as INVALID. |
| BR-03 | A policy in state **CANCELLED** can never be renewed (or re-activated). |
| BR-04 | Claims with `claimed_amount` **at or above** `FRAUD_REVIEW_THRESHOLD` (configurable, default ₹100,000) require a completed fraud assessment before approval. Any claim the Fraud Detection Agent rates **HIGH** also requires review and cannot be approved. |
| BR-05 | Claim status may only move along the lifecycle in `insurance-domain.md`. |
| BR-06 | `claimed_amount` must be > 0 and ≤ the policy's `sum_insured`. |
| BR-07 | `incident_date` must fall within the policy period and cannot be in the future. |
| BR-08 | A policy is **EXPIRED** automatically once today's date is after `end_date`. |
| BR-09 | Only ACTIVE policies can be cancelled. |
| BR-10 | AI agents are advisory; only humans (ADJUSTER/ADMIN) change claim status after submission. |

## Stakeholders
- Product owner: Claims Operations
- Compliance: requires immutable status history and FIR enforcement
- Security: OWASP, data protection (DPDP Act 2023) — minimise PII, mask in logs
