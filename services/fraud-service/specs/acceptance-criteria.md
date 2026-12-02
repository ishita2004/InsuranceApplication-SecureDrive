# fraud-service — Acceptance Criteria

| ID | Given | When | Then |
|---|---|---|---|
| AC-FRD-001 | a clean claim (old policy, small amount, prompt report) | `claim.submitted` consumed | assessment LOW, score < 30, `fraud.assessed` published |
| AC-FRD-002 | incident 5 days after policy start, 90 % of sum insured, reported 20 days late | consumed | HIGH (35+20+15 = 70) |
| AC-FRD-003 | THEFT claim without FIR | consumed | signal `THEFT_WITHOUT_FIR` present |
| AC-FRD-004 | the same event delivered twice | consumed | one assessment, one `fraud.assessed` |
| AC-FRD-005 | an adjuster | POST /fraud/analyze for a known claim | 201 new MANUAL assessment, history length 2 |
| AC-FRD-006 | unknown claim | POST /fraud/analyze | 404 `CLAIM_FACTS_NOT_FOUND` |
| AC-FRD-007 | a customer token | any endpoint | 403 |
| AC-FRD-008 | score boundary 29/30/59/60 | risk computed | LOW/MEDIUM/MEDIUM/HIGH |
