# document-service — Business Rules

| ID | Rule | Error | Canonical |
|---|---|---|---|
| BR-DOC-001 | Only the claim owner (CUSTOMER) may upload; ownership is verified through claim-service. | `CLAIM_NOT_FOUND` (404) | SEC-04 |
| BR-DOC-002 | No uploads to CLOSED claims. | `CLAIM_CLOSED` (409) | — |
| BR-DOC-003 | File type is determined by magic bytes (PDF `%PDF-`, JPEG `FF D8 FF`, PNG `89 50 4E 47 0D 0A 1A 0A`); the client-declared type is ignored. | `UNSUPPORTED_FILE_TYPE` (415) | SEC-06 |
| BR-DOC-004 | Size: 1 byte … `MAX_UPLOAD_BYTES` (default 10 MB). | `EMPTY_FILE` (422), `FILE_TOO_LARGE` (413) | SEC-06 |
| BR-DOC-005 | Filenames are sanitised (basename only, `[A-Za-z0-9._-]`, ≤ 100 chars); files are stored as `<storage_root>/<claim_id>/<document_id>.<ext>` and the resolved path must stay inside the storage root. | — | SEC-06 |
| BR-DOC-006 | The same file (SHA-256) cannot be uploaded twice to the same claim. | `DUPLICATE_DOCUMENT` (409) | — |
| BR-DOC-007 | Max 20 documents per claim. | `DOCUMENT_LIMIT_REACHED` (409) | — |
| BR-DOC-008 | Every upload is checked by the Document Validation Agent; result status VALID / INVALID / NEEDS_REVIEW is stored and never blocks the upload. | — | BR-10 |
| BR-DOC-009 | Customers can read only their own documents; staff can read all. | `DOCUMENT_NOT_FOUND` (404) | SEC-04 |
| BR-DOC-010 | Each upload publishes `document.uploaded` with `doc_type` and `validation_status` (claim-service uses FIR uploads for BR-02). | — | BR-02 |
| BR-DOC-011 | A file whose SHA-256 already exists on a *different* claim is flagged to the agent (`hash_seen_on_other_claim`). | — | fraud |
| BR-DOC-012 | Content is stored through `StorageBackend`: local disk (`STORAGE_BACKEND=local`) or a private Azure Blob container (`azure_blob`). Keys are service-generated `<claim_id>/<document_id>.<pdf\|jpg\|png>`; any other key is refused before reaching a backend. Blobs are never overwritten, are stored with their content type and `attachment` disposition, and are only served through `GET /documents/{id}/content` (no public or SAS URLs). Storage outage → 503; missing content → 404. | `STORAGE_UNAVAILABLE` (503), `DOCUMENT_CONTENT_NOT_FOUND` (404), `INVALID_STORAGE_KEY` (400) | SEC-06 |

## Document Validation Agent rules (see `document_service/ai/document_validation/agent.md`)
| Issue code | Severity | Condition |
|---|---|---|
| `FILE_TOO_SMALL` | INVALID | < 1 KB |
| `TYPE_NOT_ALLOWED_FOR_DOC` | INVALID | PHOTO that is not an image |
| `DOC_TYPE_MISMATCH` | INVALID | text present but lacks the doc type's required keywords |
| `DOCUMENT_EXPIRED` | INVALID | driving licence validity date before today |
| `TEXT_NOT_EXTRACTABLE` | REVIEW | text-bearing doc type with no extractable text (scan/image) |
| `FIR_NUMBER_MISMATCH` | REVIEW | FIR text does not contain the claim's FIR number |
| `REGISTRATION_NUMBER_MISSING` | REVIEW | RC without a registration number |
| `ESTIMATE_TOTAL_MISSING` / `ESTIMATE_AMOUNT_MISMATCH` | REVIEW | no total, or total deviates > 10 % above / > 50 % below claimed amount |
| `DUPLICATE_ACROSS_CLAIMS` | REVIEW | BR-DOC-011 |
| `SUSPICIOUS_CONTENT` | REVIEW | prompt-injection style text in the document |
| `UNCLASSIFIED_DOCUMENT` | REVIEW | doc_type OTHER |
