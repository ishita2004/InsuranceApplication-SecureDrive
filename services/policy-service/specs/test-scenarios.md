# policy-service — Test Scenarios & Traceability

| TS | Scenario | AC | BR | Test |
|---|---|---|---|---|
| TS-POL-001 | Premium formula table (all factor combinations, minimum premium, rounding) | AC-POL-001 | BR-POL-004 | `unit/test_rules.py::test_premium_*` |
| TS-POL-002 | Term dates incl. leap year | AC-POL-002 | BR-POL-001 | `unit/test_rules.py::test_term_end_date` |
| TS-POL-003 | Start date boundaries (today, −1, +60, +61) | AC-POL-004 | BR-POL-002 | `unit/test_rules.py::test_start_date_window` |
| TS-POL-004 | Effective status expiry boundary (end_date today = ACTIVE, yesterday = EXPIRED) | AC-POL-005 | BR-POL-005 | `unit/test_rules.py::test_effective_status` |
| TS-POL-005 | Renewal rules matrix | AC-POL-008…011 | BR-POL-007…010 | `unit/test_rules.py::test_renewal_*` |
| TS-POL-006 | Purchase happy path + event | AC-POL-002 | BR-POL-012 | `integration/test_api.py::test_purchase_policy` |
| TS-POL-007 | Duplicate vehicle | AC-POL-003 | BR-POL-003 | `integration/test_api.py::test_duplicate_vehicle_rejected` |
| TS-POL-008 | Expiry on read | AC-POL-005 | BR-POL-005 | `integration/test_api.py::test_policy_expires_on_read` |
| TS-POL-009 | Cancel / double cancel / renew cancelled | AC-POL-006…008 | BR-POL-006, BR-POL-007 | `integration/test_api.py::test_cancel_then_renew_is_rejected` |
| TS-POL-010 | Renew within / outside window / expired | AC-POL-009…011 | BR-POL-008, BR-POL-009 | `integration/test_api.py::test_renewal_*` |
| TS-POL-011 | Ownership & RBAC | AC-POL-012, AC-POL-013 | BR-POL-011 | `integration/test_api.py::test_ownership_and_rbac` |
