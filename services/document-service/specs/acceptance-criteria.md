# document-service — Acceptance Criteria

| ID | Given | When | Then |
|---|---|---|---|
| AC-DOC-001 | an open claim owned by the customer | uploads a PDF FIR containing the claim's FIR number | 201, status VALID, file stored under the claim folder, `document.uploaded` emitted |
| AC-DOC-002 | — | uploads an `.exe` renamed to `.pdf` with `content-type: application/pdf` | 415 `UNSUPPORTED_FILE_TYPE` |
| AC-DOC-003 | `MAX_UPLOAD_BYTES` = 10 MB | uploads 10 MB + 1 byte / 0 bytes | 413 `FILE_TOO_LARGE` / 422 `EMPTY_FILE` |
| AC-DOC-004 | — | filename `../../etc/passwd.pdf` | stored safely inside storage root, filename sanitised to `passwd.pdf` |
| AC-DOC-005 | the same file already uploaded to this claim | upload again | 409 `DUPLICATE_DOCUMENT` |
| AC-DOC-006 | a claim of another customer / unknown claim | upload | 404 `CLAIM_NOT_FOUND` |
| AC-DOC-007 | a CLOSED claim | upload | 409 `CLAIM_CLOSED` |
| AC-DOC-008 | an uploaded JPEG FIR scan | validation | NEEDS_REVIEW with `TEXT_NOT_EXTRACTABLE` |
| AC-DOC-009 | another customer | GET metadata / content | 404 `DOCUMENT_NOT_FOUND` |
| AC-DOC-010 | the owner | downloads content | identical bytes, attachment disposition, nosniff |
| AC-DOC-011 | an adjuster | lists a claim's documents | sees all documents |
| AC-DOC-012 | `STORAGE_BACKEND=azure_blob` | the owner uploads then downloads | the blob holds identical bytes with the detected content type; download returns them as an attachment |
| AC-DOC-013 | Blob Storage unreachable | upload or download | 503 `STORAGE_UNAVAILABLE`; nothing is half-saved |
