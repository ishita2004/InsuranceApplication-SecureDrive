# notification-service — Test Scenarios & Traceability

| TS | Scenario | AC | BR | Test |
|---|---|---|---|---|
| TS-NOT-001 | Template rendering for every event type | AC-NOT-001, AC-NOT-002, AC-NOT-005 | BR-NOT-001, BR-NOT-004 | `unit/test_templates.py` |
| TS-NOT-002 | Fraud alert routing | AC-NOT-004 | BR-NOT-003 | `unit/test_templates.py::test_fraud_*`, `integration/test_api.py::test_fraud_alerts_are_staff_only` |
| TS-NOT-003 | Contact learning & skipped email | AC-NOT-001, AC-NOT-003 | BR-NOT-002 | `integration/test_api.py::test_registration_then_claim_flow`, `::test_email_skipped_without_contact` |
| TS-NOT-004 | Delivery failure isolation | AC-NOT-006 | BR-NOT-005 | `integration/test_api.py::test_email_failure_is_recorded` |
| TS-NOT-005 | Idempotency | AC-NOT-007 | BR-NOT-006 | `integration/test_api.py::test_duplicate_events` |
| TS-NOT-006 | Ownership & read flag | AC-NOT-008, AC-NOT-009 | BR-NOT-007 | `integration/test_api.py::test_mark_read_and_ownership` |
