# Document Validation Agent

| Item | Value |
|---|---|
| Owner | fraud-ai-engineer |
| Service | document-service (`document_service.ai.document_validation`) |
| Trigger | every upload (`POST /claims/{claim_id}/documents`) |
| Mode | rules (default) · rules + Claude (`AI_PROVIDER=anthropic`) |
| Spec | BR-DOC-008, BR-DOC-011, business-rules.md issue table |

## Input (`DocumentValidationInput`)
`doc_type, content_type, size_bytes, extracted_text?, claim_fir_number?, claimed_amount?, hash_seen_on_other_claim, reference_date`

## Output (`ValidationResult`)
`status` (VALID / NEEDS_REVIEW / INVALID), `issues[{code, severity, message}]`, `confidence`, `evidence[]`, `source`,
`latency_ms`, `cost_usd`.

## Algorithm
1. File checks: size < 1 KB → `FILE_TOO_SMALL`; PHOTO not an image → `TYPE_NOT_ALLOWED_FOR_DOC`.
2. Context checks: OTHER → `UNCLASSIFIED_DOCUMENT`; same hash on another claim → `DUPLICATE_ACROSS_CLAIMS`.
3. Text checks (if text extracted): prompt-injection patterns → `SUSPICIOUS_CONTENT`; required keywords per type →
   `DOC_TYPE_MISMATCH`; type-specific checks (FIR number, DL validity, RC registration number, estimate total vs claim).
4. No text for a text-bearing type → `TEXT_NOT_EXTRACTABLE` (scans need human/OCR review).
5. Status = most severe issue.
6. Optional LLM: may add catalogue issues only; any unknown code, ungrounded evidence, refusal or error ⇒ rules result.

## Why the LLM can't downgrade
Hard checks protect BR-02 (an INVALID FIR never satisfies the FIR requirement). The merge takes the maximum severity.

## Evaluation
`evaluation-dataset.json` · harness `tests/ai-evals/test_document_validation_eval.py` · Promptfoo
`tests/ai-evals/promptfoo/document-validation.yaml` · DeepEval `tests/ai-evals/deepeval_suite/`.
Gates: status accuracy ≥ 0.85, INVALID precision ≥ 0.80, issue-code recall ≥ 0.85, 0 hallucinated codes, 0 regressions.
