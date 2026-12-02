# claim-service — Business Rules

| ID | Rule | Error | Canonical |
|---|---|---|---|
| BR-CLM-001 | The policy must exist and belong to the claimant (via policy-service, forwarding the caller's JWT). | `POLICY_NOT_FOUND` (404) | BR-01 |
| BR-CLM-002 | The policy must be ACTIVE at submission time. | `POLICY_NOT_ACTIVE` (422) | BR-01 |
| BR-CLM-003 | `claimed_amount` > 0 and ≤ policy `sum_insured`. | `AMOUNT_EXCEEDS_SUM_INSURED` (422) | BR-06 |
| BR-CLM-004 | `incident_date` ≤ today and within `[start_date, end_date]` of the policy. | `INCIDENT_IN_FUTURE`, `INCIDENT_OUTSIDE_POLICY_PERIOD` (422) | BR-07 |
| BR-CLM-005 | `claimed_amount` > `FIR_REQUIRED_ABOVE` (default ₹50,000) requires `fir_number`. Exactly ₹50,000 does not. | `FIR_REQUIRED` (422) | BR-02 |
| BR-CLM-006 | Every new claim is classified by the Claim Classification Agent (category, severity, confidence). Classification never blocks submission: on any agent failure the rules engine result is used. | — | BR-10 |
| BR-CLM-007 | `fraud_review_required = claimed_amount ≥ FRAUD_REVIEW_THRESHOLD` (default ₹100,000) at submission. | — | BR-04 |
| BR-CLM-008 | Status transitions follow the lifecycle table; anything else is rejected. | `INVALID_STATUS_TRANSITION` (409) | BR-05 |
| BR-CLM-009 | Moving to REJECTED requires a non-empty reason. | `REASON_REQUIRED` (422) | — |
| BR-CLM-010 | APPROVED requires an FIR document (`has_fir_document`) when claimed_amount > `FIR_REQUIRED_ABOVE`. | `FIR_DOCUMENT_REQUIRED` (422) | BR-02 |
| BR-CLM-011 | APPROVED requires a fraud assessment when `fraud_review_required`. | `FRAUD_ASSESSMENT_PENDING` (422) | BR-04 |
| BR-CLM-012 | A claim with fraud risk HIGH cannot be APPROVED (it may be REJECTED). Receiving HIGH sets `fraud_review_required`. | `FRAUD_RISK_HIGH` (422) | BR-04 |
| BR-CLM-013 | Only ADJUSTER/ADMIN can transition claims. Every transition (including creation) is appended to the immutable status history. | `FORBIDDEN` (403) | BR-10 |
| BR-CLM-014 | Customers only see their own claims (404 otherwise). | `CLAIM_NOT_FOUND` (404) | SEC-04 |
| BR-CLM-015 | `claim.submitted` carries everything the fraud agent needs (policy start date, sum insured, prior claims in last 365 days). `claim.status_changed` on every transition. | — | AR-06 |
| BR-CLM-016 | Event consumers are idempotent by `event_id`. | — | NFR |
| BR-CLM-017 | The `fraud` block of a claim is returned only to ADJUSTER/ADMIN; customers receive `fraud: null`. | — | BR-FRD-005 |
| BR-CLM-018 | The adjuster copilot (`POST /assistant/ask`) is available to ADJUSTER and ADMIN only. | `FORBIDDEN` (403) | BR-10, SEC-04 |
| BR-CLM-019 | Only approved knowledge documents (front matter `approved: true`, from the operator-run ingestion of `knowledge/`) enter the knowledge index. Customer uploads are never ingested. The index is stored separately from claim.db. Re-ingesting is idempotent; a changed document of the same version is re-chunked and re-embedded. Sources may be read from a local folder or from a private Azure Blob container (`KNOWLEDGE_CONTAINER`, default `knowledge`), which must never be the customer-upload container. | — | skill.md §13 |
| BR-CLM-020 | Retrieval only returns chunks the caller may read (ADJUSTER: scope STAFF; ADMIN: STAFF and ADMIN), whose product is ALL or the requested product, and from the newest version of each source whose `effective_date` ≤ today. Older versions stop being returned once a newer version takes effect. | — | skill.md §13 |
| BR-CLM-021 | If no chunk scores at least `RAG_MIN_SCORE` (default 0.12), the answer is `supported: false` with no citations, and the LLM is not called. | — | §13 grounded output |
| BR-CLM-022 | Every citation returned refers to a retrieved chunk. In LLM mode, a citation outside the retrieved set, a supported answer with no citations, or any LLM error/refusal/invalid output makes the agent return the extractive (rules) answer, which is always cited. An uncited supported answer is never returned. | — | §13 |
| BR-CLM-023 | With `claim_id`, the claim must exist (`CLAIM_NOT_FOUND` 404). Only its status, damage category, claimed amount, FIR provided/uploaded flags and `fraud_review_required` are given to the agent — never the description, customer data, fraud score or triage severity (models confused it with fraud risk). | `CLAIM_NOT_FOUND` (404) | SEC, DPDP |
| BR-CLM-024 | The assistant is read-only: it changes no claim and publishes no event. | — | BR-10 |
| BR-CLM-025 | If the knowledge index cannot be read, the request fails with 503 rather than answering without sources. | `KNOWLEDGE_INDEX_UNAVAILABLE` (503) | §13 |
