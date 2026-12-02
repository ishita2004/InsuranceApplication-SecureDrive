# notification-service — Business Rules

| ID | Rule | Canonical |
|---|---|---|
| BR-NOT-001 | Customer-facing events create one IN_APP and one EMAIL notification for the customer in the payload. | FR-14 |
| BR-NOT-002 | The customer's email address is learned from `customer.registered` (event-carried state) and stored in `contacts`; EMAIL notifications without a known address are stored with status `SKIPPED`. | AR-04 |
| BR-NOT-003 | `fraud.assessed` is never shown to customers. HIGH risk creates a `STAFF_ALERT` for recipient `fraud-team`; LOW/MEDIUM create nothing. | BR-FRD-005 |
| BR-NOT-004 | `document.uploaded` creates only an IN_APP notification; an INVALID document asks the customer to re-upload. | — |
| BR-NOT-005 | Delivery failure marks the notification `FAILED` and is logged; it never fails event processing. | NFR |
| BR-NOT-006 | Consumers are idempotent by `event_id`. | NFR |
| BR-NOT-007 | Users see/mark only their own notifications (staff also see `fraud-team` alerts). | SEC-04 |
| BR-NOT-008 | Email addresses are masked in logs. | SEC-07 |
| BR-NOT-009 | Message text is human-readable: statuses and document types in words ("in review", "FIR"), amounts as ₹ with Indian grouping (₹1,85,000), dates as "1 Dec 2026". | FR-14 |

## Templates
| Event | Subject |
|---|---|
| customer.registered | Welcome to SecureDrive Insurance, {full_name} |
| policy.purchased | Policy {policy_number} is now active |
| policy.cancelled | Policy {policy_number} has been cancelled |
| policy.renewed | Policy {policy_number} renewed until {end_date} |
| claim.submitted | Claim {claim_number} received |
| claim.status_changed | Claim {claim_number} is now {to_status in words, e.g. "in review"} |
| document.uploaded | Document received for your claim / Action needed: please re-upload your {doc_type} |
| fraud.assessed (HIGH) | [Fraud alert] Claim {claim_id} scored {score} |
