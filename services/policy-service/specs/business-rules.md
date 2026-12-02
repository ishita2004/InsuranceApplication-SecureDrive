# policy-service — Business Rules

| ID | Rule | Error | Canonical |
|---|---|---|---|
| BR-POL-001 | New policies are created in state ACTIVE with a 12-month term: `end_date = start_date + 1 year − 1 day`. | — | — |
| BR-POL-002 | `start_date` defaults to today, may not be in the past and may be at most 60 days ahead. | `INVALID_START_DATE` (422) | — |
| BR-POL-003 | Only one non-cancelled, non-expired policy per vehicle registration number. | `VEHICLE_ALREADY_INSURED` (409) | — |
| BR-POL-004 | Premium = `sum_insured × base_rate × age_factor × type_factor`, rounded half-up to 2 dp, minimum ₹1,000. base_rate 3.0 % comprehensive / 1.5 % third-party; age_factor 1.00 (≤3y) / 1.15 (4–7y) / 1.30 (>7y); type_factor 1.00 car / 0.60 two-wheeler. | — | insurance-domain.md |
| BR-POL-005 | A policy whose `end_date` is before today is EXPIRED; the status is refreshed whenever it is read. | — | BR-08 |
| BR-POL-006 | Only ACTIVE policies can be cancelled; cancellation records reason and timestamp. | `POLICY_NOT_ACTIVE` (409) | BR-09 |
| BR-POL-007 | A CANCELLED policy can never be renewed. | `POLICY_CANCELLED_NOT_RENEWABLE` (409) | BR-03 |
| BR-POL-008 | An ACTIVE policy can be renewed only within 30 days before `end_date`; the new term starts the day after the current `end_date`. | `RENEWAL_WINDOW_NOT_OPEN` (409) | — |
| BR-POL-009 | An EXPIRED policy can be renewed; the new term starts today. | — | — |
| BR-POL-010 | Renewal recalculates the premium using vehicle age on the new start date and increments `renewal_count`. | — | — |
| BR-POL-011 | Customers see only their own policies (404 otherwise); staff see all. Only the owner can renew; owner or ADMIN can cancel. | `POLICY_NOT_FOUND` (404), `FORBIDDEN` (403) | SEC-04 |
| BR-POL-012 | Purchase, cancellation and renewal publish `policy.purchased`, `policy.cancelled`, `policy.renewed`. | — | AR-06 |
