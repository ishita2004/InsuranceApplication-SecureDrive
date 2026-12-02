# claim-service — Test Scenarios & Traceability

| TS | Scenario | AC | BR | Test |
|---|---|---|---|---|
| TS-CLM-001 | Lifecycle transition matrix (all 25 pairs) | AC-CLM-008, AC-CLM-017 | BR-CLM-008 | `unit/test_lifecycle.py::test_transition_matrix` |
| TS-CLM-002 | Approval guards (FIR doc, fraud pending, HIGH risk) | AC-CLM-009…011 | BR-CLM-010…012 | `unit/test_lifecycle.py::test_approval_guards_*` |
| TS-CLM-003 | Submission rules incl. ₹50,000 boundary, sum insured, dates | AC-CLM-002…006 | BR-CLM-002…005 | `unit/test_submission_rules.py` |
| TS-CLM-004 | Fraud threshold boundary | AC-CLM-007 | BR-CLM-007 | `unit/test_submission_rules.py::test_fraud_review_threshold` |
| TS-CLM-005 | Classification agent rules + LLM fallback | — | BR-CLM-006 | `unit/test_classification_agent.py` |
| TS-CLM-006 | Submit happy path + event payload | AC-CLM-001 | BR-CLM-015 | `integration/test_api.py::test_submit_claim` |
| TS-CLM-007 | Policy errors | AC-CLM-002, AC-CLM-003, AC-CLM-016 | BR-CLM-001, BR-CLM-002 | `integration/test_api.py::test_submit_*policy*` |
| TS-CLM-008 | Full adjuster workflow with events | AC-CLM-009…012, AC-CLM-017 | BR-CLM-009…013 | `integration/test_api.py::test_*approval*` |
| TS-CLM-009 | Idempotent consumers | AC-CLM-015 | BR-CLM-016 | `integration/test_events.py` |
| TS-CLM-010 | Ownership and RBAC | AC-CLM-013, AC-CLM-014 | BR-CLM-013, BR-CLM-014 | `integration/test_api.py::test_ownership_and_rbac` |
| TS-CLM-011 | Front matter parsing, approval gate, section-bounded chunking | — | BR-CLM-019 | `unit/test_rag.py::test_parse_*`, `test_chunk_*` |
| TS-CLM-012 | Ingestion idempotency, replacement, skipped files | — | BR-CLM-019 | `unit/test_rag.py::test_ingest_*` |
| TS-CLM-013 | Scope, product and version filtering; relevance threshold | AC-CLM-021…023 | BR-CLM-020, BR-CLM-021 | `unit/test_rag.py::test_retrieval_*` |
| TS-CLM-014 | Copilot agent: extractive answer, no-support, LLM grounding guard and fallbacks | AC-CLM-025 | BR-CLM-021, BR-CLM-022 | `unit/test_copilot_agent.py` |
| TS-CLM-015 | Assistant API: RBAC, cited answer, claim context, read-only, 503 | AC-CLM-019, AC-CLM-020, AC-CLM-024, AC-CLM-026 | BR-CLM-018, BR-CLM-023…025 | `integration/test_assistant_api.py` |
| TS-CLM-017 | Knowledge from Azure Blob: publish only approved files, ingest from container, idempotent, customer-upload container refused | — | BR-CLM-019 | `unit/test_rag_blob.py` |
| TS-CLM-016 | Copilot evaluation: citation hit rate, refusal on out-of-scope questions, grounding | AC-CLM-019, AC-CLM-021 | BR-CLM-021, BR-CLM-022 | `tests/ai-evals/test_adjuster_copilot_eval.py` |
