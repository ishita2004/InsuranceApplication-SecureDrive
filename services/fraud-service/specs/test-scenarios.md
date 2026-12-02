# fraud-service — Test Scenarios & Traceability

| TS | Scenario | AC | BR | Test |
|---|---|---|---|---|
| TS-FRD-001 | Each signal's boundary (15/16/30/31 days, 50 %/80 %, 7/8/30/31 days late, 1/2 prior claims) | AC-FRD-002, AC-FRD-003 | catalogue | `unit/test_fraud_agent.py::test_signal_*` |
| TS-FRD-002 | Risk thresholds and score cap | AC-FRD-008 | BR-FRD-002 | `unit/test_fraud_agent.py::test_risk_levels` |
| TS-FRD-003 | LLM additions, hallucination fallback | — | BR-FRD-006 | `unit/test_fraud_agent.py::test_llm_*` |
| TS-FRD-004 | Event consumption + publication | AC-FRD-001, AC-FRD-002 | BR-FRD-001, BR-FRD-003 | `integration/test_api.py::test_claim_submitted_is_assessed` |
| TS-FRD-005 | Idempotency | AC-FRD-004 | BR-FRD-001 | `integration/test_api.py::test_duplicate_event_is_ignored` |
| TS-FRD-006 | Manual analysis & history | AC-FRD-005, AC-FRD-006 | BR-FRD-004 | `integration/test_api.py::test_manual_analysis` |
| TS-FRD-007 | RBAC | AC-FRD-007 | BR-FRD-005 | `integration/test_api.py::test_customers_are_forbidden` |
