# policy-service — Acceptance Criteria

| ID | Given | When | Then |
|---|---|---|---|
| AC-POL-001 | a customer | requests a quote for a 2-year-old car, comprehensive, ₹6,00,000 | premium ₹18,000.00 |
| AC-POL-002 | a customer | purchases that policy | 201 ACTIVE, `end_date = start + 1y − 1d`, `policy.purchased` emitted |
| AC-POL-003 | an ACTIVE policy for `MH12AB1234` | another purchase for the same vehicle | 409 `VEHICLE_ALREADY_INSURED` |
| AC-POL-004 | — | purchase with start date yesterday or 61 days ahead | 422 `INVALID_START_DATE` |
| AC-POL-005 | a policy whose end_date passed | it is read | status EXPIRED |
| AC-POL-006 | an ACTIVE policy | owner cancels with a reason | 200 CANCELLED, `policy.cancelled` emitted |
| AC-POL-007 | a CANCELLED policy | cancel again | 409 `POLICY_NOT_ACTIVE` |
| AC-POL-008 | a CANCELLED policy | renew | 409 `POLICY_CANCELLED_NOT_RENEWABLE` |
| AC-POL-009 | an ACTIVE policy expiring in 10 days | renew | 200, new end_date one year later, renewal_count 1, `policy.renewed` |
| AC-POL-010 | an ACTIVE policy expiring in 200 days | renew | 409 `RENEWAL_WINDOW_NOT_OPEN` |
| AC-POL-011 | an EXPIRED policy | renew | 200 ACTIVE starting today |
| AC-POL-012 | customer B | reads customer A's policy | 404 `POLICY_NOT_FOUND` |
| AC-POL-013 | an adjuster | lists policies | sees all customers' policies; cannot purchase (403) |
