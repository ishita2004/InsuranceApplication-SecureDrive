# document-service — API Specification

Base URL `http://document-service:8004/api/v1` · Bearer JWT · shared error envelope.

## POST /claims/{claim_id}/documents — CUSTOMER (claim owner)
`multipart/form-data`: `doc_type` ∈ `FIR, DRIVING_LICENSE, REGISTRATION_CERTIFICATE, REPAIR_ESTIMATE, PHOTO, MEDICAL_REPORT, OTHER`, `file`.

| Status | Meaning |
|---|---|
| 201 | `DocumentOut` incl. AI validation |
| 404 `CLAIM_NOT_FOUND` | unknown claim or not owned (checked via claim-service with forwarded JWT) |
| 409 `CLAIM_CLOSED` | claim is CLOSED |
| 409 `DUPLICATE_DOCUMENT` | same SHA-256 already uploaded to this claim |
| 409 `DOCUMENT_LIMIT_REACHED` | 20 documents per claim |
| 413 `FILE_TOO_LARGE` | > `MAX_UPLOAD_BYTES` (10 MB) |
| 415 `UNSUPPORTED_FILE_TYPE` | magic bytes not PDF/JPEG/PNG |
| 422 `EMPTY_FILE`, `VALIDATION_ERROR` | |
| 503 `UPSTREAM_UNAVAILABLE` | claim-service down |

Emits `document.uploaded`.

## GET /claims/{claim_id}/documents — owner or staff
200 `DocumentOut[]` (customers only receive their own documents; empty list otherwise).

## GET /documents/{document_id} — owner or staff
200 `DocumentOut` · 404 `DOCUMENT_NOT_FOUND`.

## GET /documents/{document_id}/content — owner or staff
200 binary body with stored content type, `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff` · 404 (`DOCUMENT_NOT_FOUND`, or `DOCUMENT_CONTENT_NOT_FOUND` when the stored bytes are missing) · 503 `STORAGE_UNAVAILABLE`.

## `DocumentOut`
```json
{"id": "uuid", "claim_id": "uuid", "customer_id": "uuid", "doc_type": "FIR", "filename": "fir_scan.pdf",
 "content_type": "application/pdf", "size_bytes": 20480, "sha256": "…",
 "validation": {"status": "VALID", "issues": [{"code": "…", "severity": "REVIEW", "message": "…"}],
                "confidence": 0.9, "source": "rules"},
 "created_at": "…"}
```
