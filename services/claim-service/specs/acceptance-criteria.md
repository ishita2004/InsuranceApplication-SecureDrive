# claim-service — Acceptance Criteria

| ID | Given | When | Then |
|---|---|---|---|
| AC-CLM-001 | an ACTIVE owned policy (sum insured ₹6L) | customer submits ₹30,000 collision claim | 201 SUBMITTED, category COLLISION, history has 1 entry, `claim.submitted` emitted with policy facts |
| AC-CLM-002 | an EXPIRED or CANCELLED policy | submit | 422 `POLICY_NOT_ACTIVE` |
| AC-CLM-003 | a policy of another customer / unknown id | submit | 404 `POLICY_NOT_FOUND` |
| AC-CLM-004 | — | submit ₹50,000.01 without FIR | 422 `FIR_REQUIRED`; ₹50,000.00 without FIR → 201 |
| AC-CLM-005 | — | amount above sum insured | 422 `AMOUNT_EXCEEDS_SUM_INSURED` |
| AC-CLM-006 | — | incident tomorrow / before policy start | 422 `INCIDENT_IN_FUTURE` / `INCIDENT_OUTSIDE_POLICY_PERIOD` |
| AC-CLM-007 | threshold ₹100,000 | submit ₹99,999.99 / ₹100,000 | `review_required` false / true |
| AC-CLM-008 | a SUBMITTED claim | adjuster moves to APPROVED directly | 409 `INVALID_STATUS_TRANSITION` |
| AC-CLM-009 | IN_REVIEW claim > ₹50,000 without FIR document | approve | 422 `FIR_DOCUMENT_REQUIRED`; after valid FIR `document.uploaded` → 200 |
| AC-CLM-010 | IN_REVIEW claim requiring fraud review, no assessment | approve | 422 `FRAUD_ASSESSMENT_PENDING`; after `fraud.assessed` LOW → 200 |
| AC-CLM-011 | `fraud.assessed` HIGH received | approve | 422 `FRAUD_RISK_HIGH`; reject with reason → 200 |
| AC-CLM-012 | — | reject without reason | 422 `REASON_REQUIRED` |
| AC-CLM-013 | a customer token | transition | 403 |
| AC-CLM-014 | customer B | reads customer A's claim | 404 `CLAIM_NOT_FOUND` |
| AC-CLM-015 | the same `fraud.assessed` event delivered twice | handled | applied once |
| AC-CLM-016 | policy-service unreachable | submit | 503 `UPSTREAM_UNAVAILABLE` |
| AC-CLM-018 | a claim with a fraud assessment | the customer reads it | `fraud` is null; an adjuster sees score, level and signals |
| AC-CLM-017 | an APPROVED claim | close | 200 CLOSED; any further transition 409 |
| AC-CLM-019 | the sample corpus is ingested | an adjuster asks "Does a claim above ₹50,000 need an FIR?" | 200, `supported: true`, at least one citation from `fir-requirements`, answer numbered [1]… |
| AC-CLM-020 | a customer token | asks the assistant | 403 `FORBIDDEN` |
| AC-CLM-021 | the sample corpus is ingested | an adjuster asks an off-topic question ("What is the capital of France?") | 200, `supported: false`, no citations, no LLM call |
| AC-CLM-022 | an ADMIN-scope document | an adjuster asks about it / an admin asks about it | adjuster gets no ADMIN citation; admin gets it cited |
| AC-CLM-023 | version 2026.1 and a newer version of the same source, the newer effective in the future | ask | only 2026.1 is cited; once the newer is effective, only the newer is cited |
| AC-CLM-024 | an unknown `claim_id` | ask | 404 `CLAIM_NOT_FOUND`; with a real claim, 200 and the claim is unchanged and no event is published |
| AC-CLM-025 | an LLM that cites a passage id it was not given | ask | rules (extractive) answer, every citation from the retrieved set |
| AC-CLM-026 | the knowledge index is unreadable | ask | 503 `KNOWLEDGE_INDEX_UNAVAILABLE` |
